from __future__ import annotations

from typing import Any


class AppError(Exception):
    def __init__(
        self,
        message: str,
        status_code: int = 400,
        code: str = "bad_request",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details or {}


class AuthenticationError(AppError):
    def __init__(self, message: str = "Authentication required", code: str = "unauthorized") -> None:
        super().__init__(message=message, status_code=401, code=code)


class AuthorizationError(AppError):
    def __init__(self, message: str = "Insufficient permissions", code: str = "forbidden") -> None:
        super().__init__(message=message, status_code=403, code=code)


class NotFoundError(AppError):
    def __init__(self, message: str = "Resource not found", code: str = "not_found") -> None:
        super().__init__(message=message, status_code=404, code=code)


class ConflictError(AppError):
    def __init__(
        self,
        message: str = "Resource conflict",
        code: str = "conflict",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message=message, status_code=409, code=code, details=details)


class RateLimitError(AppError):
    def __init__(self, message: str = "Rate limit exceeded", retry_after: int = 60) -> None:
        super().__init__(
            message=message,
            status_code=429,
            code="rate_limit_exceeded",
            details={"retry_after_seconds": retry_after},
        )


class ValidationAppError(AppError):
    def __init__(
        self,
        message: str,
        code: str = "validation_error",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message=message, status_code=422, code=code, details=details)


class EmbeddingMismatchError(AppError):
    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message=message,
            status_code=409,
            code="embedding_model_mismatch",
            details=details,
        )
