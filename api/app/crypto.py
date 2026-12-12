"""Encryption for third-party tokens at rest, and hashing for staff access keys."""
import hashlib
import secrets

from cryptography.fernet import Fernet, InvalidToken

from .config import get_settings


class NotConfigured(RuntimeError):
    pass


def _fernet() -> Fernet:
    key = get_settings().token_encryption_key
    if not key:
        raise NotConfigured("TOKEN_ENCRYPTION_KEY is not set")
    return Fernet(key.encode())


def encrypt(value: str | None) -> str | None:
    return None if value is None else _fernet().encrypt(value.encode()).decode()


def decrypt(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken:
        raise NotConfigured("stored token cannot be decrypted (was TOKEN_ENCRYPTION_KEY changed?)")


def hash_token(token: str) -> str:
    # Access keys are long random strings, so a fast hash is enough; nothing to brute-force.
    return hashlib.sha256(token.encode()).hexdigest()


def new_staff_token() -> str:
    return "hg_" + secrets.token_urlsafe(32)


def new_widget_key() -> str:
    return "pk_" + secrets.token_urlsafe(18)
