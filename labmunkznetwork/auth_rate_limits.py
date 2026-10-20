import hashlib
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import caches
from django.core.cache.backends.base import InvalidCacheBackendError


@dataclass(frozen=True)
class RateLimitResult:
    limited: bool
    attempts: int
    limit: int
    window_seconds: int


def get_client_ip(request):
    forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded_for:
        return forwarded_for.split(",", 1)[0].strip()

    return request.META.get("REMOTE_ADDR", "unknown")


def check_auth_rate_limit(request, action, identity, identity_limit, ip_limit):
    window_seconds = getattr(settings, "AUTH_RATE_LIMIT_WINDOW_SECONDS", 900)
    identity = (identity or "").strip().lower()

    ip_result = _hit_limit(f"{action}:ip", get_client_ip(request), ip_limit, window_seconds)
    identity_result = None
    if identity:
        identity_result = _hit_limit(f"{action}:identity", identity, identity_limit, window_seconds)

    limited = ip_result.limited or bool(identity_result and identity_result.limited)
    return limited, window_seconds


def clear_auth_identity_rate_limit(action, identity):
    identity = (identity or "").strip().lower()
    if not identity:
        return

    _get_cache().delete(_key(f"{action}:identity", identity))


def _hit_limit(scope, value, limit, window_seconds):
    key = _key(scope, value)
    cache = _get_cache()

    if cache.add(key, 1, window_seconds):
        attempts = 1
    else:
        try:
            attempts = cache.incr(key)
        except ValueError:
            cache.set(key, 1, window_seconds)
            attempts = 1

    return RateLimitResult(
        limited=attempts > limit,
        attempts=attempts,
        limit=limit,
        window_seconds=window_seconds,
    )


def _key(scope, value):
    normalized = str(value or "unknown").strip().lower()
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    return f"auth-rate-limit:{scope}:{digest}"


def _get_cache():
    try:
        return caches["auth_rate_limit"]
    except InvalidCacheBackendError:
        return caches["default"]
