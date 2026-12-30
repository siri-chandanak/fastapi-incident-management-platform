from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from incident_platform.db.session import get_db_session
from incident_platform.repositories.user import UserRepository
from incident_platform.services.user import UserService

DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_db_session),
]


async def get_user_service(
    request: Request,
    session: DatabaseSession,
) -> UserService:

    repository = UserRepository(session)

    return UserService(
        session=session,
        repository=repository,
        password_manager=request.app.state.password_manager,
    )


UserServiceDependency = Annotated[
    UserService,
    Depends(get_user_service),
]
