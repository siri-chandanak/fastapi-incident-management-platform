from anyio import CapacityLimiter, to_thread
from argon2 import PasswordHasher, Type
from argon2.exceptions import (
    InvalidHashError,
    VerificationError,
)


class PasswordManager:
    def __init__(self) -> None:

        self._hasher = PasswordHasher(
            time_cost=2,
            memory_cost=19456,
            parallelism=1,
            hash_len=32,
            salt_len=16,
            type=Type.ID,
        )

        self._limiter = CapacityLimiter(4)

    async def hash_password(
        self,
        password: str,
    ) -> str:

        return await to_thread.run_sync(
            self._hasher.hash,
            password,
            limiter=self._limiter,
        )

    async def verify_password(
        self,
        password: str,
        password_hash: str,
    ) -> bool:

        try:
            return await to_thread.run_sync(
                self._hasher.verify,
                password_hash,
                password,
                limiter=self._limiter,
            )

        except (
            VerificationError,
            InvalidHashError,
        ):
            return False
