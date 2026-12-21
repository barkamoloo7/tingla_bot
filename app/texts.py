"""Uzbek-language bot messages."""
from __future__ import annotations

import html

from . import config
from .music import Track


def esc(value: object) -> str:
    return html.escape(str(value if value is not None else ""))


START = """🌟 Assalomu alaykum, <b>{name}</b>!

🎧 <b>{bot_name}</b> — musiqani topishning oson yo‘li.

🔎 Qo‘shiq yoki ijrochi nomini yozing.
🎼 Natijalardan kerakli trekni tanlang.
▶️ Mavjud bo‘lsa rasmiy preview’ni tinglang yoki musiqani rasmiy sahifasidan oching.

👑 <b>Bot egasi:</b> {owner}
🎵 <b>Katalog:</b> {catalog}

Boshlash uchun nomini yuboring 👇"""

HELP = """<b>🛠 Winter Music’dan foydalanish</b>

🔎 Qo‘shiq nomi yoki ijrochini yuboring.
🎵 Chiqqan natijalardan kerakli trekni bosing.
▶️ Preview mavjud bo‘lsa tinglang yoki rasmiy musiqa sahifasiga o‘ting.

<code>/start</code> — boshlash
<code>/search nom</code> — qidirish
<code>/help</code> — yordam
<code>/info</code> — bot haqida

💡 Aniqroq topish uchun qo‘shiq nomi va ijrochi ismini birga yozing.
👑 Bot egasi: <b>{owner}</b>"""

INFO = """<b>🎧 {bot_name}</b>

👑 Egasi: <b>{owner}</b>
📦 Versiya: <code>{version}</code>
🎼 Katalog: {catalog}
🔗 Tinglash: rasmiy preview va musiqa sahifalari

Qidiruv natijalari katalog va hudud bo‘yicha farq qilishi mumkin."""

PROMPT = "🔎 Qidirish uchun qo‘shiq yoki ijrochi nomini yozing."
SEARCHING = "✨ <b>Qidiryapman:</b> «{query}»"
RESULTS = "🎶 <b>«{query}»</b>\n✨ {count} ta natija topildi.\n\nKerakli trekni tanlang 👇"
JAMENDO_NOT_CONFIGURED = (
    "\n\nℹ️ Jamendo katalogi ulanmagan. Litsenziyali mustaqil treklarni qidirish uchun "
    "Render’da <code>JAMENDO_CLIENT_ID</code> ni sozlang."
)
JAMENDO_UNAVAILABLE = (
    "\n\n⚠️ Jamendo hozir javob bermadi; quyida iTunes natijalari ko‘rsatilgan."
)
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
    if track.provider == "Jamendo":
        lines.append("🎼 Manba: Jamendo · ijrochi va trek sahifasi ko‘rsatilgan")
        lines.append("\nTinglash va litsenziyani ko‘rish uchun tugmani bosing 👇")
    else:
        lines.append("\nQuyidan preview yoki rasmiy manbani tanlang 👇")
    return "\n".join(lines)


def info_text() -> str:
    return INFO.format(
        bot_name=esc(config.BOT_NAME),
        owner=esc(config.OWNER_NAME),
        version=esc(config.BOT_VERSION),
        catalog=catalog_name(),
    )


def catalog_name() -> str:
    catalogs = ["iTunes"]
    if config.JAMENDO_CLIENT_ID:
        catalogs.append("Jamendo")
    return esc(" + ".join(catalogs))
