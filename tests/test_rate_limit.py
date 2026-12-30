import asyncio
import os
from collections.abc import AsyncIterator
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from httpx import AsyncClient
from redis.asyncio import Redis
from redis.exceptions import (
    ConnectionError as RedisConnectionError,
)
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
)

from incident_platform.config import (
    RedisSettings,
    get_redis_settings,
)
from incident_platform.core.exceptions import AppError
from incident_platform.core.rate_limit import (
    RateLimiter,
    RateLimitPolicy,
)
from incident_platform.core.redis import create_redis_client

pytestmark = pytest.mark.asyncio


RegistrationContext = tuple[
    AsyncClient,
    async_sessionmaker[AsyncSession],
    str,
]

RedisContext = tuple[
    Redis,
    RedisSettings,
]


@pytest_asyncio.fixture
async def redis_context() -> AsyncIterator[RedisContext]:
    if os.getenv("INCIDENT_RUN_REDIS_TESTS") != "1":
        pytest.skip("Redis integration tests are disabled")

    settings = get_redis_settings()

    assert settings.rate_limit_namespace.startswith("incident-platform:test:")

    client = create_redis_client(settings)

    try:
        assert await client.ping()

        try:
            yield client, settings

        finally:
            # Delete only keys belonging to this test.
            async for key in client.scan_iter(match=(f"{settings.rate_limit_namespace}:*")):
                await client.delete(key)

    finally:
        await client.aclose()


async def test_rate_limit_exceeded(
    redis_context: RedisContext,
) -> None:
    client, settings = redis_context

    limiter = RateLimiter(client, settings)

    policy = RateLimitPolicy(
        scope="test:limit",
        limit=3,
        window_seconds=30,
    )

    for _ in range(3):
        await limiter.enforce(
            policy,
            "test-user",
        )

    with pytest.raises(AppError) as exc:
        await limiter.enforce(
            policy,
            "test-user",
        )

    assert exc.value.status_code == 429
    assert exc.value.code == "RATE_LIMIT_EXCEEDED"
    assert int(exc.value.headers["Retry-After"]) > 0


async def test_rate_limit_identity_isolation(
    redis_context: RedisContext,
) -> None:
    client, settings = redis_context

    limiter = RateLimiter(client, settings)

    policy = RateLimitPolicy(
        scope="test:identity",
        limit=1,
        window_seconds=30,
    )

    await limiter.enforce(policy, "user-a")

    with pytest.raises(AppError) as exc:
        await limiter.enforce(policy, "user-a")

    assert exc.value.status_code == 429

    # Another identity should remain unaffected.
    await limiter.enforce(policy, "user-b")


async def test_rate_limit_expiration(
    redis_context: RedisContext,
) -> None:
    client, settings = redis_context

    limiter = RateLimiter(client, settings)

    policy = RateLimitPolicy(
        scope="test:expiration",
        limit=1,
        window_seconds=1,
    )

    await limiter.enforce(
        policy,
        "test-user",
    )

    # Wait until the Redis window expires.
    await asyncio.sleep(1.1)

    # A new window must permit another request.
    await limiter.enforce(
        policy,
        "test-user",
    )


async def test_distributed_concurrent_rate_limit(
    redis_context: RedisContext,
) -> None:
    first_client, settings = redis_context

    second_client = create_redis_client(settings)

    first_limiter = RateLimiter(
        first_client,
        settings,
    )

    second_limiter = RateLimiter(
        second_client,
        settings,
    )

    policy = RateLimitPolicy(
        scope="test:concurrency",
        limit=5,
        window_seconds=60,
    )

    async def attempt(
        limiter: RateLimiter,
    ) -> bool:
        try:
            await limiter.enforce(
                policy,
                "shared-user",
            )

        except AppError as exc:
            if exc.status_code != 429:
                raise

            return False

        return True

    try:
        results = await asyncio.gather(
            *(attempt(first_limiter if index % 2 == 0 else second_limiter) for index in range(20))
        )

        assert results.count(True) == 5
        assert results.count(False) == 15

    finally:
        await second_client.aclose()


async def test_redis_unavailable_fail_closed() -> None:
    client = AsyncMock(spec=Redis)

    client.eval.side_effect = RedisConnectionError("Simulated Redis connection failure")

    limiter = RateLimiter(
        client,
        get_redis_settings(),
    )

    policy = RateLimitPolicy(
        scope="test:outage",
        limit=5,
        window_seconds=60,
    )

    with pytest.raises(AppError) as exc:
        await limiter.enforce(
            policy,
            "test-user",
        )

    assert exc.value.status_code == 503
    assert exc.value.code == "RATE_LIMIT_UNAVAILABLE"


@pytest.mark.usefixtures("redis_context")
@pytest.mark.parametrize(
    ("endpoint", "expected_statuses"),
    [
        ("register", [201, 409, 409]),
        ("login", [401] * 5),
        ("password-reset", [202] * 3),
        ("password-reset/confirm", [400] * 20),
    ],
)
async def test_auth_endpoint_rate_limits(
    registration_context: RegistrationContext,
    endpoint: str,
    expected_statuses: list[int],
) -> None:
    client, _, email = registration_context

    url = f"/api/v1/auth/{endpoint}"

    payload: dict[str, str]

    if endpoint == "register":
        payload = {
            "name": "Rate Limit Test",
            "email": email,
            "password": "Secure-Test-Password-2026!",
        }

    elif endpoint == "login":
        payload = {
            "email": email,
            "password": "Secure-Test-Password-2026!",
        }

    elif endpoint == "password-reset":
        payload = {
            "email": email,
        }

    else:
        payload = {
            "token": "a" * 43,
            "new_password": ("Secure-New-Password-2026!"),
            "confirm_password": ("Secure-New-Password-2026!"),
        }

    for expected_status in expected_statuses:
        response = await client.post(
            url,
            json=payload,
        )

        assert response.status_code == expected_status

    blocked_response = await client.post(
        url,
        json=payload,
    )

    assert blocked_response.status_code == 429

    assert int(blocked_response.headers["Retry-After"]) > 0
