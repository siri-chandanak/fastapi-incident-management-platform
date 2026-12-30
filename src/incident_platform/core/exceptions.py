class AppError(Exception):
    def __init__(
        self,
        message: str,
        code: str = "APPLICATION_ERROR",
        status_code: int = 400,
        headers: dict[str, str] | None = None,
    ) -> None:

        super().__init__(message)

        self.message = message
        self.code = code
        self.status_code = status_code
        self.headers = headers


class ResourceNotFoundError(AppError):
    def __init__(self, message: str) -> None:

        super().__init__(
            message=message,
            code="RESOURCE_NOT_FOUND",
            status_code=404,
        )


class ConflictError(AppError):
    def __init__(self, message: str) -> None:

        super().__init__(
            message=message,
            code="RESOURCE_CONFLICT",
            status_code=409,
        )


class ForbiddenError(AppError):
    def __init__(self, message: str) -> None:

        super().__init__(
            message=message,
            code="FORBIDDEN",
            status_code=403,
        )


class UnauthorizedError(AppError):
    def __init__(
        self,
        message: str = "Authentication required",
    ) -> None:

        super().__init__(
            message=message,
            code="UNAUTHORIZED",
            status_code=401,
            headers={
                "WWW-Authenticate": "Bearer",
            },
        )
