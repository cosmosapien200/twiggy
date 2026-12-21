"""Errors that services raise. main.py turns them into HTTP responses."""


class AppError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class InvalidInputError(AppError):
    pass


class NotAuthenticatedError(AppError):
    pass


class ConflictError(AppError):
    pass
