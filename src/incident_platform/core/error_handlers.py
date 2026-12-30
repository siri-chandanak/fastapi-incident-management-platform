import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from incident_platform.core.exceptions import AppError
from incident_platform.schemas.error import (
    ErrorDetail,
    ErrorResponse,
    ValidationIssue,
)

logger = logging.getLogger(__name__)


async def application_error_handler(
    request: Request,
    exc: AppError,
) -> JSONResponse:

    response = ErrorResponse(
        error=ErrorDetail(
            code=exc.code,
            message=exc.message,
        )
    )

    return JSONResponse(
        status_code=exc.status_code,
        content=response.model_dump(mode="json"),
        headers=exc.headers,
    )


async def validation_error_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:

    details = [
        ValidationIssue(
            location=list(error["loc"]),
            message=error["msg"],
            type=error["type"],
        )
        for error in exc.errors()
    ]

    response = ErrorResponse(
        error=ErrorDetail(
            code="VALIDATION_ERROR",
            message="Request validation failed",
            details=details,
        )
    )

    return JSONResponse(
        status_code=422,
        content=response.model_dump(mode="json"),
    )


async def http_error_handler(
    request: Request,
    exc: HTTPException,
) -> JSONResponse:

    response = ErrorResponse(
        error=ErrorDetail(
            code=f"HTTP_{exc.status_code}",
            message=(exc.detail if isinstance(exc.detail, str) else "HTTP request failed"),
        )
    )

    return JSONResponse(
        status_code=exc.status_code,
        content=response.model_dump(mode="json"),
        headers=exc.headers,
    )


async def unexpected_error_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:

    logger.exception(
        "Unexpected error processing %s %s",
        request.method,
        request.url.path,
        exc_info=exc,
    )

    response = ErrorResponse(
        error=ErrorDetail(
            code="INTERNAL_SERVER_ERROR",
            message="An unexpected server error occurred",
        )
    )

    return JSONResponse(
        status_code=500,
        content=response.model_dump(mode="json"),
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(
        AppError,
        application_error_handler,
    )

    app.add_exception_handler(
        RequestValidationError,
        validation_error_handler,
    )

    app.add_exception_handler(
        HTTPException,
        http_error_handler,
    )

    app.add_exception_handler(
        Exception,
        unexpected_error_handler,
    )
