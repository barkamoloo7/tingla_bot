"""Uzbek-language bot messages."""
from __future__ import annotations

import html

from . import config
from .music import Track


def esc(value: object) -> str:
    return html.escape(str(value if value is not None else ""))


START = """Assalomu alaykum, <b>{name}</b>! 👋

🎶 Men <b>{bot_name}</b>man — qo‘shiq nomi yoki ijrochisini yozing, topilganlarini chiroyli ro‘yxat qilib beraman.

✨ Har bir trekda rasmiy 30 soniyalik preview (mavjud bo‘lsa), albom rasmi va Apple Music / YouTube havolalari bor.

ℹ️ Natijalar iTunes katalogidan olinadi. To‘liq qo‘shiq katalogning mavjudligiga bog‘liq; bu bot ruxsatsiz MP3 yuklab bermaydi.

Boshlash uchun qo‘shiq nomini yuboring 👇"""

HELP = """<b>🛠 Tingla’dan foydalanish</b>

🔎 Qo‘shiq yoki ijrochi nomini yozing.
🎵 Natijadan trekni tanlang.
▶️ Preview’ni tinglang yoki rasmiy musiqa sahifasini oching.

<code>/start</code> — boshlash
<code>/search nom</code> — qidirish
<code>/help</code> — yordam
<code>/info</code> — bot haqida

💡 Aniqroq natija uchun qo‘shiq nomi va ijrochi ismini birga yozing."""

INFO = """<b>🎧 {bot_name}</b>

👑 Egasi: <b>{owner}</b>
📦 Versiya: <code>{version}</code>
🎼 Katalog: iTunes Search API
🔗 Tinglash: rasmiy preview va musiqa havolalari

Qidiruv natijalari katalog va hudud bo‘yicha farq qilishi mumkin."""

PROMPT = "🔎 Qidirish uchun qo‘shiq yoki ijrochi nomini yozing."
SEARCHING = "✨ <b>Qidiryapman:</b> «{query}»"
RESULTS = "🎶 <b>{count} ta natija topildi</b>\n\nTinglamoqchi bo‘lgan trekni tanlang 👇"
NO_RESULTS = """😕 <b>Natija topilmadi.</b>

«{query}» bo‘yicha trek chiqmadi. Imlo yoki boshqa nom bilan urinib ko‘ring."""
SEARCH_ERROR = """⚠️ <b>Qidiruv xizmati hozir javob bermadi.</b>

Birozdan keyin qayta urinib ko‘ring."""
EXPIRED = "⏳ Bu qidiruv eskirgan. Qo‘shiqni qaytadan qidiring."
UNKNOWN = "🤔 Bu buyruqni tushunmadim. <code>/help</code> ni yuboring."


def track_card(track: Track) -> str:
    lines = [f"🎵 <b>{esc(track.title)}</b>", f"🎤 {esc(track.artist)}"]
    if track.album:
        lines.append(f"💿 {esc(track.album)}")
    if track.duration_text:
        lines.append(f"⏱ {track.duration_text}")
    lines.append("\nQuyidan preview yoki rasmiy manbani tanlang 👇")
    return "\n".join(lines)


def info_text() -> str:
    return INFO.format(
        bot_name=esc(config.BOT_NAME),
        owner=esc(config.OWNER_NAME),
        version=esc(config.BOT_VERSION),
    )
