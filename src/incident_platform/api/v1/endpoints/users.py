from fastapi import APIRouter, status

from incident_platform.api.dependencies import CurrentUser
from incident_platform.schemas.error import ErrorResponse
from incident_platform.schemas.user import UserResponse

router = APIRouter(
    prefix="/users",
    tags=["Users"],
)


@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    responses={
        401: {"model": ErrorResponse},
    },
)
async def get_me(
    user: CurrentUser,
) -> UserResponse:

    return UserResponse.model_validate(user)
