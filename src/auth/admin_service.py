"""
Admin authentication service with hashed changeable alphanumeric PIN and brute-force protection.
"""
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import jwt
from pymongo.errors import PyMongoError

from src.auth.mongo_store import MongoTenantStore, get_mongo_store
from src.auth.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    validate_admin_pin,
    verify_password,
)
from src.auth.service import AuthError, DatabaseUnavailableError, InvalidCredentialsError
from src.config.settings import Settings, get_settings

logger = logging.getLogger(__name__)

DEFAULT_ADMIN_PIN = "2005"
ADMIN_TOKEN_EXPIRE_MINUTES = 240  # 4 hours
MAX_IP_ATTEMPTS = 5
MAX_GLOBAL_ATTEMPTS = 15
LOCKOUT_WINDOW_SECONDS = 900  # 15 minutes
LOCKOUT_DURATION_SECONDS = 900  # 15 minutes


class AdminLockedOutError(AuthError):
    """Raised when too many invalid admin PIN attempts trigger a temporary lockout."""

    def __init__(self, message: str, retry_after: int) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class AdminSessionError(AuthError):
    """Raised when an admin JWT is missing, invalid, or expired."""


class AdminAuthService:
    """Manages admin PIN seeding, verification, brute-force lockouts, and PIN rotation."""

    def __init__(
        self,
        store: Optional[MongoTenantStore] = None,
        settings: Optional[Settings] = None,
    ) -> None:
        self.store = store
        self.settings = settings or get_settings()

    def _get_store(self) -> MongoTenantStore:
        if self.store is not None:
            return self.store
        try:
            self.store = get_mongo_store()
            return self.store
        except Exception as exc:
            raise DatabaseUnavailableError(f"MongoDB configuration error: {exc}") from exc

    def _ensure_admin_pin_record(self, store: MongoTenantStore) -> Dict[str, Any]:
        """Return existing admin PIN record or seed the initial hashed default PIN ('2005')."""
        rec = store.get_admin_pin_record()
        if rec and rec.get("pin_hash"):
            return rec

        default_hash = hash_password(DEFAULT_ADMIN_PIN)
        now = datetime.now(timezone.utc)
        store.admin_settings.update_one(
            {"_id": "admin_pin"},
            {
                "$setOnInsert": {
                    "pin_hash": default_hash,
                    "pin_version": 1,
                    "created_at": now,
                    "updated_at": now,
                }
            },
            upsert=True,
        )
        return store.get_admin_pin_record() or {"pin_hash": default_hash, "pin_version": 1}

    def _mint_admin_token(self, pin_version: int) -> str:
        claims = {
            "sub": "admin",
            "role": "admin",
            "jti": f"adm_{uuid.uuid4().hex[:16]}",
            "pin_version": pin_version,
        }
        return create_access_token(
            claims=claims,
            secret_key=self.settings.jwt_secret_key,
            algorithm=self.settings.jwt_algorithm,
            expire_minutes=ADMIN_TOKEN_EXPIRE_MINUTES,
        )

    def login_with_pin(self, pin: str, client_ip: str = "unknown") -> Dict[str, Any]:
        """Verify the admin PIN with per-IP and global brute-force lockouts."""
        cleaned_pin = (pin or "").strip()
        if not cleaned_pin:
            raise InvalidCredentialsError("Admin PIN is required.")

        ip_key = f"ip:{(client_ip or 'unknown').strip()[:64]}"
        global_key = "global:admin_gate"

        try:
            store = self._get_store()

            # Check lockouts before verifying
            ip_lock = store.get_admin_lockout_seconds(ip_key)
            global_lock = store.get_admin_lockout_seconds(global_key)
            max_lock = max(ip_lock, global_lock)
            if max_lock > 0:
                mins = max(1, (max_lock + 59) // 60)
                raise AdminLockedOutError(
                    f"Too many failed PIN attempts. Try again in {mins} minute(s).",
                    retry_after=max_lock,
                )

            rec = self._ensure_admin_pin_record(store)
            pin_hash = rec.get("pin_hash", "")
            pin_version = int(rec.get("pin_version", 1))

            if not verify_password(cleaned_pin, pin_hash):
                ip_stat = store.record_admin_failure(
                    ip_key,
                    max_attempts=MAX_IP_ATTEMPTS,
                    window_seconds=LOCKOUT_WINDOW_SECONDS,
                    lockout_seconds=LOCKOUT_DURATION_SECONDS,
                )
                global_stat = store.record_admin_failure(
                    global_key,
                    max_attempts=MAX_GLOBAL_ATTEMPTS,
                    window_seconds=LOCKOUT_WINDOW_SECONDS,
                    lockout_seconds=LOCKOUT_DURATION_SECONDS,
                )
                locked_secs = max(ip_stat["locked_seconds"], global_stat["locked_seconds"])
                if locked_secs > 0:
                    mins = max(1, (locked_secs + 59) // 60)
                    raise AdminLockedOutError(
                        f"Too many failed PIN attempts. Locked for {mins} minute(s).",
                        retry_after=locked_secs,
                    )
                remaining = ip_stat["remaining_attempts"]
                raise InvalidCredentialsError(
                    f"Invalid admin PIN. {remaining} attempt(s) remaining before lockout."
                )

            store.clear_admin_failures(ip_key)
            store.clear_admin_failures(global_key)
            token = self._mint_admin_token(pin_version=pin_version)
            logger.info("Admin console unlocked from IP '%s'", client_ip)
            return {
                "access_token": token,
                "token_type": "bearer",
                "expires_in_minutes": ADMIN_TOKEN_EXPIRE_MINUTES,
            }
        except (AdminLockedOutError, InvalidCredentialsError):
            raise
        except PyMongoError as exc:
            logger.error("MongoDB error during admin login: %s", exc)
            raise DatabaseUnavailableError("Unable to reach authentication database.") from exc

    def verify_admin_token(self, token: str) -> Dict[str, Any]:
        """Validate admin JWT signature, expiry, role, and PIN version."""
        if not token or not token.strip():
            raise AdminSessionError("Missing admin token.")

        try:
            payload = decode_access_token(
                token.strip(),
                secret_key=self.settings.jwt_secret_key,
                algorithm=self.settings.jwt_algorithm,
            )
        except jwt.ExpiredSignatureError as exc:
            raise AdminSessionError("Admin session expired. Re-enter PIN.") from exc
        except jwt.InvalidTokenError as exc:
            raise AdminSessionError("Invalid admin token.") from exc

        if payload.get("role") != "admin" or payload.get("sub") != "admin":
            raise AdminSessionError("Insufficient permissions.")

        try:
            store = self._get_store()
            rec = self._ensure_admin_pin_record(store)
            current_version = int(rec.get("pin_version", 1))
            if int(payload.get("pin_version", 0)) != current_version:
                raise AdminSessionError("Admin PIN was rotated. Please re-authenticate.")
        except AdminSessionError:
            raise
        except PyMongoError as exc:
            logger.error("MongoDB error verifying admin token: %s", exc)
            raise DatabaseUnavailableError("Unable to verify admin session.") from exc

        return payload

    def change_pin(self, current_pin: str, new_pin: str) -> Dict[str, Any]:
        """Rotate the admin PIN (exactly 4 alphanumeric chars) and return a fresh admin JWT."""
        try:
            validated_new_pin = validate_admin_pin(new_pin)
        except ValueError as exc:
            raise AuthError(str(exc)) from exc

        try:
            store = self._get_store()
            rec = self._ensure_admin_pin_record(store)
            if not verify_password((current_pin or "").strip(), rec.get("pin_hash", "")):
                raise InvalidCredentialsError("Current admin PIN is incorrect.")

            new_hash = hash_password(validated_new_pin)
            next_version = int(rec.get("pin_version", 1)) + 1
            now = datetime.now(timezone.utc)
            store.admin_settings.update_one(
                {"_id": "admin_pin"},
                {
                    "$set": {
                        "pin_hash": new_hash,
                        "pin_version": next_version,
                        "updated_at": now,
                    }
                },
                upsert=True,
            )
            token = self._mint_admin_token(pin_version=next_version)
            logger.info("Admin PIN rotated (version=%d)", next_version)
            return {
                "access_token": token,
                "token_type": "bearer",
                "expires_in_minutes": ADMIN_TOKEN_EXPIRE_MINUTES,
            }
        except (InvalidCredentialsError, AuthError):
            raise
        except PyMongoError as exc:
            logger.error("MongoDB error rotating admin PIN: %s", exc)
            raise DatabaseUnavailableError("Unable to update admin PIN.") from exc


def get_admin_auth_service() -> AdminAuthService:
    """Return a configured AdminAuthService instance."""
    return AdminAuthService()
