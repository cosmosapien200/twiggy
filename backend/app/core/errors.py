"""Errors that services raise. main.py turns them into HTTP responses."""


class AppError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class InvalidInputError(AppError):
    pass


class NotAuthenticatedError(AppError):
    pass


class NotFoundError(AppError):
    pass


class ConflictError(AppError):
    """The request is valid, but not right now: a closed restaurant or a used confirmation id."""


class NotAgreedError(AppError):
    """An agent must ask the user first: the order is over their budget, or large."""


class UnavailableError(AppError):
    """Something this needs isn't set up or isn't answering."""


class TooManyRequestsError(AppError):
    """One user is asking for too much at once."""


class UnsafeDishError(AppError):
    """The dish breaks the user's diet or may contain one of their allergens.

    The web app shows the warning, and sends it back if the user accepts it.
    """

    def __init__(self, message: str, *, dish_id: str, warning: str) -> None:
        super().__init__(message)
        self.dish_id = dish_id
        self.warning = warning
