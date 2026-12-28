"""Private delivery failures must remain useful without logging the delivery."""
from datetime import datetime, timezone
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from aiogram.types import Chat, Message, User
from bot.handlers.user.payments import payment_return as flow
from bot.services.internal_api import InternalApiError


OWNER = 743851291
ACCESS = "access-fixture-402"
LINK = "https://entry.example.invalid/n/private-fixture-402"
TOKEN = "pay_" + "Z" * 32


class PaymentReturnLogTests(unittest.IsolatedAsyncioTestCase):
    async def invoke(self, resolution, render, level):
        user = User(id=OWNER, is_bot=False, first_name="Test")
        message = Message(
            message_id=1, date=datetime.now(timezone.utc), from_user=user,
            chat=Chat(id=OWNER, type="private"), text="/start " + TOKEN,
        )
        verified = flow.VerifiedReadyPaymentReturn(
            access_id=ACCESS, telegram_id=OWNER, subscription_url=LINK,
            access={}, material={"material_version": 2},
        )
        with (
            patch("database.requests.get_or_create_user", return_value=({}, False)),
            patch.object(flow, "schedule_telegram_user_upsert"),
            patch.object(flow.internal_api_client, "resolve_payment_return", resolution),
            patch.object(flow, "load_verified_ready_payment_return", AsyncMock(return_value=verified)),
            patch("bot.utils.key_sender_core.render_key_delivery_page", render),
            patch.object(flow, "materialize_ready_payment_return", AsyncMock()) as project,
            patch.object(flow, "safe_edit_or_send", AsyncMock()) as reply,
            self.assertLogs(flow.logger, level=level) as events,
        ):
            await flow.payment_return_deeplink(message, AsyncMock(), SimpleNamespace(args=TOKEN))
        resolution.assert_awaited_once_with(TOKEN)
        project.assert_not_awaited()
        reply.assert_awaited_once()
        self.assertNotIn(LINK, reply.await_args.args[1])
        self.assertEqual(len(events.records), 1)
        record = events.records[0]
        self.assertEqual(record.levelname, level)
        self.assertFalse(any(value in events.output[0] for value in (LINK, TOKEN, ACCESS, str(OWNER))),
                         "private data reached the formatted log")
        self.assertIsNone(record.exc_info)
        self.assertIsNone(record.exc_text)
        self.assertTrue(all(type(value) in (str, bool, int, type(None)) for value in record.args))
        return record.getMessage()

    async def test_error_from_rendering_verified_subscription(self):
        async def reject(message, *, raw_value, **kwargs):
            raise ValueError("invalid delivery " + raw_value)

        render = AsyncMock(side_effect=reject)
        result = await self.invoke(
            AsyncMock(return_value={"status": "ready", "access_id": ACCESS}), render, "ERROR"
        )
        render.assert_awaited_once()
        self.assertEqual(render.await_args.kwargs["raw_value"], LINK)
        self.assertIn("ready-material", result)
        self.assertIn("ValueError", result)

    async def test_remote_code_is_not_a_log_label(self):
        render = AsyncMock()
        error = InternalApiError(LINK, code=LINK + "\n" + TOKEN, status=503, retryable=True)
        result = await self.invoke(AsyncMock(side_effect=error), render, "WARNING")
        render.assert_not_awaited()
        self.assertIn("resolution", result)
        self.assertIn("status=503", result)
        self.assertIn("retryable=True", result)
