"""Prepare the existing polling transport while retaining queued Telegram updates."""
from typing import Protocol


class WebhookClient(Protocol):
    async def delete_webhook(self, *, drop_pending_updates: bool) -> bool: ...


async def prepare_polling(bot: WebhookClient) -> None:
    await bot.delete_webhook(drop_pending_updates=False)
