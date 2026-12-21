#!/usr/bin/env python3
"""Aiogram 3 music search bot using official catalog previews and links."""
from __future__ import annotations

import asyncio
import html
import json
import logging
import os
import sqlite3
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import aiohttp
from aiogram import Bot, Dispatcher, F, Router
from aiogram.enums import ChatType, ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from aiohttp import web

logger = logging.getLogger("tingla")

ITUNES_SEARCH_URL = "https://itunes.apple.com/search"
SEARCH_COUNTRIES = ("UZ", "US", "RU")
SEARCH_LIMIT = 10
SEARCH_TIMEOUT_SECONDS = 12
RESULT_CACHE_TTL_SECONDS = 900
RESULT_CACHE_LIMIT = 300


def load_local_env() -> None:
    env_file = Path(__file__).resolve().parent / ".env"
    if not env_file.is_file():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


@dataclass(frozen=True, slots=True)
class Track:
    track_id: str
    title: str
    artist: str
    album: str
    artwork_url: str | None
    preview_url: str | None
    track_url: str | None
    duration_ms: int | None

    @property
    def short_title(self) -> str:
        title = self.title.strip()
        return title if len(title) <= 38 else title[:35] + "…"

    @property
    def duration_text(self) -> str | None:
        if not self.duration_ms or self.duration_ms < 0:
            return None
        minutes, seconds = divmod(self.duration_ms // 1000, 60)
        return f"{minutes}:{seconds:02d}"


@dataclass(frozen=True, slots=True)
class SearchResult:
    tracks: list[Track]
    failed_countries: tuple[str, ...]


class CatalogUnavailableError(Exception):
    """Raised when every iTunes storefront request fails."""


class ResultStore:
    """SQLite cache for callback result metadata, not audio files."""

    def __init__(
        self,
        path: Path,
        ttl_seconds: int = RESULT_CACHE_TTL_SECONDS,
        max_entries: int = RESULT_CACHE_LIMIT,
    ) -> None:
        self._path = path
        self._ttl_seconds = ttl_seconds
        self._max_entries = max_entries

    def initialize(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self._path) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS query_results (
                    token TEXT PRIMARY KEY,
                    created_at REAL NOT NULL,
                    tracks_json TEXT NOT NULL
                )
                """
            )

    async def put(self, tracks: list[Track]) -> str:
        token = uuid.uuid4().hex[:12]
        payload = json.dumps([asdict(track) for track in tracks], ensure_ascii=False)
        await asyncio.to_thread(self._put_sync, token, payload)
        return token

    def _put_sync(self, token: str, payload: str) -> None:
        now = time.time()
        with sqlite3.connect(self._path, timeout=5) as connection:
            connection.execute(
                "DELETE FROM query_results WHERE created_at < ?",
                (now - self._ttl_seconds,),
            )
            connection.execute(
                "INSERT INTO query_results (token, created_at, tracks_json) "
                "VALUES (?, ?, ?)",
                (token, now, payload),
            )
            connection.execute(
                """
                DELETE FROM query_results
                WHERE token IN (
                    SELECT token FROM query_results
                    ORDER BY created_at DESC
                    LIMIT -1 OFFSET ?
                )
                """,
                (self._max_entries,),
            )

    async def get(self, token: str) -> list[Track] | None:
        return await asyncio.to_thread(self._get_sync, token)

    def _get_sync(self, token: str) -> list[Track] | None:
        with sqlite3.connect(self._path, timeout=5) as connection:
            row = connection.execute(
                "SELECT created_at, tracks_json FROM query_results WHERE token = ?",
                (token,),
            ).fetchone()
        if row is None:
            return None

        created_at, payload = row
        if time.time() - created_at >= self._ttl_seconds:
            with sqlite3.connect(self._path, timeout=5) as connection:
                connection.execute(
                    "DELETE FROM query_results WHERE token = ?",
                    (token,),
                )
            return None

        values = json.loads(payload)
        return [Track(**value) for value in values]


def _secure_url(value: Any) -> str | None:
    if not isinstance(value, str) or not value.startswith("https://"):
        return None
    return value


def parse_tracks(payload: dict[str, Any]) -> list[Track]:
    entries = payload.get("results")
    if not isinstance(entries, list):
        return []

    tracks: list[Track] = []
    seen_ids: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("kind") != "song":
            continue
        track_id = entry.get("trackId")
        title = entry.get("trackName")
        artist = entry.get("artistName")
        if not track_id or not isinstance(title, str) or not isinstance(artist, str):
            continue

        stable_id = str(track_id)
        if stable_id in seen_ids:
            continue
        seen_ids.add(stable_id)

        artwork = _secure_url(entry.get("artworkUrl100"))
        if artwork:
            artwork = artwork.replace("100x100bb", "600x600bb")
        duration_ms = entry.get("trackTimeMillis")
        tracks.append(
            Track(
                track_id=stable_id,
                title=title,
                artist=artist,
                album=str(entry.get("collectionName") or ""),
                artwork_url=artwork,
                preview_url=_secure_url(entry.get("previewUrl")),
                track_url=_secure_url(entry.get("trackViewUrl")),
                duration_ms=duration_ms if isinstance(duration_ms, int) else None,
            )
        )
        if len(tracks) >= SEARCH_LIMIT:
            break
    return tracks


async def _search_country(
    session: aiohttp.ClientSession,
    query: str,
    country: str,
) -> list[Track]:
    params = {
        "term": query,
        "entity": "song",
        "limit": str(SEARCH_LIMIT),
        "country": country,
    }
    async with session.get(ITUNES_SEARCH_URL, params=params) as response:
        response.raise_for_status()
        payload = await response.json(content_type=None)
    if not isinstance(payload, dict):
        raise ValueError(f"Unexpected iTunes response for storefront {country}")
    return parse_tracks(payload)


async def search_tracks(query: str) -> SearchResult:
    cleaned_query = query.strip()[:120]
    if not cleaned_query:
        return SearchResult([], ())

    timeout = aiohttp.ClientTimeout(total=SEARCH_TIMEOUT_SECONDS)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        results = await asyncio.gather(
            *(
                _search_country(session, cleaned_query, country)
                for country in SEARCH_COUNTRIES
            ),
            return_exceptions=True,
        )

    country_tracks: list[list[Track]] = []
    seen_ids: set[str] = set()
    failed_countries: list[str] = []
    successful_requests = 0
    for country, result in zip(SEARCH_COUNTRIES, results):
        if isinstance(result, BaseException) and not isinstance(result, Exception):
            raise result
        if isinstance(result, Exception):
            logger.warning(
                "iTunes storefront %s search failed: %s",
                country,
                result,
            )
            failed_countries.append(country)
            continue
        successful_requests += 1
        country_tracks.append(result)

    if successful_requests == 0:
        raise CatalogUnavailableError("All iTunes storefront searches failed")

    tracks: list[Track] = []
    for index in range(SEARCH_LIMIT):
        for storefront_tracks in country_tracks:
            if index >= len(storefront_tracks):
                continue
            track = storefront_tracks[index]
            if track.track_id in seen_ids:
                continue
            seen_ids.add(track.track_id)
            tracks.append(track)
            if len(tracks) >= SEARCH_LIMIT:
                break
        if len(tracks) >= SEARCH_LIMIT:
            break
    return SearchResult(tracks, tuple(failed_countries))


def _results_keyboard(token: str, tracks: list[Track]) -> InlineKeyboardMarkup:
    rows = []
    for index, track in enumerate(tracks):
        label = f"{index + 1}. {track.short_title} — {track.artist}"
        rows.append(
            [
                InlineKeyboardButton(
                    text=label[:64],
                    callback_data=f"track:{token}:{index}",
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _track_keyboard(track: Track) -> InlineKeyboardMarkup:
    rows = []
    # Preview-only catalog URLs stay external; no audio file_id is created.
    if track.preview_url:
        rows.append(
            [
                InlineKeyboardButton(
                    text="▶️ Rasmiy 30 soniyalik preview",
                    url=track.preview_url,
                )
            ]
        )
    if track.track_url:
        rows.append(
            [
                InlineKeyboardButton(
                    text="🍎 Apple Music’da ochish",
                    url=track.track_url,
                )
            ]
        )
    youtube_music_url = "https://music.youtube.com/search?" + urlencode(
        {"q": f"{track.artist} {track.title}"}
    )
    rows.append(
        [
            InlineKeyboardButton(
                text="🎧 YouTube Music’da qidirish",
                url=youtube_music_url,
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _track_caption(track: Track) -> str:
    lines = [
        f"🎵 {html.escape(track.title)}",
        f"🎤 {html.escape(track.artist)}",
    ]
    if track.album:
        lines.append(f"💿 {html.escape(track.album)}")
    if track.duration_text:
        lines.append(f"⏱ {track.duration_text}")
    lines.append("\nPreview qisqa; to‘liq tinglash uchun rasmiy manbani oching 👇")
    return "\n".join(lines)


def build_router(store: ResultStore) -> Router:
    router = Router()

    async def run_search(message: Message, query: str) -> None:
        cleaned_query = query.strip()[:120]
        if not cleaned_query:
            await message.answer("🔎 Qo‘shiq yoki ijrochi nomini yozing.")
            return

        status = await message.answer(f"🔎 Qidiryapman: {cleaned_query}")
        try:
            result = await search_tracks(cleaned_query)
        except (aiohttp.ClientError, TimeoutError, ValueError, CatalogUnavailableError):
            logger.exception("Music search failed for %r", cleaned_query)
            await status.edit_text(
                "⚠️ Qidiruv xizmati hozir javob bermadi. Birozdan keyin urinib ko‘ring."
            )
            return

        if not result.tracks:
            message_text = (
                f"😕 «{cleaned_query}» bo‘yicha natija topilmadi. "
                "Imlo yoki boshqa nom bilan urinib ko‘ring."
            )
            if result.failed_countries:
                message_text += "\n\nAyrim musiqa kataloglariga ulanib bo‘lmadi."
            await status.edit_text(message_text)
            return

        token = await store.put(result.tracks)
        message_text = (
            f"🎶 {len(result.tracks)} ta natija topildi.\n"
            "Kerakli qo‘shiqni tanlang 👇"
        )
        if result.failed_countries:
            message_text += "\n\nℹ️ Ayrim kataloglar vaqtincha javob bermadi."
        await status.edit_text(
            message_text,
            reply_markup=_results_keyboard(token, result.tracks),
        )

    @router.message(CommandStart())
    async def start_handler(message: Message) -> None:
        await message.answer(
            "Assalomu alaykum! 👋 Qo‘shiq yoki ijrochi nomini yozing — "
            "men rasmiy katalogdan qidiraman. Mavjud preview va tinglash "
            "havolalarini ko‘rsataman. 🎵"
        )

    @router.message(Command("search"))
    async def search_command(message: Message, command: CommandObject) -> None:
        await run_search(message, command.args or "")

    @router.message(F.text & ~F.text.startswith("/"))
    async def text_search(message: Message) -> None:
        if message.chat.type != ChatType.PRIVATE or not message.text:
            return
        await run_search(message, message.text)

    @router.callback_query(F.data == "search")
    async def search_prompt(callback: CallbackQuery) -> None:
        await callback.answer()
        if isinstance(callback.message, Message):
            await callback.message.answer("🔎 Qo‘shiq yoki ijrochi nomini yozing.")

    @router.callback_query(F.data.startswith("track:"))
    async def track_selected(callback: CallbackQuery) -> None:
        if not callback.data or not isinstance(callback.message, Message):
            await callback.answer()
            return

        parts = callback.data.split(":")
        if len(parts) != 3 or not parts[2].isdigit():
            await callback.answer()
            return

        tracks = await store.get(parts[1])
        index = int(parts[2])
        if tracks is None or index >= len(tracks):
            await callback.answer(
                "Natijalar eskirdi. Qaytadan qidiring.",
                show_alert=True,
            )
            return

        await callback.answer()
        track = tracks[index]
        caption = _track_caption(track)
        markup = _track_keyboard(track)
        if track.artwork_url:
            try:
                await callback.message.answer_photo(
                    photo=track.artwork_url,
                    caption=caption,
                    parse_mode=ParseMode.HTML,
                    reply_markup=markup,
                )
                return
            except TelegramBadRequest as exc:
                logger.warning(
                    "Album artwork could not be sent for track %s: %s",
                    track.track_id,
                    exc,
                )
        await callback.message.answer(
            caption,
            parse_mode=ParseMode.HTML,
            reply_markup=markup,
        )

    return router


async def health(request: web.Request) -> web.Response:
    # Render checks this endpoint while the bot polls Telegram in the same process.
    return web.json_response({"status": "ok", "service": "tingla"})


async def run() -> None:
    load_local_env()
    bot_token = os.environ.get("BOT_TOKEN", "").strip()
    if not bot_token:
        raise SystemExit("BOT_TOKEN muhit o‘zgaruvchisi sozlanmagan.")

    port = int(os.environ.get("PORT", "10000"))
    cache_path = Path(os.environ.get("CACHE_DB", "data/cache.db"))
    store = ResultStore(cache_path)
    await asyncio.to_thread(store.initialize)

    bot = Bot(token=bot_token)
    dispatcher = Dispatcher()
    dispatcher.include_router(build_router(store))

    web_app = web.Application()
    web_app.router.add_get("/", health)
    web_app.router.add_get("/health", health)
    web_runner = web.AppRunner(web_app)
    await web_runner.setup()
    site = web.TCPSite(web_runner, "0.0.0.0", port)
    await site.start()
    logger.info("Health-check server started on port %s", port)

    try:
        await dispatcher.start_polling(bot, drop_pending_updates=True)
    finally:
        await web_runner.cleanup()
        await bot.session.close()


def main() -> None:
    logging.basicConfig(
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        level=logging.INFO,
    )
    asyncio.run(run())


if __name__ == "__main__":
    main()
