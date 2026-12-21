"""Search iTunes and Jamendo catalogs and cache short-lived callback results."""
from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import aiohttp

ITUNES_SEARCH_URL = "https://itunes.apple.com/search"
JAMENDO_TRACKS_URL = "https://api.jamendo.com/v3.0/tracks/"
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
    provider: str = "iTunes"
    license_url: str | None = None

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


@dataclass(frozen=True, slots=True)
class SearchResponse:
    tracks: list[Track]
    jamendo_configured: bool
    jamendo_available: bool


def _https_url(value: Any) -> str | None:
    if not isinstance(value, str) or not value.startswith("https://"):
        return None
    return value


def _jamendo_license_url(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    parts = urlsplit(value)
    if parts.scheme not in {"http", "https"} or parts.hostname != "creativecommons.org":
        return None
    return urlunsplit(("https", parts.netloc, parts.path, parts.query, parts.fragment))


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


async def _get_json(url: str, params: dict[str, str]) -> dict[str, Any]:
    timeout = aiohttp.ClientTimeout(total=SEARCH_TIMEOUT_SECONDS)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.get(url, params=params) as response:
            response.raise_for_status()
            payload = await response.json(content_type=None)
    if not isinstance(payload, dict):
        raise ValueError("Music provider returned an unexpected response")
    return payload


async def _search_itunes(query: str) -> list[Track]:
    payload = await _get_json(
        ITUNES_SEARCH_URL,
        {
            "term": query,
            "entity": "song",
            "limit": str(SEARCH_LIMIT),
            "country": "UZ",
        },
    )
    return parse_tracks(payload)


def parse_jamendo_tracks(payload: dict[str, Any]) -> list[Track]:
    """Parse Jamendo results, keeping their required provider and license links."""
    headers = payload.get("headers")
    if isinstance(headers, dict) and headers.get("status") != "success":
        message = headers.get("error_message") or "Jamendo API request failed"
        raise ValueError(str(message))

    entries = payload.get("results")
    if not isinstance(entries, list):
        return []

    tracks: list[Track] = []
    seen_ids: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        track_id = entry.get("id")
        title = entry.get("name")
        artist = entry.get("artist_name")
        if not track_id or not isinstance(title, str) or not isinstance(artist, str):
            continue

        stable_id = str(track_id)
        if stable_id in seen_ids:
            continue
        seen_ids.add(stable_id)

        duration = entry.get("duration")
        tracks.append(
            Track(
                track_id=f"jamendo:{stable_id}",
                title=title.strip(),
                artist=artist.strip(),
                album=str(entry.get("album_name") or ""),
                artwork_url=_https_url(entry.get("album_image")),
                preview_url=None,
                track_url=_https_url(entry.get("shareurl"))
                or _https_url(entry.get("shorturl")),
                duration_ms=duration * 1000 if isinstance(duration, int) else None,
                provider="Jamendo",
                license_url=_jamendo_license_url(entry.get("license_ccurl")),
            )
        )
        if len(tracks) >= SEARCH_LIMIT:
            break
    return tracks


async def _search_jamendo(query: str, client_id: str) -> list[Track]:
    common_params = {
        "client_id": client_id,
        "format": "json",
        "limit": str(SEARCH_LIMIT),
        "type": "single albumtrack",
        "include": "licenses",
        "imagesize": "600",
    }
    payloads = await asyncio.gather(
        _get_json(
            JAMENDO_TRACKS_URL,
            {**common_params, "namesearch": query},
        ),
        _get_json(
            JAMENDO_TRACKS_URL,
            {**common_params, "artist_name": query},
        ),
    )

    tracks: list[Track] = []
    seen_ids: set[str] = set()
    for payload in payloads:
        for track in parse_jamendo_tracks(payload):
            if track.track_id in seen_ids:
                continue
            seen_ids.add(track.track_id)
            tracks.append(track)
            if len(tracks) >= SEARCH_LIMIT:
                return tracks
    return tracks


async def search(query: str, jamendo_client_id: str = "") -> SearchResponse:
    cleaned_query = query.strip()[:120]
    if not cleaned_query:
        return SearchResponse([], bool(jamendo_client_id), bool(jamendo_client_id))

    providers = [_search_itunes(cleaned_query)]
    if jamendo_client_id:
        providers.append(_search_jamendo(cleaned_query, jamendo_client_id))

    results = await asyncio.gather(*providers, return_exceptions=True)
    itunes_result = results[0]
    jamendo_result = results[1] if jamendo_client_id else None
    errors: list[Exception] = []

    itunes_tracks: list[Track] = []
    if isinstance(itunes_result, Exception):
        errors.append(itunes_result)
    else:
        itunes_tracks = itunes_result

    jamendo_tracks: list[Track] = []
    jamendo_available = not jamendo_client_id
    if isinstance(jamendo_result, Exception):
        errors.append(jamendo_result)
    elif jamendo_result is not None:
        jamendo_tracks = jamendo_result
        jamendo_available = True

    if not itunes_tracks and not jamendo_tracks and errors:
        raise errors[0]

    tracks = (itunes_tracks + jamendo_tracks)[:SEARCH_LIMIT]
    return SearchResponse(
        tracks=tracks,
        jamendo_configured=bool(jamendo_client_id),
        jamendo_available=jamendo_available,
    )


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
