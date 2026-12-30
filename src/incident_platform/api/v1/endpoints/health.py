from fastapi import APIRouter, status

router = APIRouter(
    prefix="/health",
    tags=["Health"],
)


@router.get(
    "/live",
    status_code=status.HTTP_200_OK,
)
async def liveness() -> dict[str, str]:
    return {"status": "alive"}
