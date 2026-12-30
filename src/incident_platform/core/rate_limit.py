import hashlib
import hmac
import logging
import math
from dataclasses import dataclass

from redis.asyncio import Redis
from redis.exceptions import RedisError

from incident_platform.config import RedisSettings
from incident_platform.core.exceptions import AppError

logger = logging.getLogger(__name__)


RATE_LIMIT_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
local ttl = redis.call('PTTL', KEYS[1])

if count == 1 or ttl < 0 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
    ttl = redis.call('PTTL', KEYS[1])
end

return {count, ttl}
"""


@dataclass(frozen=True, slots=True)
class RateLimitPolicy:
    scope: str
    limit: int
    window_seconds: int


REGISTER_IP = RateLimitPolicy(
    scope="register:ip",
    limit=10,
    window_seconds=900,
)

REGISTER_ACCOUNT = RateLimitPolicy(
    scope="register:account",
    limit=3,
    window_seconds=3600,
)

LOGIN_IP = RateLimitPolicy(
    scope="login:ip",
    limit=30,
    window_seconds=60,
)

LOGIN_ACCOUNT = RateLimitPolicy(
    scope="login:account",
    limit=5,
    window_seconds=300,
)

PASSWORD_RESET_IP = RateLimitPolicy(
    scope="password-reset:ip",
    limit=10,
    window_seconds=900,
)

PASSWORD_RESET_ACCOUNT = RateLimitPolicy(
    scope="password-reset:account",
    limit=3,
    window_seconds=900,
)

PASSWORD_RESET_CONFIRM_IP = RateLimitPolicy(
    scope="password-reset-confirm:ip",
    limit=20,
    window_seconds=900,
)


class RateLimiter:
    def __init__(
        self,
        redis_client: Redis,
        settings: RedisSettings,
    ) -> None:
        self._redis = redis_client
        self._namespace = settings.rate_limit_namespace

        self._secret = settings.rate_limit_key_secret.get_secret_value().encode("utf-8")

    def _build_key(
        self,
        policy: RateLimitPolicy,
        identifier: str,
    ) -> str:
        normalized = identifier.strip().lower()

        value = (f"{policy.scope}:{normalized}").encode()

        digest = hmac.new(
            self._secret,
            value,
            hashlib.sha256,
        ).hexdigest()

        return f"{self._namespace}:{policy.scope}:{digest}"

    async def enforce(
        self,
        policy: RateLimitPolicy,
        identifier: str,
    ) -> None:
        key = self._build_key(
            policy,
            identifier,
        )

        try:
            result = await self._redis.eval(
                RATE_LIMIT_SCRIPT,
                1,
                key,
                policy.window_seconds,
            )

        except RedisError as exc:
            logger.warning("Redis rate limiter unavailable")

            raise AppError(
                message=("Request protection is temporarily unavailable. Please try again."),
                code="RATE_LIMIT_UNAVAILABLE",
                status_code=503,
                headers={"Retry-After": "1"},
            ) from exc

        count = int(result[0])
        ttl_ms = int(result[1])

        if count > policy.limit:
            retry_after = max(
                1,
                math.ceil(ttl_ms / 1000),
            )

            raise AppError(
                message=("Too many requests. Please try again later."),
                code="RATE_LIMIT_EXCEEDED",
                status_code=429,
                headers={"Retry-After": str(retry_after)},
            )
