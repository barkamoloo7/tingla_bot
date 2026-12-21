"""Telegram commands, search flow, and song selection callbacks."""
from __future__ import annotations

import logging
from pathlib import Path

import aiohttp
from telegram import Update
from telegram.constants import ChatType, ParseMode
from telegram.error import TelegramError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from . import config, keyboards, music, texts

logger = logging.getLogger(__name__)
cache = music.ResultCache()
Context = ContextTypes.DEFAULT_TYPE
START_IMAGE = Path(__file__).resolve().parent.parent / "assets" / "winter_music.png"


async def _reply(message, text: str, reply_markup=None):
    return await message.reply_text(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=reply_markup,
    )


async def cmd_start(update: Update, context: Context) -> None:
    if not update.message:
        return
    user = update.effective_user
    name = texts.esc(user.first_name if user else "do‘stim")
    caption = texts.START.format(
        name=name,
        bot_name=texts.esc(config.BOT_NAME),
        owner=texts.esc(config.OWNER_NAME),
        catalog=texts.catalog_name(),
    )
    markup = keyboards.main(context.bot.username)
    try:
        with START_IMAGE.open("rb") as image:
            await update.message.reply_photo(
                photo=image,
                caption=caption,
                parse_mode=ParseMode.HTML,
                reply_markup=markup,
            )
    except (OSError, TelegramError):
        logger.exception("Winter Music welcome image could not be sent")
        await _reply(update.message, caption, markup)


async def cmd_help(update: Update, context: Context) -> None:
    if update.message:
        await _reply(
            update.message,
            texts.HELP.format(owner=texts.esc(config.OWNER_NAME)),
            keyboards.main(context.bot.username),
        )


async def cmd_info(update: Update, context: Context) -> None:
    if update.message:
        await _reply(update.message, texts.info_text(), keyboards.main(context.bot.username))


async def cmd_search(update: Update, context: Context) -> None:
    if not update.message:
        return
    query = " ".join(context.args or []).strip()
    if not query:
        await _reply(update.message, texts.PROMPT)
        return
    await _run_search(update.message, context, query)


async def _run_search(message, context: Context, query: str) -> None:
    cleaned_query = query.strip()[:120]
    if not cleaned_query:
        await _reply(message, texts.PROMPT)
        return

    status = await _reply(
        message,
        texts.SEARCHING.format(query=texts.esc(cleaned_query)),
    )
    try:
        search_result = await music.search(cleaned_query, config.JAMENDO_CLIENT_ID)
    except (aiohttp.ClientError, TimeoutError, TypeError, ValueError):
        logger.exception("Music search provider failed for query %r", cleaned_query)
        await status.edit_text(texts.SEARCH_ERROR, parse_mode=ParseMode.HTML)
        return

    tracks = search_result.tracks
    if not tracks:
        note = (
            texts.JAMENDO_UNAVAILABLE
            if search_result.jamendo_configured and not search_result.jamendo_available
            else ""
        )
        await status.edit_text(
            texts.NO_RESULTS.format(query=texts.esc(cleaned_query)) + note,
            parse_mode=ParseMode.HTML,
            reply_markup=keyboards.main(context.bot.username),
        )
        return

    token = cache.put(tracks)
    note = (
        texts.JAMENDO_UNAVAILABLE
        if search_result.jamendo_configured and not search_result.jamendo_available
        else ""
    )
    await status.edit_text(
        texts.RESULTS.format(
            query=texts.esc(cleaned_query),
            count=len(tracks),
        ) + note,
        parse_mode=ParseMode.HTML,
        reply_markup=keyboards.results(token, tracks),
    )


async def on_text(update: Update, context: Context) -> None:
    if (
        not update.message
        or not update.message.text
        or not update.effective_chat
        or update.effective_chat.type != ChatType.PRIVATE
    ):
        return
    query = update.message.text.strip()
    if query:
        await _run_search(update.message, context, query)


async def on_callback(update: Update, context: Context) -> None:
    callback = update.callback_query
    if not callback or not callback.data:
        return

    if callback.data == "act|search":
        await callback.answer()
        if callback.message:
            await context.bot.send_message(callback.message.chat.id, texts.PROMPT)
        return
    if callback.data == "act|help":
        await callback.answer()
        if callback.message:
            await context.bot.send_message(
                callback.message.chat.id,
                texts.HELP.format(owner=texts.esc(config.OWNER_NAME)),
                parse_mode=ParseMode.HTML,
            )
        return
    if callback.data == "act|info":
        await callback.answer()
        if callback.message:
            await context.bot.send_message(
                callback.message.chat.id,
                texts.info_text(),
                parse_mode=ParseMode.HTML,
            )
        return
    if not callback.data.startswith("track|") or not callback.message:
        await callback.answer()
        return

    parts = callback.data.split("|")
    if len(parts) != 3 or not parts[2].isdigit():
        await callback.answer()
        return
    tracks = cache.get(parts[1])
    index = int(parts[2])
    if tracks is None or index >= len(tracks):
        await callback.answer(texts.EXPIRED, show_alert=True)
        return

    await callback.answer()
    track = tracks[index]
    chat_id = callback.message.chat.id
    caption = texts.track_card(track)
    markup = keyboards.track_actions(track)
    if track.artwork_url:
        try:
            await context.bot.send_photo(
                chat_id=chat_id,
                photo=track.artwork_url,
                caption=caption,
                parse_mode=ParseMode.HTML,
                reply_markup=markup,
            )
            return
        except TelegramError:
            logger.warning("Album artwork could not be sent for track %s", track.track_id)
    await context.bot.send_message(
        chat_id=chat_id,
        text=caption,
        parse_mode=ParseMode.HTML,
        reply_markup=markup,
    )


async def on_error(update: object, context: Context) -> None:
    error = context.error
    logger.error(
        "Unhandled Telegram handler error: %r",
        error,
        exc_info=(type(error), error, error.__traceback__) if error else None,
    )


async def unknown_command(update: Update, context: Context) -> None:
    if update.message:
        await _reply(update.message, texts.UNKNOWN)


def register(application: Application) -> None:
    application.add_handler(CommandHandler("start", cmd_start))
    application.add_handler(CommandHandler(["help", "yordam"], cmd_help))
    application.add_handler(CommandHandler("info", cmd_info))
    application.add_handler(CommandHandler(["search", "s"], cmd_search))
    application.add_handler(CallbackQueryHandler(on_callback))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    application.add_handler(MessageHandler(filters.COMMAND, unknown_command))
    application.add_error_handler(on_error)
