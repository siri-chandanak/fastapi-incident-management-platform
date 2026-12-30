import hashlib
import secrets
from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from incident_platform.config import EmailSettings
from incident_platform.core.exceptions import AppError
from incident_platform.core.security import PasswordManager
from incident_platform.repositories.password_reset import (
    PasswordResetRepository,
)
from incident_platform.repositories.user import UserRepository
from incident_platform.schemas.auth import (
    PasswordResetConfirm,
    PasswordResetRequest,
)


@dataclass(frozen=True, slots=True)
class ResetDelivery:
    email: str
    token: str = field(repr=False)


def hash_reset_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def invalid_reset_token() -> AppError:
    return AppError(
        message="Invalid or expired password reset token",
        code="INVALID_RESET_TOKEN",
        status_code=400,
    )


class PasswordResetService:
    def __init__(
        self,
        session: AsyncSession,
        password_manager: PasswordManager,
        settings: EmailSettings,
    ) -> None:
        self._session = session
        self._password_manager = password_manager
        self._settings = settings

        self._users = UserRepository(session)
        self._tokens = PasswordResetRepository(session)

    async def request_reset(
        self,
        payload: PasswordResetRequest,
    ) -> ResetDelivery | None:
        raw_token = secrets.token_urlsafe(32)
        token_hash = hash_reset_token(raw_token)

        async with self._session.begin():
            user = await self._users.get_by_email(payload.email)

            if user is None:
                return None

            user = await self._users.get_by_id_fresh(
                user.id,
                for_update=True,
            )

            if user is None or not user.is_active:
                return None

            now = await self._tokens.database_now()

            expires_at = now + timedelta(minutes=(self._settings.password_reset_token_minutes))

            await self._tokens.create(
                user_id=user.id,
                token_hash=token_hash,
                expires_at=expires_at,
            )

            delivery = ResetDelivery(
                email=user.email,
                token=raw_token,
            )

        return delivery

    async def confirm_reset(
        self,
        payload: PasswordResetConfirm,
    ) -> str:
        raw_token = payload.token.get_secret_value()
        token_hash = hash_reset_token(raw_token)

        # First transaction: reject invalid tokens
        # before performing expensive password hashing.
        async with self._session.begin():
            user_id = await self._tokens.get_valid_user_id(token_hash)

        if user_id is None:
            raise invalid_reset_token()

        # Hash outside the database transaction.
        password_hash = await self._password_manager.hash_password(
            payload.new_password.get_secret_value()
        )

        # Second transaction: lock the user and revalidate.
        async with self._session.begin():
            user = await self._users.get_by_id_fresh(
                user_id,
                for_update=True,
            )

            if user is None or not user.is_active:
                raise invalid_reset_token()

            reset_token = await self._tokens.get_by_hash(token_hash)

            now = await self._tokens.database_now()

            if (
                reset_token is None
                or reset_token.user_id != user.id
                or reset_token.used_at is not None
                or reset_token.expires_at <= now
            ):
                raise invalid_reset_token()

            user.password_hash = password_hash

            # Invalidate previously issued JWTs.
            user.auth_version += 1

            # Consume the reset token.
            reset_token.used_at = now

            await self._session.flush()

            # Invalidate all other outstanding reset tokens.
            await self._tokens.invalidate_other_tokens(
                user_id=user.id,
                consumed_token_id=reset_token.id,
            )

            recipient = user.email

        return recipient
