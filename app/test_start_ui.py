import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from telegram.constants import ParseMode

from app import config, handlers


class StartUiTests(unittest.IsolatedAsyncioTestCase):
    async def test_start_sends_winter_art_and_owner_name(self):
        message = SimpleNamespace(reply_photo=AsyncMock())
        update = SimpleNamespace(
            message=message,
            effective_user=SimpleNamespace(first_name="Ali"),
        )
        context = SimpleNamespace(bot=SimpleNamespace(username="winter_music_bot"))

        await handlers.cmd_start(update, context)

        message.reply_photo.assert_awaited_once()
        call = message.reply_photo.await_args.kwargs
        self.assertIn(config.BOT_NAME, call["caption"])
        self.assertIn(config.OWNER_NAME, call["caption"])
        self.assertEqual(call["parse_mode"], ParseMode.HTML)
        self.assertEqual(Path(call["photo"].name).name, "winter_music.png")


if __name__ == "__main__":
    unittest.main()
