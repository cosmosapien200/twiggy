import hashlib
import secrets

from pwdlib import PasswordHash

_passwords = PasswordHash.recommended()  # Argon2

# Checked when an email doesn't exist, so a login takes equally long either way.
DUMMY_PASSWORD_HASH = _passwords.hash(secrets.token_urlsafe())


def hash_password(password: str) -> str:
    return _passwords.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return _passwords.verify(password, password_hash)


def new_token() -> str:
    return f"twg_{secrets.token_urlsafe(32)}"


def hash_token(token: str) -> str:
    """A fast hash is enough: tokens are long and random, so they can't be guessed."""
    return hashlib.sha256(token.encode()).hexdigest()
