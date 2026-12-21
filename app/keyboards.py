"""Telegram inline keyboards."""
from __future__ import annotations

from urllib.parse import quote_plus, urlencode

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from .music import Track


def main(bot_username: str | None) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton("🎶 Qidiruvni boshlash", callback_data="act|search")],
        [
            InlineKeyboardButton("👑 Bot haqida", callback_data="act|info"),
            InlineKeyboardButton("💡 Yordam", callback_data="act|help"),
        ],
    ]
    if bot_username:
        share_url = "https://t.me/share/url?" + urlencode(
            {
                "url": f"https://t.me/{bot_username}",
                "text": "❄️ Winter Music — qo‘shiq qidirish boti 🎶",
            }
        )
        rows.append([InlineKeyboardButton("📨 Do‘stlarga ulashish", url=share_url)])
    return InlineKeyboardMarkup(rows)


def results(token: str, tracks: list[Track]) -> InlineKeyboardMarkup:
    rows = []
    for index, track in enumerate(tracks):
        label = f"🎵 {track.short_title} — {track.artist} · {track.provider}"
        rows.append(
            [
                InlineKeyboardButton(
                    label[:64],
                    callback_data=f"track|{token}|{index}",
                )
            ]
        )
    rows.append([InlineKeyboardButton("🔄 Boshqa qo‘shiq qidirish", callback_data="act|search")])
    return InlineKeyboardMarkup(rows)


def track_actions(track: Track) -> InlineKeyboardMarkup:
    rows = []
    if track.provider == "Jamendo":
        if track.track_url:
            rows.append(
                [InlineKeyboardButton("🎧 Jamendo’da tinglash", url=track.track_url)]
            )
        if track.license_url:
            rows.append(
                [InlineKeyboardButton("📜 Trek litsenziyasi", url=track.license_url)]
            )
    else:
        if track.preview_url:
            rows.append(
                [
                    InlineKeyboardButton(
                        "▶️ 30 soniyalik preview",
                        url=track.preview_url,
                    )
                ]
            )
        if track.track_url:
            rows.append(
                [InlineKeyboardButton("🍎 Apple Music’da ochish", url=track.track_url)]
            )
        youtube_query = quote_plus(f"{track.artist} {track.title}")
        rows.append(
            [
                InlineKeyboardButton(
                    "▶️ YouTube’da topish",
                    url=f"https://www.youtube.com/results?search_query={youtube_query}",
                )
            ]
        )
    rows.append([InlineKeyboardButton("🔄 Yana qidirish", callback_data="act|search")])
    return InlineKeyboardMarkup(rows)
