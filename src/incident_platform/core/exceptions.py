class AppError(Exception):
    def __init__(
        self,
        message: str,
        code: str = "APPLICATION_ERROR",
        status_code: int = 400,
    ):
        super().__init__(message)

        self.message = message
        self.code = code
        self.status_code = status_code


class ResourceNotFoundError(AppError):
    def __init__(self, message: str):
        super().__init__(
            message=message,
            code="RESOURCE_NOT_FOUND",
            status_code=404,
        )


class ConflictError(AppError):
    def __init__(self, message: str):
        super().__init__(
            message=message,
            code="RESOURCE_CONFLICT",
            status_code=409,
        )


class ForbiddenError(AppError):
    def __init__(self, message: str):
        super().__init__(
            message=message,
            code="FORBIDDEN",
            status_code=403,
        )
