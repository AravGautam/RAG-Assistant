"""
Cryptographic helpers for password hashing (bcrypt), JWT tokens, and input sanitization.
"""
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict

import bcrypt
import jwt

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
ADMIN_PIN_REGEX = re.compile(r"^[A-Za-z0-9]{4}$")


def normalize_email(email: str) -> str:
    """Normalize an email address for case-insensitive lookup."""
    return (email or "").strip().lower()


def validate_email(email: str) -> bool:
    """Return True if the string looks like a valid email address."""
    return bool(EMAIL_REGEX.match(normalize_email(email)))


def hash_password(password: str) -> str:
    """Hash a plaintext password with bcrypt."""
    raw = password.encode("utf-8")
    if len(raw) > 72:
        raise ValueError("Password must be at most 72 bytes.")
    return bcrypt.hashpw(raw, bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    if not password or not password_hash:
        return False
    raw = password.encode("utf-8")
    if len(raw) > 72:
        return False
    try:
        return bcrypt.checkpw(raw, password_hash.encode("utf-8"))
    except Exception:
        return False


def create_access_token(
    claims: Dict[str, Any],
    secret_key: str,
    algorithm: str = "HS256",
    expire_minutes: int = 1440,
) -> str:
    """Mint a signed JWT access token with issued-at and expiration timestamps."""
    now = datetime.now(timezone.utc)
    payload = {
        **claims,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, secret_key, algorithm=algorithm)


def decode_access_token(
    token: str,
    secret_key: str,
    algorithm: str = "HS256",
) -> Dict[str, Any]:
    """Decode and verify a signed JWT access token."""
    return jwt.decode(token, secret_key, algorithms=[algorithm])


def sanitize_filename(filename: str) -> str:
    """Strip directory components and reject unsafe filenames."""
    base = Path((filename or "").replace("\\", "/")).name.strip()
    if not base or base in {".", ".."}:
        raise ValueError("Invalid filename.")
    return base


def validate_admin_pin(pin: str) -> str:
    """Validate that an admin PIN is exactly 4 alphanumeric characters."""
    cleaned = (pin or "").strip()
    if not ADMIN_PIN_REGEX.match(cleaned):
        raise ValueError(
            "Admin PIN must be exactly 4 alphanumeric characters (letters A-Z, a-z, and digits 0-9)."
        )
    return cleaned
