"""Sign-in: password hashing (stdlib PBKDF2) and JWT session tokens."""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt

from . import config

_ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    """PBKDF2-HMAC-SHA256 with a per-user random salt.
    Stored as: pbkdf2_sha256$iterations$salt_hex$hash_hex"""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)
    return f"pbkdf2_sha256$200000${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _name, iterations, salt_hex, hash_hex = stored.split("$")
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), bytes.fromhex(salt_hex), int(iterations)
        )
        return hmac.compare_digest(digest.hex(), hash_hex)
    except (ValueError, AttributeError):
        return False


def create_access_token(analyst_id: int, username: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(analyst_id),
        "username": username,
        "iat": now,
        "exp": now + timedelta(minutes=config.ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, config.SECRET_KEY, algorithm=_ALGORITHM)


def decode_access_token(token: str):
    """Returns the payload dict, or None when the token is invalid/expired."""
    try:
        return jwt.decode(token, config.SECRET_KEY, algorithms=[_ALGORITHM])
    except jwt.PyJWTError:
        return None
