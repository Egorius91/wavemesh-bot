"""Legacy billing must never become a second writer in SaaS client mode."""
import os
import unittest
from unittest.mock import AsyncMock, Mock, patch

from bot.services import subscription_billing as billing
from bot.services import yookassa_recurring as provider


CONFLICT = {
    "WAVEMESH_SAAS_CLIENT_MODE": "true",
    "WAVEMESH_LEGACY_COMMERCIAL_WRITES_ENABLED": "true",
    "WAVEMESH_LEGACY_SUBSCRIPTION_BILLING_ENABLED": "true",
}
DENIED = "^LEGACY_SUBSCRIPTION_BILLING_DISABLED$"


class LegacyBillingGateTests(unittest.IsolatedAsyncioTestCase):
    async def test_no_scan_with_conflicting_flags(self):
        with patch.dict(os.environ, CONFLICT), patch.object(
            billing, "get_due_subscriptions", return_value=[]
        ) as scan:
            with self.assertRaisesRegex(RuntimeError, DENIED):
                await billing.process_due_subscriptions(Mock())
            scan.assert_not_called()

    async def test_preimported_job_cannot_create_an_order_or_charge(self):
        subscription = dict(id=14, tariff_id=2, user_id=3, price_rub=100, payment_method_id="synthetic")
        with (
            patch.dict(os.environ, CONFLICT),
            patch.object(billing, "get_open_recurring_order", return_value=None) as lookup,
            patch.object(billing, "create_pending_order", return_value=(0, "test")) as create,
            patch.object(billing, "save_order_subscription_context") as save,
            patch.object(billing, "create_yookassa_recurring_payment", AsyncMock()) as charge,
            patch.object(billing, "_handle_payment", AsyncMock()),
        ):
            with self.assertRaisesRegex(RuntimeError, DENIED):
                await billing.process_due_subscription(subscription, Mock())
            lookup.assert_not_called()
            create.assert_not_called()
            save.assert_not_called()
            charge.assert_not_awaited()

    async def test_provider_reference_refuses_before_transport_or_credentials(self):
        with (
            patch.dict(os.environ, CONFLICT),
            patch.object(provider, "get_yookassa_credentials") as credentials,
            patch.object(provider.aiohttp, "ClientSession", side_effect=AssertionError("transport")) as client,
        ):
            with self.assertRaisesRegex(RuntimeError, DENIED):
                await provider.create_yookassa_recurring_payment(
                    amount_rub=100, order_id="test", description="test", payment_method_id="synthetic"
                )
            client.assert_not_called()
            credentials.assert_not_called()
