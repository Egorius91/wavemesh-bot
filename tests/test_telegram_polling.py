import ast
import importlib.util
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "telegram_polling_under_test", ROOT / "bot/services/telegram_polling.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class TelegramQueue:
    """Stateful double for Telegram's documented destructive drop flag."""

    def __init__(self, updates, failure=None, lose_reply=False):
        self.updates = list(updates)
        self.webhook_present = True
        self.calls = 0
        self.failure = failure
        self.lose_reply = lose_reply

    async def delete_webhook(self, *, drop_pending_updates):
        self.calls += 1
        if self.failure is not None:
            raise self.failure
        self.webhook_present = False
        if drop_pending_updates:
            self.updates.clear()
        if self.lose_reply:
            raise TimeoutError("synthetic reply loss")
        return True


class PollingPreparation(unittest.IsolatedAsyncioTestCase):
    async def test_existing_queued_updates_survive_polling_preparation(self):
        queue = TelegramQueue([101, 102, 103])
        await MODULE.prepare_polling(queue)
        self.assertEqual(queue.updates, [101, 102, 103])
        self.assertFalse(queue.webhook_present)
        self.assertEqual(queue.calls, 1)

    async def test_empty_queue_can_switch_to_polling(self):
        queue = TelegramQueue([])
        await MODULE.prepare_polling(queue)
        self.assertEqual(queue.updates, [])
        self.assertFalse(queue.webhook_present)

    async def test_failure_propagates_without_retry_or_queue_consumption(self):
        failure = RuntimeError("synthetic failure")
        queue = TelegramQueue([101], failure=failure)
        with self.assertRaises(RuntimeError) as caught:
            await MODULE.prepare_polling(queue)
        self.assertIs(caught.exception, failure)
        self.assertEqual(queue.updates, [101])
        self.assertEqual(queue.calls, 1)

    async def test_lost_reply_keeps_updates_and_does_not_repeat_transition(self):
        queue = TelegramQueue([101, 102], lose_reply=True)
        with self.assertRaises(TimeoutError):
            await MODULE.prepare_polling(queue)
        self.assertFalse(queue.webhook_present)
        self.assertEqual(queue.updates, [101, 102])
        self.assertEqual(queue.calls, 1)

    def test_real_entrypoint_prepares_transport_before_polling(self):
        tree = ast.parse((ROOT / "main.py").read_text(encoding="utf-8"))
        preparation = [n for n in ast.walk(tree) if isinstance(n, ast.Await)
                       and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Name)
                       and n.value.func.id == "prepare_polling"]
        polling = [n for n in ast.walk(tree) if isinstance(n, ast.Await)
                   and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Attribute)
                   and n.value.func.attr == "start_polling"]
        self.assertEqual(len(preparation), 1)
        self.assertEqual(len(polling), 1)
        self.assertLess(preparation[0].lineno, polling[0].lineno)
        self.assertFalse(any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                             and n.func.attr == "delete_webhook" for n in ast.walk(tree)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
