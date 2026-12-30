from uuid import UUID

from fastapi import APIRouter, Query, status

from incident_platform.api.dependencies import (
    AdministratorUser,
    CurrentUser,
    UserAdminServiceDependency,
)
from incident_platform.core.enums import UserRole
from incident_platform.schemas.error import ErrorResponse
from incident_platform.schemas.user import (
    UserActiveUpdate,
    UserResponse,
    UserRoleUpdate,
)

router = APIRouter(
    prefix="/users",
    tags=["Users"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)


@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
)
async def get_me(
    user: CurrentUser,
) -> UserResponse:

    return UserResponse.model_validate(user)


@router.get(
    "",
    response_model=list[UserResponse],
)
async def list_users(
    administrator: AdministratorUser,
    service: UserAdminServiceDependency,
    role: UserRole | None = None,
    is_active: bool | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[UserResponse]:

    return await service.list_users(
        administrator.id,
        role=role,
        is_active=is_active,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{user_id}",
    response_model=UserResponse,
)
async def get_user(
    user_id: UUID,
    administrator: AdministratorUser,
    service: UserAdminServiceDependency,
) -> UserResponse:

    return await service.get_user(
        administrator.id,
        user_id,
    )


@router.patch(
    "/{user_id}/role",
    response_model=UserResponse,
)
async def change_user_role(
    user_id: UUID,
    payload: UserRoleUpdate,
    administrator: AdministratorUser,
    service: UserAdminServiceDependency,
) -> UserResponse:

    return await service.change_role(
        administrator.id,
        user_id,
        payload.role,
    )


@router.patch(
    "/{user_id}/active",
    response_model=UserResponse,
)
async def change_user_active_status(
    user_id: UUID,
    payload: UserActiveUpdate,
    administrator: AdministratorUser,
    service: UserAdminServiceDependency,
) -> UserResponse:

    return await service.change_active_status(
        administrator.id,
        user_id,
        payload.is_active,
    )
