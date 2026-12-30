from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff

from incident_platform.config import RedisSettings


def create_redis_client(
    settings: RedisSettings,
) -> Redis:
    return Redis.from_url(
        settings.redis_url.get_secret_value(),
        decode_responses=True,
        max_connections=(settings.redis_max_connections),
        socket_connect_timeout=(settings.redis_timeout_seconds),
        socket_timeout=(settings.redis_timeout_seconds),
        health_check_interval=30,
        retry=Retry(NoBackoff(), 0),
    )
