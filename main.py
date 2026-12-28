"""
Точка входа WaveMesh Telegram бота.

Инициализирует бота, диспетчер, применяет миграции и запускает polling.
"""
import asyncio
import logging
from logging.handlers import RotatingFileHandler
import os
import signal
import sys
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from config import BOT_TOKEN
from database.migrations import run_migrations
from database.access_shadow_outbox_triggers import ensure_access_shadow_outbox_triggers
from bot.services.branding import apply_wavemesh_branding_defaults

from bot.services.vpn_api import close_all_clients
from bot.services import scheduler as scheduler_module
from bot.services.expiry_notifications import check_and_send_expiry_notifications as clean_expiry_notifications
from bot.services.expired_key_reconciler import run_expired_key_reconciler
from bot.services.subscription_billing import run_subscription_billing_scheduler
from bot.services.access_shadow_outbox import (
    ensure_access_shadow_outbox_schema,
    start_access_shadow_outbox_worker,
    stop_access_shadow_outbox_worker,
)
from bot.services.access_shadow_reconciliation import (
    run_access_shadow_startup_reconciliation,
)
from bot.services.internal_api import (
    internal_api_client,
    startup_probe as internal_api_startup_probe,
)
from bot.services.runtime_mode import (
    LEGACY_SUBSCRIPTION_BILLING_FLAG,
    env_flag,
    legacy_subscription_billing_enabled,
    saas_client_mode_enabled,
)
from bot.services.telegram_polling import prepare_polling
from bot.services.admin_provisioning import start_admin_provisioning_worker, stop_admin_provisioning_worker
from bot.services.access_replacement import start_access_replacement_worker, stop_access_replacement_worker
from bot.services.startup_policy import (
    InternalApiStartupRequired,
    enforce_internal_api_startup,
)
from bot.services.xui_write_guard import install_xui_write_guard
from bot.services.commercial_write_guard import install_commercial_write_guard
from bot.services.private_diagnostics import failure_location

scheduler_module.check_and_send_expiry_notifications = clean_expiry_notifications
run_daily_tasks = scheduler_module.run_daily_tasks
run_update_check_scheduler = scheduler_module.run_update_check_scheduler
run_traffic_sync_scheduler = scheduler_module.run_traffic_sync_scheduler

# Install before importing routers so `from bot.services.billing import ...`
# statements inside handlers receive already-guarded entry points.
install_commercial_write_guard()

from bot.handlers.user import router as user_router
from bot.handlers.admin import admin_router

os.makedirs("logs", exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] [%(name)s] - %(message)s",
    handlers=[
        logging.StreamHandler(),
        RotatingFileHandler(
            "logs/bot.log",
            maxBytes=1024 * 1024,
            backupCount=3,
            encoding="utf-8"
        )
    ]
)

logging.getLogger("aiohttp").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

_BACKGROUND_TASKS: list[asyncio.Task] = []


def _log_legacy_task_state(flag_name: str, *, enabled: bool) -> None:
    """Keep the original audit labels separate from the task factories."""
    state = "enabled" if enabled else "disabled"
    if flag_name == "WAVEMESH_LEGACY_DAILY_TASKS_ENABLED":
        logger.info("legacy daily tasks %s by WAVEMESH_LEGACY_DAILY_TASKS_ENABLED", state)
    elif flag_name == "WAVEMESH_LEGACY_UPDATE_CHECK_ENABLED":
        logger.info("legacy update check %s by WAVEMESH_LEGACY_UPDATE_CHECK_ENABLED", state)
    elif flag_name == "WAVEMESH_LEGACY_TRAFFIC_SYNC_ENABLED":
        logger.info("legacy traffic sync %s by WAVEMESH_LEGACY_TRAFFIC_SYNC_ENABLED", state)
    elif flag_name == "WAVEMESH_LEGACY_EXPIRED_RECONCILER_ENABLED":
        logger.info("legacy expired subscription reconciler %s by WAVEMESH_LEGACY_EXPIRED_RECONCILER_ENABLED", state)
    elif flag_name == LEGACY_SUBSCRIPTION_BILLING_FLAG:
        logger.info("legacy subscription billing %s by WAVEMESH_LEGACY_SUBSCRIPTION_BILLING_ENABLED", state)
    else:
        logger.warning("Unclassified legacy background task %s", state)


def start_legacy_background_tasks(bot: Bot) -> None:
    """Start optional legacy jobs only after authoritative startup succeeds."""
    if _BACKGROUND_TASKS:
        return

    task_specs = [
        (
            "WAVEMESH_LEGACY_DAILY_TASKS_ENABLED",
            "legacy daily tasks",
            lambda: run_daily_tasks(bot),
        ),
        (
            "WAVEMESH_LEGACY_UPDATE_CHECK_ENABLED",
            "legacy update check",
            lambda: run_update_check_scheduler(bot),
        ),
        (
            "WAVEMESH_LEGACY_TRAFFIC_SYNC_ENABLED",
            "legacy traffic sync",
            lambda: run_traffic_sync_scheduler(bot),
        ),
        (
            "WAVEMESH_LEGACY_EXPIRED_RECONCILER_ENABLED",
            "legacy expired subscription reconciler",
            run_expired_key_reconciler,
        ),
        (
            LEGACY_SUBSCRIPTION_BILLING_FLAG,
            "legacy subscription billing",
            lambda: run_subscription_billing_scheduler(
                bot,
                interval_seconds=300,
            ),
        ),
    ]

    for flag_name, task_name, coroutine_factory in task_specs:
        if flag_name == LEGACY_SUBSCRIPTION_BILLING_FLAG:
            if not legacy_subscription_billing_enabled():
                logger.info("Legacy subscription billing disabled by runtime policy")
                continue
        elif not env_flag(flag_name, default=not saas_client_mode_enabled()):
            _log_legacy_task_state(flag_name, enabled=False)
            continue
        _BACKGROUND_TASKS.append(
            asyncio.create_task(
                coroutine_factory(),
                name=task_name.replace(" ", "-"),
            )
        )
        _log_legacy_task_state(flag_name, enabled=True)


async def stop_legacy_background_tasks() -> None:
    """Cancel jobs created after a successful startup."""
    tasks = list(_BACKGROUND_TASKS)
    _BACKGROUND_TASKS.clear()

    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)


async def on_startup(bot: Bot):
    """Действия при запуске бота."""
    logger.info("🚀 Бот запускается...")

    install_xui_write_guard()

    saas_mode = saas_client_mode_enabled()
    internal_api_ready = await internal_api_startup_probe()
    try:
        enforce_internal_api_startup(
            internal_api_ready=internal_api_ready,
            saas_client_mode=saas_mode,
        )
    except InternalApiStartupRequired as error:
        logger.critical(
            "WaveMesh SaaS startup blocked: code=%s",
            error.code,
        )
        raise

    run_migrations()
    apply_wavemesh_branding_defaults()
    ensure_access_shadow_outbox_schema()
    ensure_access_shadow_outbox_triggers()

    access_shadow_enabled = env_flag(
        "WAVEMESH_ACCESS_SHADOW_SYNC_ENABLED",
        default=False,
    )

    if internal_api_ready and access_shadow_enabled:
        start_access_shadow_outbox_worker()
        await run_access_shadow_startup_reconciliation()
    elif internal_api_ready:
        logger.info(
            "WaveMesh access shadow worker and reconciliation are disabled"
        )

    if saas_mode:
        logger.info("WaveMesh SaaS client mode is enabled")

    bot_info = await bot.get_me()
    bot.my_username = bot_info.username
    logger.info(f"✅ Бот запущен: @{bot_info.username}")

    start_legacy_background_tasks(bot)
    if internal_api_ready and saas_mode:
        start_admin_provisioning_worker()
        start_access_replacement_worker()

    from bot.utils.update_block import is_update_blocked, get_blocked_message
    if is_update_blocked():
        from config import ADMIN_IDS
        from aiogram.types import InlineKeyboardButton
        from aiogram.utils.keyboard import InlineKeyboardBuilder

        msg = get_blocked_message()
        builder = InlineKeyboardBuilder()
        builder.row(InlineKeyboardButton(text="✅ OK", callback_data="dismiss_msg"))
        kb = builder.as_markup()

        for admin_id in ADMIN_IDS:
            try:
                await bot.send_message(
                    chat_id=admin_id,
                    text=msg,
                    reply_markup=kb,
                    parse_mode="HTML"
                )
            except Exception as e:
                logger.warning(f"Не удалось отправить уведомление о блокировке админу {admin_id}: {e}")


async def on_shutdown(bot: Bot):
    """Действия при остановке бота."""
    logger.info("🛑 Бот останавливается...")

    await stop_legacy_background_tasks()
    await stop_access_shadow_outbox_worker()
    await stop_admin_provisioning_worker()
    await stop_access_replacement_worker()
    await close_all_clients()
    await internal_api_client.close()

    logger.info("✅ Бот остановлен")


async def main():
    """Главная функция запуска бота."""
    from bot.middlewares.parse_mode_fallback import SafeParseSession

    session = SafeParseSession()
    bot = Bot(token=BOT_TOKEN, session=session)
    storage = MemoryStorage()
    dp = Dispatcher(storage=storage)

    from bot.middlewares.private_commercial import install_private_commercial_boundary
    install_private_commercial_boundary(dp)

    from bot.middlewares.bot_blocked import BotBlockedResetMiddleware
    from bot.middlewares.internal_api_shadow import InternalApiDashboardShadowMiddleware

    bot_blocked_reset = BotBlockedResetMiddleware()
    internal_api_dashboard_shadow = InternalApiDashboardShadowMiddleware()

    dp.message.outer_middleware(bot_blocked_reset)
    dp.callback_query.outer_middleware(bot_blocked_reset)
    dp.message.outer_middleware(internal_api_dashboard_shadow)
    dp.callback_query.outer_middleware(internal_api_dashboard_shadow)

    dp.include_router(admin_router)
    dp.include_router(user_router)

    from aiogram.exceptions import TelegramNetworkError
    from aiogram.types import ErrorEvent

    @dp.errors()
    async def global_error_handler(event: ErrorEvent):
        exception = event.exception
        if isinstance(exception, TelegramNetworkError):
            logger.warning("Нет связи с Telegram API: %s", failure_location(exception))
            return True

        if (
            isinstance(exception, RuntimeError)
            and str(exception).startswith(
                "Legacy commercial operation blocked by WaveMesh runtime mode:"
            )
        ):
            callback = getattr(event.update, "callback_query", None)
            if callback is not None:
                try:
                    await callback.answer(
                        "Оплата через старый контур временно недоступна. Используйте новый WaveMesh кабинет.",
                        show_alert=True,
                    )
                except Exception as answer_error:
                    logger.warning(
                        "Не удалось показать уведомление о блокировке legacy-оплаты: %s",
                        failure_location(answer_error),
                    )
            logger.warning("Legacy commercial callback blocked safely: %s", failure_location(exception))
            return True

        logger.error("Необработанная ошибка: %s", failure_location(exception))
        return True

    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)

    await prepare_polling(bot)

    try:
        await dp.start_polling(bot)
    finally:
        await stop_legacy_background_tasks()
        await stop_admin_provisioning_worker()
        await stop_access_replacement_worker()
        await close_all_clients()
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Получен сигнал остановки")
