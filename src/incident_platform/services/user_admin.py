from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from incident_platform.core.enums import UserRole
from incident_platform.core.exceptions import (
    ForbiddenError,
    ResourceNotFoundError,
    UnauthorizedError,
)
from incident_platform.models import User
from incident_platform.repositories.user import UserRepository
from incident_platform.schemas.user import UserResponse


class UserAdminService:
    def __init__(
        self,
        session: AsyncSession,
        repository: UserRepository,
    ) -> None:

        self._session = session
        self._repository = repository

    async def _require_administrator(
        self,
        actor_id: UUID,
        *,
        for_update: bool = False,
    ) -> User:

        actor = await self._repository.get_by_id_fresh(
            actor_id,
            for_update=for_update,
        )

        if actor is None or not actor.is_active:
            raise UnauthorizedError("Invalid or inactive account")

        if actor.role != UserRole.ADMINISTRATOR:
            raise ForbiddenError("Administrator permissions required")

        return actor

    async def _get_mutation_target(
        self,
        actor_id: UUID,
        target_id: UUID,
    ) -> User:

        await self._repository.lock_user_administration()

        await self._require_administrator(
            actor_id,
            for_update=True,
        )

        if actor_id == target_id:
            raise ForbiddenError("Administrators cannot modify their own role or activation status")

        target = await self._repository.get_by_id_fresh(
            target_id,
            for_update=True,
        )

        if target is None:
            raise ResourceNotFoundError("User not found")

        return target

    async def list_users(
        self,
        actor_id: UUID,
        *,
        role: UserRole | None = None,
        is_active: bool | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[UserResponse]:

        async with self._session.begin():
            await self._require_administrator(actor_id)

            users = await self._repository.list_users(
                role=role,
                is_active=is_active,
                limit=limit,
                offset=offset,
            )

            response = [UserResponse.model_validate(user) for user in users]

        return response

    async def get_user(
        self,
        actor_id: UUID,
        target_id: UUID,
    ) -> UserResponse:

        async with self._session.begin():
            await self._require_administrator(actor_id)

            user = await self._repository.get_by_id_fresh(target_id)

            if user is None:
                raise ResourceNotFoundError("User not found")

            response = UserResponse.model_validate(user)

        return response

    async def change_role(
        self,
        actor_id: UUID,
        target_id: UUID,
        role: UserRole,
    ) -> UserResponse:

        async with self._session.begin():
            target = await self._get_mutation_target(
                actor_id,
                target_id,
            )

            target.role = role

            await self._session.flush()
            await self._session.refresh(target)

            response = UserResponse.model_validate(target)

        return response

    async def change_active_status(
        self,
        actor_id: UUID,
        target_id: UUID,
        is_active: bool,
    ) -> UserResponse:

        async with self._session.begin():
            target = await self._get_mutation_target(
                actor_id,
                target_id,
            )

            target.is_active = is_active

            await self._session.flush()
            await self._session.refresh(target)

            response = UserResponse.model_validate(target)

        return response
