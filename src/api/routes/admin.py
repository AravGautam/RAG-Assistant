"""
Protected hidden Admin API routes (excluded from OpenAPI schema).
Supports PIN login with brute-force lockout, PIN rotation, login/session inspection,
user suspension/deletion, and per-tenant embedding cleanup.
"""
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from src.api.dependencies import (
    get_admin_auth_service_dep,
    get_current_admin,
    get_mongo_store_dep,
    get_pipeline,
)
from src.api.routes.documents import _cleanup_tenant_files
from src.api.schemas import (
    AdminCleanEmbeddingsResponse,
    AdminDeleteUserResponse,
    AdminLoginRequest,
    AdminLoginResponse,
    AdminOverviewResponse,
    AdminPinChangeRequest,
    AdminSessionItem,
    AdminSuspendRequest,
    AdminSuspendResponse,
    AdminUserItem,
    TeamDeveloperItem,
    TeamDeveloperUpsertRequest,
)
from src.auth.admin_service import AdminAuthService, AdminLockedOutError
from src.auth.mongo_store import MongoTenantStore
from src.auth.service import AuthError, DatabaseUnavailableError, InvalidCredentialsError
from src.pipeline.rag_pipeline import RAGPipeline

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["Admin"], include_in_schema=False)


def _extract_client_ip(http_request: Request) -> str:
    forwarded = http_request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return http_request.client.host if http_request.client else "unknown"


def _iso(val: Any) -> Optional[str]:
    if isinstance(val, datetime):
        if val.tzinfo is None:
            val = val.replace(tzinfo=timezone.utc)
        return val.isoformat()
    if val is None:
        return None
    return str(val)


@router.post("/login", response_model=AdminLoginResponse)
async def admin_login(
    payload: AdminLoginRequest,
    http_request: Request,
    admin_service: AdminAuthService = Depends(get_admin_auth_service_dep),
) -> AdminLoginResponse:
    """Authenticate to the hidden admin console using the alphanumeric PIN."""
    try:
        res = admin_service.login_with_pin(
            pin=payload.pin,
            client_ip=_extract_client_ip(http_request),
        )
        return AdminLoginResponse(**res)
    except AdminLockedOutError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc
    except InvalidCredentialsError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except DatabaseUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.post("/change-pin", response_model=AdminLoginResponse)
async def admin_change_pin(
    payload: AdminPinChangeRequest,
    _admin: Dict[str, Any] = Depends(get_current_admin),
    admin_service: AdminAuthService = Depends(get_admin_auth_service_dep),
) -> AdminLoginResponse:
    """Rotate the admin alphanumeric PIN and issue a fresh admin token."""
    try:
        res = admin_service.change_pin(
            current_pin=payload.current_pin,
            new_pin=payload.new_pin,
        )
        return AdminLoginResponse(**res)
    except InvalidCredentialsError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except DatabaseUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except AuthError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/overview", response_model=AdminOverviewResponse)
async def admin_overview(
    _admin: Dict[str, Any] = Depends(get_current_admin),
    store: MongoTenantStore = Depends(get_mongo_store_dep),
    pipeline: RAGPipeline = Depends(get_pipeline),
) -> AdminOverviewResponse:
    """Return all registered users, per-tenant vector counts, and recent login sessions (capped at 50 / 5 pages)."""
    store.prune_excess_sessions(max_records=50)
    users_raw = store.list_all_users()
    sessions_raw = store.list_all_sessions(limit=50)
    doc_counts = store.list_document_counts_by_tenant()

    now = datetime.now(timezone.utc)
    active_sessions_by_user: Dict[str, int] = {}
    usernames_by_id: Dict[str, str] = {u["user_id"]: u.get("username", "") for u in users_raw if u.get("user_id")}

    session_items: List[AdminSessionItem] = []
    total_active_sessions = 0
    for s in sessions_raw:
        expires_at = s.get("expires_at")
        is_expired = False
        if isinstance(expires_at, datetime):
            exp_utc = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=timezone.utc)
            is_expired = exp_utc <= now
        is_active = bool(s.get("active", False)) and not is_expired
        if is_active:
            total_active_sessions += 1
            uid = s.get("user_id", "")
            active_sessions_by_user[uid] = active_sessions_by_user.get(uid, 0) + 1

        session_items.append(
            AdminSessionItem(
                session_id=s.get("session_id", ""),
                user_id=s.get("user_id", ""),
                tenant_id=s.get("tenant_id", ""),
                email=s.get("email", ""),
                username=s.get("username") or usernames_by_id.get(s.get("user_id", ""), ""),
                active=is_active,
                ip_address=s.get("ip_address", ""),
                user_agent=s.get("user_agent", ""),
                created_at=_iso(s.get("created_at")),
                expires_at=_iso(s.get("expires_at")),
                logged_out_at=_iso(s.get("logged_out_at")),
                revoked_by=s.get("revoked_by"),
            )
        )

    user_items: List[AdminUserItem] = []
    active_users = 0
    suspended_users = 0
    total_chunks = 0
    total_images = 0

    for u in users_raw:
        uid = u.get("user_id", "")
        tid = u.get("tenant_id", "")
        is_active = bool(u.get("is_active", True))
        if is_active:
            active_users += 1
        else:
            suspended_users += 1

        vec_docs = len(pipeline.list_documents(tenant_id=tid)) if tid else 0
        mongo_docs = doc_counts.get(tid, 0)
        chunk_cnt = pipeline.count(tenant_id=tid) if tid else 0
        img_cnt = pipeline.count_images(tenant_id=tid) if tid else 0

        total_chunks += chunk_cnt
        total_images += img_cnt

        user_items.append(
            AdminUserItem(
                user_id=uid,
                tenant_id=tid,
                username=u.get("username", ""),
                email=u.get("email", ""),
                workspace_name=u.get("workspace_name", ""),
                is_active=is_active,
                created_at=_iso(u.get("created_at")),
                last_login_at=_iso(u.get("last_login_at")),
                suspended_at=_iso(u.get("suspended_at")),
                document_count=max(vec_docs, mongo_docs),
                chunk_count=chunk_cnt,
                image_count=img_cnt,
                active_sessions=active_sessions_by_user.get(uid, 0),
            )
        )

    team_raw = store.list_team_developers()
    team_items = [TeamDeveloperItem(**d) for d in team_raw]

    return AdminOverviewResponse(
        total_users=len(user_items),
        active_users=active_users,
        suspended_users=suspended_users,
        active_sessions=total_active_sessions,
        total_chunks=total_chunks,
        total_images=total_images,
        users=user_items,
        sessions=session_items,
        team=team_items,
    )


@router.post("/users/{user_id}/suspend", response_model=AdminSuspendResponse)
async def admin_suspend_user(
    user_id: str,
    payload: AdminSuspendRequest,
    _admin: Dict[str, Any] = Depends(get_current_admin),
    store: MongoTenantStore = Depends(get_mongo_store_dep),
) -> AdminSuspendResponse:
    """Suspend or unsuspend a user. Suspending immediately revokes their active sessions."""
    updated = store.set_user_suspended(user_id=user_id, suspended=payload.suspended)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    revoked = int(updated.get("revoked_sessions", 0))
    state_label = "suspended" if payload.suspended else "reactivated"
    return AdminSuspendResponse(
        user_id=user_id,
        is_active=bool(updated.get("is_active", not payload.suspended)),
        revoked_sessions=revoked,
        message=f"User '{updated.get('email', user_id)}' has been {state_label}.",
    )


@router.delete("/users/{user_id}", response_model=AdminDeleteUserResponse)
async def admin_delete_user(
    user_id: str,
    _admin: Dict[str, Any] = Depends(get_current_admin),
    store: MongoTenantStore = Depends(get_mongo_store_dep),
    pipeline: RAGPipeline = Depends(get_pipeline),
) -> AdminDeleteUserResponse:
    """Permanently delete a user, their sessions, MongoDB docs, Chroma embeddings, and disk files."""
    deleted = store.delete_user_completely(user_id=user_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    tenant_id = deleted["tenant_id"]
    embed_stats = pipeline.clean_tenant_embeddings(tenant_id=tenant_id)
    _cleanup_tenant_files(tenant_id)

    return AdminDeleteUserResponse(
        user_id=user_id,
        tenant_id=tenant_id,
        sessions_deleted=deleted["sessions_deleted"],
        documents_deleted=deleted["documents_deleted"],
        text_chunks_deleted=embed_stats["text_chunks_deleted"],
        image_embeddings_deleted=embed_stats["image_embeddings_deleted"],
        message=f"User '{deleted['user'].get('email', user_id)}' and all tenant data permanently deleted.",
    )


@router.post("/tenants/{tenant_id}/clean-embeddings", response_model=AdminCleanEmbeddingsResponse)
async def admin_clean_tenant_embeddings(
    tenant_id: str,
    clear_files: bool = Query(
        True,
        description="Also remove raw uploaded files, extracted images, and MongoDB document records for this tenant.",
    ),
    _admin: Dict[str, Any] = Depends(get_current_admin),
    store: MongoTenantStore = Depends(get_mongo_store_dep),
    pipeline: RAGPipeline = Depends(get_pipeline),
) -> AdminCleanEmbeddingsResponse:
    """Purge all text & CLIP image embeddings and BM25 cache for a specific tenant."""
    embed_stats = pipeline.clean_tenant_embeddings(tenant_id=tenant_id)
    mongo_docs_deleted = 0
    if clear_files:
        _cleanup_tenant_files(tenant_id)
        mongo_docs_deleted = store.clear_tenant_documents(tenant_id=tenant_id)

    return AdminCleanEmbeddingsResponse(
        tenant_id=tenant_id,
        text_chunks_deleted=embed_stats["text_chunks_deleted"],
        image_embeddings_deleted=embed_stats["image_embeddings_deleted"],
        mongo_docs_deleted=mongo_docs_deleted,
        files_cleared=clear_files,
        message=(
            f"Cleaned {embed_stats['text_chunks_deleted']} text chunks and "
            f"{embed_stats['image_embeddings_deleted']} image embeddings for tenant '{tenant_id}'."
        ),
    )


@router.post("/sessions/clear-ended")
async def admin_clear_ended_sessions(
    _admin: Dict[str, Any] = Depends(get_current_admin),
    store: MongoTenantStore = Depends(get_mongo_store_dep),
) -> Dict[str, Any]:
    """Delete all ended/expired login logs while preserving active sessions."""
    deleted = store.clear_ended_sessions()
    return {
        "status": "success",
        "deleted_count": deleted,
        "message": f"Cleared {deleted} ended/expired login log(s).",
    }


@router.post("/sessions/{session_id}/revoke")
async def admin_revoke_session(
    session_id: str,
    _admin: Dict[str, Any] = Depends(get_current_admin),
    store: MongoTenantStore = Depends(get_mongo_store_dep),
) -> Dict[str, Any]:
    """Revoke a specific active login session."""
    revoked = store.deactivate_session(session_id, revoked_by="admin")
    if not revoked:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active session not found or already closed.",
        )
    return {"status": "success", "session_id": session_id, "revoked": True}


def _compute_initials(name: str, explicit: Optional[str]) -> str:
    if explicit and explicit.strip():
        return explicit.strip()[:4].upper()
    parts = [p for p in (name or "").strip().split() if p]
    if len(parts) >= 2:
        return (parts[0][0] + parts[-1][0]).upper()
    if parts:
        return parts[0][:2].upper()
    return "DV"


def _clean_http_url(url: str, field_label: str) -> str:
    val = (url or "").strip()
    if not val:
        return ""
    if not (val.startswith("https://") or val.startswith("http://")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{field_label} must start with https:// or http://",
        )
    return val


def _prepare_dev_doc(dev_id: str, payload: TeamDeveloperUpsertRequest) -> Dict[str, Any]:
    cleaned_extra = []
    for link in payload.extra_links:
        lbl = (link.label or "").strip()
        url = _clean_http_url(link.url, f"Link '{lbl or 'Custom'}'")
        if lbl and url:
            cleaned_extra.append({"label": lbl, "url": url})

    return {
        "dev_id": dev_id,
        "name": payload.name.strip(),
        "initials": _compute_initials(payload.name, payload.initials),
        "role": (payload.role or "").strip(),
        "email": (payload.email or "").strip(),
        "portfolio": _clean_http_url(payload.portfolio, "Portfolio URL"),
        "github": _clean_http_url(payload.github, "GitHub URL"),
        "linkedin": _clean_http_url(payload.linkedin, "LinkedIn URL"),
        "bio": (payload.bio or "").strip(),
        "extra_links": cleaned_extra,
        "order": payload.order,
    }


@router.post("/team", response_model=TeamDeveloperItem, status_code=status.HTTP_201_CREATED)
async def admin_add_team_developer(
    payload: TeamDeveloperUpsertRequest,
    _admin: Dict[str, Any] = Depends(get_current_admin),
    store: MongoTenantStore = Depends(get_mongo_store_dep),
) -> TeamDeveloperItem:
    """Add a new developer card to the About page."""
    dev_id = f"dev_{uuid.uuid4().hex[:10]}"
    saved = store.upsert_team_developer(_prepare_dev_doc(dev_id, payload))
    return TeamDeveloperItem(**saved)


@router.put("/team/{dev_id}", response_model=TeamDeveloperItem)
async def admin_update_team_developer(
    dev_id: str,
    payload: TeamDeveloperUpsertRequest,
    _admin: Dict[str, Any] = Depends(get_current_admin),
    store: MongoTenantStore = Depends(get_mongo_store_dep),
) -> TeamDeveloperItem:
    """Edit a developer's details or add/update/remove their links."""
    saved = store.upsert_team_developer(_prepare_dev_doc(dev_id, payload))
    return TeamDeveloperItem(**saved)


@router.delete("/team/{dev_id}")
async def admin_delete_team_developer(
    dev_id: str,
    _admin: Dict[str, Any] = Depends(get_current_admin),
    store: MongoTenantStore = Depends(get_mongo_store_dep),
) -> Dict[str, Any]:
    """Remove a developer card from the About page."""
    deleted = store.delete_team_developer(dev_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Developer not found.")
    return {"status": "success", "dev_id": dev_id, "deleted": True}
