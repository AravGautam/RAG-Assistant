"""
Authentication and multi-tenant isolation package backed by MongoDB Atlas and JWT.
"""
from src.auth.service import (
    AuthService,
    AuthenticatedUser,
    AuthError,
    DuplicateUserError,
    InvalidCredentialsError,
    SessionExpiredError,
    DatabaseUnavailableError,
    get_auth_service,
)
from src.auth.mongo_store import MongoTenantStore, get_mongo_store
from src.auth.security import sanitize_filename

__all__ = [
    "AuthService",
    "AuthenticatedUser",
    "AuthError",
    "DuplicateUserError",
    "InvalidCredentialsError",
    "SessionExpiredError",
    "DatabaseUnavailableError",
    "MongoTenantStore",
    "get_auth_service",
    "get_mongo_store",
    "sanitize_filename",
]
