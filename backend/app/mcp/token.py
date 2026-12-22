from collections.abc import Mapping

from app.core.errors import NotAuthenticatedError


def find_token(headers: Mapping[str, str]) -> str:
    """Read the token from an "Authorization: Bearer <token>" header."""
    scheme, _, token = headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise NotAuthenticatedError('Send your token as "Authorization: Bearer <token>"')
    return token.strip()
