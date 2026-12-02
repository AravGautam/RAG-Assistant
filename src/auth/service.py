"""
Authentication & tenant session service backed by MongoDB Atlas and signed JWT tokens.
"""
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import jwt
from pydantic import BaseModel
from pymongo.errors import DuplicateKeyError, PyMongoError

from src.auth.mongo_store import MongoTenantStore, get_mongo_store
from src.auth.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    normalize_email,
    validate_email,
    verify_password,
)
from src.config.settings import Settings, get_settings

logger = logging.getLogger(__name__)


class AuthError(Exception):
    """Base authentication error."""


class DuplicateUserError(AuthError):
    """Raised when registering an email that already exists."""


class InvalidCredentialsError(AuthError):
    """Raised when login credentials are invalid."""


class AccountSuspendedError(AuthError):
    """Raised when an account has been suspended by an administrator."""


class SessionExpiredError(AuthError):
    """Raised when a JWT or MongoDB session is invalid, expired, or logged out."""


class DatabaseUnavailableError(AuthError):
    """Raised when MongoDB cannot be reached or is misconfigured."""


class AuthenticatedUser(BaseModel):
    """Represents the authenticated caller and their isolated tenant/session context."""

    user_id: str
    tenant_id: str
    session_id: str
    username: str
    email: str
    workspace_name: str


class AuthService:
    """Handles user registration, login, JWT verification, and tenant session lifecycle."""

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

    def _issue_session_and_token(
        self,
        user: Dict[str, Any],
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Create a MongoDB session document and return token + user payload."""
        store = self._get_store()
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(minutes=self.settings.jwt_expire_minutes)
        session_id = f"sess_{uuid.uuid4().hex[:16]}"

        session_doc = {
            "session_id": session_id,
            "user_id": user["user_id"],
            "tenant_id": user["tenant_id"],
            "email": user["email"],
            "username": user.get("username", ""),
            "ip_address": (ip_address or "")[:64],
            "user_agent": (user_agent or "")[:240],
            "active": True,
            "created_at": now,
            "expires_at": expires_at,
        }
        store.create_session(session_doc)
        store.update_last_login(user["user_id"], now)

        claims = {
            "sub": user["user_id"],
            "tenant_id": user["tenant_id"],
            "session_id": session_id,
            "username": user["username"],
            "email": user["email"],
            "workspace_name": user.get("workspace_name") or f"{user['username']}'s Workspace",
        }
        token = create_access_token(
            claims=claims,
            secret_key=self.settings.jwt_secret_key,
            algorithm=self.settings.jwt_algorithm,
            expire_minutes=self.settings.jwt_expire_minutes,
        )

        return {
            "access_token": token,
            "token_type": "bearer",
            "user": AuthenticatedUser(
                user_id=user["user_id"],
                tenant_id=user["tenant_id"],
                session_id=session_id,
                username=user["username"],
                email=user["email"],
                workspace_name=claims["workspace_name"],
            ).model_dump(),
        }

    def register(
        self,
        username: str,
        email: str,
        password: str,
        workspace_name: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Register a new user with an isolated tenant_id and initial active session."""
        clean_username = (username or "").strip()
        clean_email = normalize_email(email)
        clean_workspace = (workspace_name or "").strip()

        if len(clean_username) < 2:
            raise AuthError("Username must be at least 2 characters long.")
        if not validate_email(clean_email):
            raise AuthError("Please enter a valid email address.")
        if not password or len(password) < 6:
            raise AuthError("Password must be at least 6 characters long.")

        try:
            password_hash = hash_password(password)
        except ValueError as exc:
            raise AuthError(str(exc)) from exc

        user_id = f"usr_{uuid.uuid4().hex[:12]}"
        tenant_id = f"tnt_{uuid.uuid4().hex[:12]}"
        ws_name = clean_workspace or f"{clean_username}'s Workspace"

        user_doc = {
            "user_id": user_id,
            "tenant_id": tenant_id,
            "username": clean_username,
            "email": clean_email,
            "workspace_name": ws_name,
            "password_hash": password_hash,
            "is_active": True,
            "created_at": datetime.now(timezone.utc),
        }

        try:
            store = self._get_store()
            store.create_user(user_doc)
            logger.info("Registered user '%s' under isolated tenant '%s'", clean_email, tenant_id)
            return self._issue_session_and_token(
                user_doc, ip_address=ip_address, user_agent=user_agent
            )
        except DuplicateKeyError as exc:
            raise DuplicateUserError("An account with this email already exists.") from exc
        except PyMongoError as exc:
            logger.error("MongoDB error during registration: %s", exc)
            raise DatabaseUnavailableError("Unable to reach authentication database.") from exc

    def login(
        self,
        email: str,
        password: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Authenticate an existing user and open a new tenant-scoped session."""
        clean_email = normalize_email(email)
        if not clean_email or not password:
            raise InvalidCredentialsError("Email and password are required.")

        try:
            store = self._get_store()
            user = store.get_user_by_email(clean_email)
        except PyMongoError as exc:
            logger.error("MongoDB error during login: %s", exc)
            raise DatabaseUnavailableError("Unable to reach authentication database.") from exc

        if not user:
            raise InvalidCredentialsError("Invalid email or password.")

        if not verify_password(password, user.get("password_hash", "")):
            raise InvalidCredentialsError("Invalid email or password.")

        if not user.get("is_active", True):
            raise AccountSuspendedError("Your account has been suspended by an administrator.")

        try:
            result = self._issue_session_and_token(
                user, ip_address=ip_address, user_agent=user_agent
            )
            logger.info("User '%s' logged in (tenant='%s')", clean_email, user["tenant_id"])
            return result
        except PyMongoError as exc:
            logger.error("MongoDB error creating session: %s", exc)
            raise DatabaseUnavailableError("Unable to create user session.") from exc

    def verify_token(self, token: str) -> AuthenticatedUser:
        """Validate JWT signature, expiry, and active MongoDB session."""
        if not token or not token.strip():
            raise SessionExpiredError("Missing authentication token.")

        try:
            payload = decode_access_token(
                token.strip(),
                secret_key=self.settings.jwt_secret_key,
                algorithm=self.settings.jwt_algorithm,
            )
        except jwt.ExpiredSignatureError as exc:
            raise SessionExpiredError("Session token has expired. Please sign in again.") from exc
        except jwt.InvalidTokenError as exc:
            raise SessionExpiredError("Invalid authentication token.") from exc

        session_id = payload.get("session_id")
        user_id = payload.get("sub")
        tenant_id = payload.get("tenant_id")
        if not session_id or not user_id or not tenant_id:
            raise SessionExpiredError("Malformed session token.")

        try:
            store = self._get_store()
            session = store.get_active_session(session_id)
            user = store.get_user_by_id(user_id) if session else None
        except PyMongoError as exc:
            logger.error("MongoDB error verifying session: %s", exc)
            raise DatabaseUnavailableError("Unable to verify session.") from exc

        if not session or session.get("user_id") != user_id or session.get("tenant_id") != tenant_id:
            raise SessionExpiredError("Session is no longer active. Please sign in again.")

        if not user or not user.get("is_active", True):
            raise AccountSuspendedError("Your account has been suspended or removed.")

        return AuthenticatedUser(
            user_id=user_id,
            tenant_id=tenant_id,
            session_id=session_id,
            username=payload.get("username", ""),
            email=payload.get("email", ""),
            workspace_name=payload.get("workspace_name", "Workspace"),
        )

    def logout(self, session_id: str) -> bool:
        """Invalidate an active session in MongoDB."""
        try:
            store = self._get_store()
            return store.deactivate_session(session_id)
        except PyMongoError as exc:
            logger.error("MongoDB error during logout: %s", exc)
            raise DatabaseUnavailableError("Unable to reach authentication database.") from exc

    def list_sessions(self, user_id: str, tenant_id: str) -> List[Dict[str, Any]]:
        """List recent sessions for the authenticated user."""
        try:
            store = self._get_store()
            return store.list_user_sessions(user_id=user_id, tenant_id=tenant_id)
        except PyMongoError as exc:
            logger.error("MongoDB error listing sessions: %s", exc)
            raise DatabaseUnavailableError("Unable to fetch sessions.") from exc


def get_auth_service() -> AuthService:
    """Return a configured AuthService instance."""
    return AuthService()
