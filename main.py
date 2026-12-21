#!/usr/bin/env python3
"""Winter Music entry point with a Render health-check endpoint."""
from __future__ import annotations

import logging
import time

from aiohttp import web
from telegram import BotCommand, Update
from telegram.ext import ApplicationBuilder

from app import config, handlers

logging.basicConfig(
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("winter_music")

BOT_USERNAME: str | None = None


async def health(request: web.Request) -> web.Response:
    return web.json_response(
        {
            "status": "ok",
            "bot": BOT_USERNAME,
            "name": config.BOT_NAME,
            "version": config.BOT_VERSION,
            "uptime_seconds": int(time.time() - config.START_TIME),
        }
    )


async def post_init(application) -> None:
    global BOT_USERNAME

    bot = await application.bot.get_me()
    BOT_USERNAME = bot.username
    await application.bot.set_my_commands(
        [
            BotCommand("start", "❄️ Winter Music’ni boshlash"),
            BotCommand("search", "🔎 Qo‘shiq qidirish"),
            BotCommand("help", "💡 Yordam"),
            BotCommand("info", "👑 Bot va egasi haqida"),
        ]
    )
    await application.bot.set_my_short_description(
        f"❄️ Musiqa qidiruvi 🎶 · Egasi: {config.OWNER_NAME}"
    )
    await application.bot.set_my_description(
        f"❄️ {config.BOT_NAME} — qo‘shiq va ijrochi qidiruvi.\n"
        "🎧 Rasmiy preview va tinglash havolalari.\n"
        f"👑 Egasi: {config.OWNER_NAME}"
    )

    web_app = web.Application()
    web_app.router.add_get("/", health)
    web_app.router.add_get("/health", health)
    runner = web.AppRunner(web_app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", config.PORT)
    await site.start()
    application.bot_data["health_runner"] = runner
    logger.info("Bot @%s ishga tushdi; health porti: %s", BOT_USERNAME, config.PORT)


async def post_shutdown(application) -> None:
    runner = application.bot_data.get("health_runner")
    if runner is not None:
        await runner.cleanup()


def main() -> None:
    if not config.BOT_TOKEN:
        raise SystemExit(
            "BOT_TOKEN topilmadi. Mahalliy ishga tushirish uchun .env fayliga, "
            "Render uchun Environment sozlamalariga token kiriting."
        )

    application = (
        ApplicationBuilder()
        .token(config.BOT_TOKEN)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )
    handlers.register(application)
    logger.info("Telegram polling boshlandi")
    application.run_polling(
        drop_pending_updates=True,
        allowed_updates=Update.ALL_TYPES,
    )


if __name__ == "__main__":
    main()
