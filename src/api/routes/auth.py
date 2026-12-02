"""
Authentication routes for user registration, login, session verification, and logout.
"""
from typing import Any, Dict, List
from fastapi import APIRouter, Depends, HTTPException, Request, status

from src.api.dependencies import get_auth_service_dep, get_current_user
from src.api.schemas import AuthResponse, LoginRequest, RegisterRequest, UserProfile
from src.auth.service import (
    AccountSuspendedError,
    AuthError,
    AuthService,
    AuthenticatedUser,
    DatabaseUnavailableError,
    DuplicateUserError,
    InvalidCredentialsError,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _extract_client_ip(http_request: Request) -> str:
    forwarded = http_request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return http_request.client.host if http_request.client else "unknown"


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new tenant user",
)
async def register(
    request: RegisterRequest,
    http_request: Request,
    auth_service: AuthService = Depends(get_auth_service_dep),
) -> AuthResponse:
    """Create a new user account with an isolated tenant_id and active session."""
    try:
        result = auth_service.register(
            username=request.username,
            email=request.email,
            password=request.password,
            workspace_name=request.workspace_name,
            ip_address=_extract_client_ip(http_request),
            user_agent=http_request.headers.get("user-agent", ""),
        )
        return AuthResponse(**result)
    except DuplicateUserError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except DatabaseUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except AuthError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post(
    "/login",
    response_model=AuthResponse,
    summary="Login and start a tenant-isolated session",
)
async def login(
    request: LoginRequest,
    http_request: Request,
    auth_service: AuthService = Depends(get_auth_service_dep),
) -> AuthResponse:
    """Authenticate an existing user and issue a JWT bound to their tenant and new session."""
    try:
        result = auth_service.login(
            email=request.email,
            password=request.password,
            ip_address=_extract_client_ip(http_request),
            user_agent=http_request.headers.get("user-agent", ""),
        )
        return AuthResponse(**result)
    except AccountSuspendedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except InvalidCredentialsError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except DatabaseUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except AuthError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get(
    "/me",
    response_model=UserProfile,
    summary="Get current authenticated user and tenant session",
)
async def me(current_user: AuthenticatedUser = Depends(get_current_user)) -> UserProfile:
    """Return the authenticated caller's user, tenant, and session metadata."""
    return UserProfile(**current_user.model_dump())


@router.post(
    "/logout",
    summary="Logout and revoke current session",
)
async def logout(
    current_user: AuthenticatedUser = Depends(get_current_user),
    auth_service: AuthService = Depends(get_auth_service_dep),
) -> Dict[str, Any]:
    """Deactivate the caller's session in MongoDB."""
    try:
        revoked = auth_service.logout(current_user.session_id)
        return {"status": "success", "revoked": revoked, "session_id": current_user.session_id}
    except DatabaseUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.get(
    "/sessions",
    summary="List recent sessions for current user",
)
async def list_sessions(
    current_user: AuthenticatedUser = Depends(get_current_user),
    auth_service: AuthService = Depends(get_auth_service_dep),
) -> Dict[str, Any]:
    """Return recent login sessions for the authenticated user within their tenant."""
    try:
        sessions: List[Dict[str, Any]] = auth_service.list_sessions(
            user_id=current_user.user_id,
            tenant_id=current_user.tenant_id,
        )
        for s in sessions:
            for dt_key in ("created_at", "expires_at", "logged_out_at"):
                if s.get(dt_key) is not None and hasattr(s[dt_key], "isoformat"):
                    s[dt_key] = s[dt_key].isoformat()
        return {"tenant_id": current_user.tenant_id, "sessions": sessions}
    except DatabaseUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
