"""Diagnostics for private Telegram delivery. Never format an exception body."""
from __future__ import annotations

# InternalApiError.code is remote input. Even a well-formed opaque string
# might be a token, so only allow the labels used by this workflow.
_API_CODES = frozenset({
    "ACCESS_MATERIAL_NOT_READY", "INTERNAL_API_INVALID_RESPONSE",
    "INTERNAL_API_NETWORK_ERROR", "INTERNAL_API_TIMEOUT", "INTERNAL_API_DISABLED",
    "LOCAL_PROJECTION_FAILED", "LOCAL_PROJECTION_NOT_APPLICABLE",
    "LOCAL_PROJECTION_NOT_READY", "LOCAL_PROJECTION_RETRY", "PRIVATE_CHAT_REQUIRED",
    "PAYMENT_RETURN_TOKEN_EXPIRED", "PAYMENT_RETURN_TOKEN_INVALID",
    "PAYMENT_RETURN_TOKEN_NOT_FOUND",
})
_FAILURES = frozenset({
    "TimeoutError", "ConnectionError", "OSError", "RuntimeError", "ValueError",
    "TypeError", "KeyError", "AttributeError", "ValidationError", "InternalApiError",
    "TelegramBadRequest", "TelegramForbiddenError", "TelegramNetworkError",
    "TelegramRetryAfter", "TelegramServerError",
})
_SITES = {
    "__main__": "main",
    "main": "main",
    "bot.services.internal_api": "api",
    "bot.handlers.user.payments.payment_return": "payment_return",
    "bot.handlers.user.onboarding": "onboarding",
    "bot.utils.onboarding_delivery": "delivery",
    "bot.utils.key_sender_core": "key_sender",
    "bot.utils.text": "message",
}


def failure_location(error: BaseException) -> str:
    """Keep the last known application frame without source, locals or chained errors."""
    name = type(error).__name__
    kind = name if name in _FAILURES else "OtherError"
    site = "external"
    frame = error.__traceback__
    while frame is not None:
        label = _SITES.get(frame.tb_frame.f_globals.get("__name__"))
        if label:
            site = f"{label}:{frame.tb_lineno}"
        frame = frame.tb_next
    return f"kind={kind} site={site}"


def api_failure(error) -> str:
    code = error.code if type(error.code) is str and error.code in _API_CODES else "OTHER"
    status = error.status if type(error.status) is int and 100 <= error.status <= 599 else None
    retryable = error.retryable if type(error.retryable) is bool else None
    return f"code={code} status={status} retryable={retryable} {failure_location(error)}"
