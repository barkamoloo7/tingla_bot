"""Search iTunes song metadata and retain short-lived callback results."""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from typing import Any

import aiohttp

ITUNES_SEARCH_URL = "https://itunes.apple.com/search"
SEARCH_LIMIT = 10
SEARCH_TIMEOUT_SECONDS = 12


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
        return title if len(title) <= 42 else title[:39] + "…"

    @property
    def duration_text(self) -> str | None:
        if not self.duration_ms or self.duration_ms < 0:
            return None
        seconds = self.duration_ms // 1000
        minutes, seconds = divmod(seconds, 60)
        return f"{minutes}:{seconds:02d}"


def _https_url(value: Any) -> str | None:
    if not isinstance(value, str) or not value.startswith("https://"):
        return None
    return value


def parse_tracks(payload: dict[str, Any]) -> list[Track]:
    """Turn the public iTunes Search API response into usable song results."""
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

        artwork = _https_url(entry.get("artworkUrl100"))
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
                preview_url=_https_url(entry.get("previewUrl")),
                track_url=_https_url(entry.get("trackViewUrl")),
                duration_ms=duration_ms if isinstance(duration_ms, int) else None,
            )
        )
        if len(tracks) >= SEARCH_LIMIT:
            break
    return tracks


async def search(query: str) -> list[Track]:
    cleaned_query = query.strip()[:120]
    if not cleaned_query:
        return []

    timeout = aiohttp.ClientTimeout(total=SEARCH_TIMEOUT_SECONDS)
    params = {
        "term": cleaned_query,
        "entity": "song",
        "limit": str(SEARCH_LIMIT),
        "country": "UZ",
    }
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.get(ITUNES_SEARCH_URL, params=params) as response:
            response.raise_for_status()
            payload = await response.json(content_type=None)
    if not isinstance(payload, dict):
        raise ValueError("iTunes API returned an unexpected response")
    return parse_tracks(payload)


class ResultCache:
    """In-memory result cache used to map Telegram buttons to search results."""

    def __init__(self, ttl_seconds: int = 900, max_size: int = 256) -> None:
        self._ttl_seconds = ttl_seconds
        self._max_size = max_size
        self._items: dict[str, tuple[float, list[Track]]] = {}

    def put(self, tracks: list[Track]) -> str:
        self._purge()
        token = uuid.uuid4().hex[:10]
        self._items[token] = (time.monotonic(), tracks)
        while len(self._items) > self._max_size:
            self._items.pop(next(iter(self._items)))
        return token

    def get(self, token: str) -> list[Track] | None:
        item = self._items.get(token)
        if item is None:
            return None
        created_at, tracks = item
        if time.monotonic() - created_at >= self._ttl_seconds:
            self._items.pop(token, None)
            return None
        return tracks

    def _purge(self) -> None:
        now = time.monotonic()
        expired = [
            token
            for token, (created_at, _) in self._items.items()
            if now - created_at >= self._ttl_seconds
        ]
        for token in expired:
            self._items.pop(token, None)
