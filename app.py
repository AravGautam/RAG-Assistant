"""
📚 Modular Production RAG Application - Multi-Tenant Streamlit Web UI
Enterprise Edition with:
- MongoDB Atlas + JWT Authentication (Login & Register pages)
- Strict Per-Tenant & Per-Session Data, File, Vector, and Retrieval Isolation
- Dual-Pane "NotebookLM" Layout (Interactive Document Viewer + Streaming Chat)
- Hybrid Dense + BM25 + CLIP Multimodal Retrieval with Verified Page Citations
"""
import base64
import concurrent.futures
import html
import json
import math
import os
import re
import shutil
import time
import urllib.parse
from datetime import datetime
from typing import Any, Dict, Iterator, List, Optional, Tuple

import requests
import streamlit as st
import streamlit.components.v1 as components

# Safe import for PyMuPDF with fallbacks for cloud deployment
try:
    import pymupdf
    HAS_PYMUPDF = True
except ImportError:
    try:
        import fitz as pymupdf
        HAS_PYMUPDF = True
    except ImportError:
        pymupdf = None
        HAS_PYMUPDF = False

try:
    import pypdf
    HAS_PYPDF = True
except ImportError:
    pypdf = None
    HAS_PYPDF = False

# Sync Streamlit Cloud secrets to os.environ so settings & modules pick them up automatically
try:
    if hasattr(st, "secrets"):
        for _k, _v in st.secrets.items():
            if isinstance(_v, (str, int, float, bool)) and _k not in os.environ:
                os.environ[_k] = str(_v)
except Exception:
    pass

from src.auth.security import sanitize_filename
from src.auth.service import AuthError, get_auth_service
from src.config.settings import get_settings

# ==========================================
# Page Configuration & Clean Styling
# ==========================================
st.set_page_config(
    page_title="PDF RAG Assistant",
    page_icon=":material/menu_book:",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Inline Lucide-style SVG icons (shadcn/ui icon set)
def _svg(path_markup: str, size: int = 15) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
        f'stroke-linecap="round" stroke-linejoin="round" style="display:inline-block;vertical-align:-0.15em;">'
        f'{path_markup}</svg>'
    )


ICON_BOOK = _svg('<path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H19a1 1 0 0 1 1 1v18a1 1 0 0 1-1 1H6.5a1 1 0 0 1 0-5H20"/>', 20)
ICON_LOCK = _svg('<rect width="18" height="11" x="3" y="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>', 15)
ICON_LAYERS = _svg('<path d="m12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83Z"/><path d="m22 17.65-9.17 4.16a2 2 0 0 1-1.66 0L2 17.65"/><path d="m22 12.65-9.17 4.16a2 2 0 0 1-1.66 0L2 12.65"/>', 15)
ICON_SEARCH = _svg('<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>', 15)
ICON_USER = _svg('<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>', 13)
ICON_BUILDING = _svg('<rect width="16" height="20" x="4" y="2" rx="2" ry="2"/><path d="M9 22v-4h6v4"/><path d="M8 6h.01"/><path d="M16 6h.01"/><path d="M12 6h.01"/><path d="M12 10h.01"/><path d="M12 14h.01"/><path d="M16 10h.01"/><path d="M16 14h.01"/><path d="M8 10h.01"/><path d="M8 14h.01"/>', 13)
ICON_FILE = _svg('<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/>', 15)
ICON_BOOKMARK = _svg('<path d="m19 21-7-4-7 4V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16z"/>', 14)

st.markdown("""
<style>
    /* Hide Streamlit default chrome & top-right Deploy toolbar */
    [data-testid="stSidebar"],
    [data-testid="collapsedControl"],
    [data-testid="stDeployButton"],
    [data-testid="stAppDeployButton"],
    [data-testid="stToolbar"],
    [data-testid="stDecoration"],
    .stDeployButton,
    #MainMenu,
    footer {
        display: none !important;
    }

    header[data-testid="stHeader"] {
        background: transparent !important;
        height: 0.5rem !important;
    }

    .block-container {
        padding-top: 1.1rem !important;
        padding-bottom: 1.5rem !important;
        max-width: 1560px !important;
    }

    /* Clean typography & theme-adaptive surfaces */
    .main-header {
        font-size: 1.65rem;
        font-weight: 700;
        color: var(--text-color);
        margin-bottom: 0.2rem;
        letter-spacing: -0.025em;
        line-height: 1.2;
        display: flex;
        align-items: center;
        gap: 8px;
    }
    .hero-title {
        font-size: 2.2rem;
        font-weight: 700;
        letter-spacing: -0.03em;
        line-height: 1.15;
        margin-bottom: 0.65rem;
        color: var(--text-color);
    }
    .sub-header {
        font-size: 0.88rem;
        color: var(--text-color);
        opacity: 0.8;
        margin-bottom: 0.5rem;
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 6px;
    }
    .badge-online {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        padding: 4px 10px;
        background-color: rgba(16, 185, 129, 0.12);
        color: #10B981;
        border: 1px solid rgba(16, 185, 129, 0.3);
        border-radius: 9999px;
        font-size: 0.76rem;
        font-weight: 600;
    }
    .status-dot {
        width: 7px;
        height: 7px;
        border-radius: 9999px;
        background-color: #10B981;
        display: inline-block;
    }
    .tenant-pill {
        display: inline-flex;
        align-items: center;
        gap: 5px;
        padding: 3px 10px;
        background-color: rgba(148, 163, 184, 0.12);
        color: var(--text-color);
        border: 1px solid rgba(148, 163, 184, 0.26);
        border-radius: 9999px;
        font-size: 0.76rem;
        font-weight: 600;
    }
    .feature-card {
        background-color: rgba(148, 163, 184, 0.06);
        border: 1px solid rgba(148, 163, 184, 0.2);
        border-radius: 10px;
        padding: 12px 15px;
        margin-bottom: 10px;
    }
    .feature-title {
        font-weight: 600;
        font-size: 0.9rem;
        color: var(--text-color);
        margin-bottom: 3px;
        display: flex;
        align-items: center;
        gap: 7px;
    }
    .feature-desc {
        font-size: 0.81rem;
        color: var(--text-color);
        opacity: 0.72;
        line-height: 1.45;
    }
    .doc-banner {
        background-color: rgba(148, 163, 184, 0.07);
        border: 1px solid rgba(148, 163, 184, 0.22);
        border-radius: 10px;
        padding: 10px 16px;
        margin-bottom: 0.85rem;
        font-size: 0.88rem;
        color: var(--text-color);
        display: flex;
        align-items: center;
        gap: 8px;
        flex-wrap: wrap;
    }
    .highlight-badge {
        background-color: rgba(245, 158, 11, 0.12);
        border-left: 3px solid #F59E0B;
        padding: 9px 13px;
        border-radius: 8px;
        font-size: 0.83rem;
        margin-bottom: 10px;
        color: var(--text-color);
    }
    .metric-pill {
        display: inline-block;
        color: var(--text-color);
        opacity: 0.68;
        font-size: 0.78rem;
        margin-top: 4px;
    }

    div[data-testid="stVerticalBlockBorderWrapper"] {
        border-radius: 12px !important;
        border-color: rgba(148, 163, 184, 0.22) !important;
    }

    /* Make chat input crisp, visible, and flush with the chat toolbar */
    [data-testid="stChatInput"] > div {
        border: 1px solid rgba(148, 163, 184, 0.42) !important;
        border-radius: 10px !important;
    }
    [data-testid="stChatInput"] > div:focus-within {
        border-color: rgba(244, 244, 245, 0.8) !important;
    }

    /* Fix Streamlit primary & form-submit buttons (including stBaseButton-* in Streamlit 1.67+) */
    button[kind="primary"],
    button[kind="primaryFormSubmit"],
    [data-testid="stBaseButton-primary"],
    [data-testid="stBaseButton-primaryFormSubmit"],
    div[data-testid="stFormSubmitButton"] button {
        background-color: #F4F4F5 !important;
        color: #09090B !important;
        border: 1px solid #D4D4D8 !important;
        border-radius: 8px !important;
        min-height: 42px !important;
        padding: 0.5rem 1.1rem !important;
        font-weight: 600 !important;
        font-size: 0.88rem !important;
        box-shadow: 0 1px 2px rgba(0, 0, 0, 0.12) !important;
        transition: background-color 0.15s ease, opacity 0.15s ease !important;
    }
    button[kind="primary"]:hover,
    button[kind="primaryFormSubmit"]:hover,
    [data-testid="stBaseButton-primary"]:hover,
    [data-testid="stBaseButton-primaryFormSubmit"]:hover,
    div[data-testid="stFormSubmitButton"] button:hover {
        background-color: #FFFFFF !important;
        border-color: #A1A1AA !important;
    }
    button[kind="primary"] *,
    button[kind="primaryFormSubmit"] *,
    [data-testid="stBaseButton-primary"] *,
    [data-testid="stBaseButton-primaryFormSubmit"] *,
    div[data-testid="stFormSubmitButton"] button * {
        color: #09090B !important;
        fill: #09090B !important;
    }

    /* Vertically center the home screen & auth hero rows */
    [data-testid="stVerticalBlock"]:has(#home-center-anchor) > [data-testid="stHorizontalBlock"],
    [data-testid="stVerticalBlock"]:has(#auth-center-anchor) > [data-testid="stHorizontalBlock"] {
        align-items: center !important;
    }

    /* Animated 4-step indexing view */
    @keyframes rag-spin {
        from { transform: rotate(0deg); }
        to { transform: rotate(360deg); }
    }
    .rag-spin {
        animation: rag-spin 0.9s linear infinite;
        display: inline-block;
    }
    .idx-header {
        display: flex;
        align-items: flex-start;
        justify-content: space-between;
        gap: 12px;
        margin-bottom: 14px;
    }
    .idx-pct-badge {
        font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
        font-size: 0.78rem;
        font-weight: 700;
        padding: 4px 10px;
        border-radius: 6px;
        border: 1px solid rgba(148, 163, 184, 0.25);
        background-color: rgba(148, 163, 184, 0.1);
        color: var(--text-color);
    }
    .idx-track {
        width: 100%;
        height: 6px;
        border-radius: 9999px;
        background-color: rgba(148, 163, 184, 0.22);
        overflow: hidden;
        margin-bottom: 18px;
    }
    .idx-fill {
        height: 100%;
        border-radius: 9999px;
        background-color: var(--text-color);
        transition: width 0.25s ease-out;
    }
    .idx-step {
        display: flex;
        align-items: flex-start;
        gap: 11px;
        padding: 9px 12px;
        border-radius: 8px;
        margin-bottom: 8px;
        border: 1px solid rgba(148, 163, 184, 0.16);
        background-color: rgba(148, 163, 184, 0.04);
    }
    .idx-step-active {
        border-color: rgba(148, 163, 184, 0.42);
        background-color: rgba(148, 163, 184, 0.1);
    }
    .idx-step-pending {
        opacity: 0.5;
    }
</style>
""", unsafe_allow_html=True)


# ==========================================
# Hybrid Architecture: FastAPI & In-Process Fallback
# ==========================================
settings = get_settings()
API_BASE_URL = f"http://localhost:{settings.port}"


def check_fastapi_backend() -> bool:
    """Check if the local FastAPI server is reachable."""
    try:
        res = requests.get(f"{API_BASE_URL}/health", timeout=1.5)
        return res.status_code == 200
    except Exception:
        return False


HAS_FASTAPI_SERVER = check_fastapi_backend()


def get_active_gemini_key() -> str:
    """Retrieve Gemini API key from environment variables or Streamlit Cloud Secrets."""
    if hasattr(st, "secrets"):
        try:
            if "GOOGLE_API_KEY" in st.secrets:
                return str(st.secrets["GOOGLE_API_KEY"]).strip()
        except Exception:
            pass
    if settings.google_api_key:
        return settings.google_api_key.strip()
    return os.getenv("GOOGLE_API_KEY", "").strip()


def get_active_gemini_model() -> str:
    """Retrieve active Gemini model dynamically, mapping retired aliases."""
    raw = (os.getenv("GEMINI_MODEL") or getattr(settings, "gemini_model", "") or "gemini-flash-lite-latest").strip()
    if raw in ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"):
        return "gemini-flash-lite-latest"
    return raw


@st.cache_resource(show_spinner=False)
def get_direct_pipeline():
    """Fallback in-process pipeline for Streamlit Community Cloud and standalone mode."""
    from src.embeddings.embedder import Embedder
    from src.generation.llm import GeminiLLM
    from src.pipeline.rag_pipeline import RAGPipeline
    from src.vectorstore.client import ChromaVectorStore

    embedder = Embedder.get_instance(
        model_name=settings.embedding_model_name,
        device=settings.embedding_device,
    )
    vector_store = ChromaVectorStore(
        persist_directory=settings.chroma_persist_directory,
        collection_name=settings.chroma_collection_name,
        embedder=embedder,
    )

    api_key = get_active_gemini_key()
    llm = (
        GeminiLLM(
            api_key=api_key,
            model=get_active_gemini_model(),
            temperature=settings.gemini_temperature,
        )
        if api_key
        else None
    )

    return RAGPipeline(
        vector_store=vector_store,
        llm=llm,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        top_k=settings.retrieval_top_k,
        similarity_threshold=settings.similarity_threshold,
    )


direct_pipeline = None if HAS_FASTAPI_SERVER else get_direct_pipeline()


# ==========================================
# Session State & Auth Helpers
# ==========================================
def init_session_state() -> None:
    defaults: Dict[str, Any] = {
        "auth_token": None,
        "current_user": None,
        "messages": [],
        "show_uploader": False,
        "pending_query": None,
        "view_mode": "Split View",
        "pdf_page": 1,
        "active_snippet": None,
        "selected_doc": None,
        "session_docs": [],
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


init_session_state()


def reset_workspace_view_state() -> None:
    st.session_state.messages = []
    st.session_state.show_uploader = False
    st.session_state.pending_query = None
    st.session_state.pdf_page = 1
    st.session_state.active_snippet = None
    st.session_state.selected_doc = None
    st.session_state.session_docs = []


def auth_headers() -> Dict[str, str]:
    token = st.session_state.get("auth_token")
    return {"Authorization": f"Bearer {token}"} if token else {}


def _apply_auth_payload(payload: Dict[str, Any]) -> None:
    st.session_state.auth_token = payload["access_token"]
    st.session_state.current_user = payload["user"]
    reset_workspace_view_state()


def perform_login(email: str, password: str) -> None:
    if HAS_FASTAPI_SERVER:
        res = requests.post(
            f"{API_BASE_URL}/api/v1/auth/login",
            json={"email": email, "password": password},
            timeout=15,
        )
        if res.status_code != 200:
            detail = res.json().get("detail", "Login failed.") if res.headers.get("content-type", "").startswith("application/json") else res.text
            raise AuthError(detail)
        _apply_auth_payload(res.json())
    else:
        payload = get_auth_service().login(email=email, password=password)
        _apply_auth_payload(payload)


def perform_register(username: str, email: str, password: str, workspace_name: Optional[str]) -> None:
    if HAS_FASTAPI_SERVER:
        res = requests.post(
            f"{API_BASE_URL}/api/v1/auth/register",
            json={
                "username": username,
                "email": email,
                "password": password,
                "workspace_name": workspace_name or None,
            },
            timeout=15,
        )
        if res.status_code not in (200, 201):
            detail = res.json().get("detail", "Registration failed.") if res.headers.get("content-type", "").startswith("application/json") else res.text
            raise AuthError(detail)
        _apply_auth_payload(res.json())
    else:
        payload = get_auth_service().register(
            username=username,
            email=email,
            password=password,
            workspace_name=workspace_name,
        )
        _apply_auth_payload(payload)


def perform_logout() -> None:
    token = st.session_state.get("auth_token")
    user = st.session_state.get("current_user")
    if token and user:
        try:
            if HAS_FASTAPI_SERVER:
                requests.post(f"{API_BASE_URL}/api/v1/auth/logout", headers=auth_headers(), timeout=5)
            else:
                get_auth_service().logout(user["session_id"])
        except Exception:
            pass
    st.session_state.auth_token = None
    st.session_state.current_user = None
    reset_workspace_view_state()


def verify_active_session() -> bool:
    """Validate that the cached JWT & MongoDB session are still active."""
    token = st.session_state.get("auth_token")
    if not token or not st.session_state.get("current_user"):
        return False

    try:
        if HAS_FASTAPI_SERVER:
            res = requests.get(f"{API_BASE_URL}/api/v1/auth/me", headers=auth_headers(), timeout=5)
            if res.status_code == 200:
                st.session_state.current_user = res.json()
                return True
            if res.status_code == 401:
                st.session_state.auth_token = None
                st.session_state.current_user = None
                reset_workspace_view_state()
                return False
            return True
        else:
            verified = get_auth_service().verify_token(token)
            st.session_state.current_user = verified.model_dump()
            return True
    except Exception:
        st.session_state.auth_token = None
        st.session_state.current_user = None
        reset_workspace_view_state()
        return False


# ==========================================
# Tenant-Isolated Document & Query Handlers
# ==========================================
def tenant_raw_dir(tenant_id: str) -> str:
    return os.path.join("data", "raw", tenant_id)


def tenant_images_dir(tenant_id: str) -> str:
    return os.path.join("data", "extracted_images", tenant_id)


def save_uploaded_file(file_bytes: bytes, filename: str, tenant_id: str, replace_existing: bool) -> str:
    """Save raw file bytes strictly inside data/raw/<tenant_id>/."""
    safe_name = sanitize_filename(filename)
    raw_dir = tenant_raw_dir(tenant_id)
    img_dir = tenant_images_dir(tenant_id)

    if replace_existing:
        shutil.rmtree(raw_dir, ignore_errors=True)
        shutil.rmtree(img_dir, ignore_errors=True)

    os.makedirs(raw_dir, exist_ok=True)
    target_path = os.path.join(raw_dir, safe_name)
    with open(target_path, "wb") as f:
        f.write(file_bytes)
    return target_path


def get_tenant_active_documents(current_user: Dict[str, Any], session_only: bool = False) -> Tuple[List[str], int]:
    """
    Retrieve documents belonging strictly to the authenticated tenant (and optionally current session).
    """
    tenant_id = current_user["tenant_id"]
    session_id = current_user["session_id"] if session_only else None

    if HAS_FASTAPI_SERVER:
        try:
            res = requests.get(
                f"{API_BASE_URL}/api/v1/documents",
                params={"session_only": "true" if session_only else "false"},
                headers=auth_headers(),
                timeout=8,
            )
            if res.status_code == 200:
                data = res.json()
                docs = data.get("documents", [])
                total_chunks = int(data.get("total_chunks", 0))
                return docs, total_chunks
            if res.status_code == 401:
                perform_logout()
                st.rerun()
        except Exception:
            pass

    pipeline = direct_pipeline or get_direct_pipeline()
    try:
        docs = pipeline.list_documents(tenant_id=tenant_id, session_id=session_id)
        total_chunks = pipeline.count(tenant_id=tenant_id, session_id=session_id)
        return docs, total_chunks
    except Exception:
        return [], 0


def upload_document_universal(
    file_bytes: bytes,
    filename: str,
    replace_existing: bool,
    current_user: Dict[str, Any],
    token: Optional[str] = None,
) -> Dict[str, Any]:
    """Index a document strictly under the authenticated user's tenant_id and session_id."""
    tenant_id = current_user["tenant_id"]
    user_id = current_user["user_id"]
    session_id = current_user["session_id"]
    safe_name = sanitize_filename(filename)

    if HAS_FASTAPI_SERVER:
        hdrs = {"Authorization": f"Bearer {token}"} if token else {}
        files = {"file": (safe_name, file_bytes, "application/octet-stream")}
        params = {"clear_existing": "true" if replace_existing else "false"}
        res = requests.post(
            f"{API_BASE_URL}/api/v1/documents/upload",
            files=files,
            params=params,
            headers=hdrs,
            timeout=120,
        )
        if res.status_code == 401:
            raise AuthError("Your session expired. Please sign in again.")
        if res.status_code not in (200, 201):
            detail = res.json().get("detail", res.text) if res.headers.get("content-type", "").startswith("application/json") else res.text
            raise RuntimeError(f"Upload failed: {detail}")
        return res.json()

    save_uploaded_file(file_bytes, safe_name, tenant_id=tenant_id, replace_existing=replace_existing)
    pipeline = direct_pipeline or get_direct_pipeline()
    stats = pipeline.index_document(
        file_bytes=file_bytes,
        filename=safe_name,
        clear_existing=replace_existing,
        tenant_id=tenant_id,
        user_id=user_id,
        session_id=session_id,
    )
    try:
        from src.auth.mongo_store import get_mongo_store
        store = get_mongo_store()
        if replace_existing:
            store.clear_tenant_documents(tenant_id)
        store.upsert_document_record(
            tenant_id=tenant_id,
            user_id=user_id,
            session_id=session_id,
            filename=safe_name,
            stats=stats,
        )
    except Exception:
        pass
    return stats


def delete_all_documents_universal(current_user: Dict[str, Any], session_only: bool = False) -> int:
    """Clear documents strictly for the authenticated user's tenant (never affecting other tenants)."""
    tenant_id = current_user["tenant_id"]
    session_id = current_user["session_id"] if session_only else None

    if HAS_FASTAPI_SERVER:
        res = requests.delete(
            f"{API_BASE_URL}/api/v1/documents/clear-all",
            params={"session_only": "true" if session_only else "false"},
            headers=auth_headers(),
            timeout=15,
        )
        if res.status_code == 200:
            return int(res.json().get("chunks_cleared", 0))
        if res.status_code == 401:
            perform_logout()
            raise AuthError("Your session expired. Please sign in again.")

    pipeline = direct_pipeline or get_direct_pipeline()
    if session_id:
        for fname in pipeline.list_documents(tenant_id=tenant_id, session_id=session_id):
            raw_p = os.path.join(tenant_raw_dir(tenant_id), fname)
            if os.path.isfile(raw_p):
                try:
                    os.remove(raw_p)
                except OSError:
                    pass
    else:
        shutil.rmtree(tenant_raw_dir(tenant_id), ignore_errors=True)
        shutil.rmtree(tenant_images_dir(tenant_id), ignore_errors=True)

    cleared = pipeline.clear_all(tenant_id=tenant_id, session_id=session_id)
    try:
        from src.auth.mongo_store import get_mongo_store
        get_mongo_store().clear_tenant_documents(tenant_id, session_id=session_id)
    except Exception:
        pass
    return cleared


def fluid_word_stream(raw_stream: Iterator[str], delay: float = 0.008) -> Iterator[str]:
    """Smoothly streams text word-by-word with natural typing cadence."""
    for chunk in raw_stream:
        words = chunk.split(" ")
        for idx, word in enumerate(words):
            suffix = " " if idx < len(words) - 1 else ""
            yield word + suffix
            if delay > 0:
                time.sleep(delay)


def _stream_via_fastapi(
    question: str,
    target_doc: Optional[str],
    chat_history: Optional[List[Dict[str, Any]]],
    session_only: bool,
) -> Tuple[Iterator[str], Dict[str, Any]]:
    """
    Call FastAPI SSE endpoint `/api/v1/chat/stream` with Bearer token and parse events.
    Returns (token_iterator, state_box) where state_box is populated with 'citations' and 'effective_query'.
    """
    state_box: Dict[str, Any] = {"citations": [], "effective_query": question}
    clean_history = (
        [
            {"role": str(m.get("role", "user")), "content": str(m.get("content", ""))}
            for m in chat_history
        ]
        if chat_history
        else None
    )
    payload = {
        "query": question,
        "filter": {"filename": target_doc} if target_doc else None,
        "chat_history": clean_history,
        "session_only": session_only,
    }
    resp = requests.post(
        f"{API_BASE_URL}/api/v1/chat/stream",
        json=payload,
        headers=auth_headers(),
        stream=True,
        timeout=120,
    )
    if resp.status_code == 401:
        perform_logout()
        raise AuthError("Your session expired. Please sign in again.")
    if resp.status_code != 200:
        detail = resp.text
        try:
            detail = resp.json().get("detail", detail)
        except Exception:
            pass
        raise RuntimeError(f"Query failed ({resp.status_code}): {detail}")

    def sse_token_iter() -> Iterator[str]:
        event_name = "message"
        for raw_line in resp.iter_lines(decode_unicode=True):
            if raw_line is None:
                continue
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("event:"):
                event_name = line[len("event:"):].strip()
                continue
            if line.startswith("data:"):
                data_str = line[len("data:"):].strip()
                if data_str == "[DONE]" or event_name == "done":
                    break
                try:
                    data = json.loads(data_str)
                except Exception:
                    continue

                if event_name == "meta" and "effective_query" in data:
                    state_box["effective_query"] = data["effective_query"]
                elif event_name == "token" and "token" in data:
                    yield data["token"]
                elif event_name == "citations" and "citations" in data:
                    state_box["citations"] = data["citations"]
                elif event_name == "error":
                    raise RuntimeError(data.get("error", "Streaming error"))

    return sse_token_iter(), state_box


def query_rag_stream_universal(
    question: str,
    current_user: Dict[str, Any],
    target_doc: Optional[str] = None,
    chat_history: Optional[List[Dict[str, str]]] = None,
    session_only: bool = False,
) -> Tuple[Iterator[str], Dict[str, Any]]:
    """Stream answer tokens strictly scoped to the authenticated user's tenant."""
    if HAS_FASTAPI_SERVER:
        return _stream_via_fastapi(
            question=question,
            target_doc=target_doc,
            chat_history=chat_history,
            session_only=session_only,
        )

    filter_dict = {"filename": target_doc} if target_doc else None
    pipeline = direct_pipeline or get_direct_pipeline()

    active_key = get_active_gemini_key()
    if not active_key:
        raise ValueError("GOOGLE_API_KEY environment variable is missing. Add it to your .env file or Streamlit Cloud Secrets.")

    from src.generation.llm import GeminiLLM
    pipeline.llm = GeminiLLM(
        api_key=active_key,
        model=get_active_gemini_model(),
        temperature=settings.gemini_temperature,
    )

    token_stream, citations, effective_query = pipeline.query_stream_sync(
        question=question,
        top_k=settings.retrieval_top_k,
        filter_dict=filter_dict,
        chat_history=chat_history,
        tenant_id=current_user["tenant_id"],
        session_id=current_user["session_id"] if session_only else None,
    )
    return token_stream, {"citations": citations, "effective_query": effective_query}


def generate_chat_report(
    messages: List[Dict[str, Any]],
    docs: List[str],
    chunk_count: int,
    current_user: Dict[str, Any],
) -> str:
    """Compile conversation and citations into a clean Markdown report."""
    lines = [
        "# PDF RAG Assistant — Conversation Report",
        f"**Date Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"**User:** {current_user.get('username')} ({current_user.get('email')})",
        f"**Tenant Workspace:** `{current_user.get('tenant_id')}`",
        f"**Indexed Documents:** {', '.join(docs) if docs else 'None'}",
        f"**Total Chunks In Workspace:** {chunk_count}",
        "",
        "---",
        "",
    ]
    for msg in messages:
        if msg["role"] == "user":
            lines.append(f"### Q: {msg['content']}")
        else:
            lines.append(f"**Answer:**\n{msg['content']}\n")
            if msg.get("citations"):
                lines.append("**Source Citations:**")
                for cite in msg["citations"]:
                    lines.append(f"- *[{cite['filename']} - Page {cite['page']}]* {cite['content'][:140]}...")
                lines.append("")
            lines.append("---")
            lines.append("")
    return "\n".join(lines)


# ==========================================
# Login & Register Gate Page
# ==========================================
def render_auth_page() -> None:
    """Render a centered, theme-adaptive Login & Registration page."""
    st.markdown(f'<div class="main-header">{ICON_BOOK} <span>PDF Assistant</span></div>', unsafe_allow_html=True)

    st.markdown("<div id='auth-center-anchor' style='height: clamp(44px, 11vh, 130px);'></div>", unsafe_allow_html=True)

    _, col_hero, col_auth, _ = st.columns([0.12, 1.15, 1.0, 0.12], gap="large")

    with col_hero:
        st.markdown('<div class="hero-title">Ask questions about your documents, privately.</div>', unsafe_allow_html=True)
        st.markdown(
            "<p style='font-size:0.98rem; opacity:0.78; line-height:1.55; margin-bottom:20px;'>"
            "Upload PDFs, images, and notes into your personal workspace and get clear answers "
            "with links straight to the exact page."
            "</p>",
            unsafe_allow_html=True,
        )

        st.markdown(
            f"""
            <div class="feature-card">
                <div class="feature-title">{ICON_LOCK} <span>Private Workspace</span></div>
                <div class="feature-desc">Your uploaded files and conversations stay completely private to your account.</div>
            </div>
            <div class="feature-card">
                <div class="feature-title">{ICON_LAYERS} <span>Understands Text &amp; Visuals</span></div>
                <div class="feature-desc">Reads written pages as well as diagrams, charts, tables, and scanned documents.</div>
            </div>
            <div class="feature-card">
                <div class="feature-title">{ICON_SEARCH} <span>Side-by-Side Page References</span></div>
                <div class="feature-desc">Click any source reference in an answer to jump right to that page in your document.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col_auth:
        with st.container(border=True):
            st.markdown("#### Access Your Workspace")
            st.caption("Sign in or set up your personal document workspace.")

            tab_login, tab_register = st.tabs(["Sign In", "Create Account"])

            with tab_login:
                with st.form("login_form", clear_on_submit=False):
                    login_email = st.text_input("Email", placeholder="you@example.com")
                    login_password = st.text_input("Password", type="password", placeholder="Enter your password")
                    login_submit = st.form_submit_button("Sign In", type="primary", use_container_width=True)

                if login_submit:
                    if not login_email.strip() or not login_password:
                        st.error("Please enter both your email and password.")
                    else:
                        try:
                            with st.spinner("Signing in..."):
                                perform_login(login_email.strip(), login_password)
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))

            with tab_register:
                with st.form("register_form", clear_on_submit=False):
                    reg_username = st.text_input("Your Name", placeholder="Arav Gupta")
                    reg_email = st.text_input("Email", placeholder="arav@example.com")
                    reg_workspace = st.text_input("Workspace Name (optional)", placeholder="Study Notes")
                    reg_password = st.text_input("Password (at least 6 characters)", type="password")
                    reg_confirm = st.text_input("Confirm Password", type="password")
                    reg_submit = st.form_submit_button("Create Account", type="primary", use_container_width=True)

                if reg_submit:
                    if not reg_username.strip() or not reg_email.strip() or not reg_password:
                        st.error("Name, email, and password are required.")
                    elif reg_password != reg_confirm:
                        st.error("Passwords do not match.")
                    else:
                        try:
                            with st.spinner("Setting up your workspace..."):
                                perform_register(
                                    username=reg_username.strip(),
                                    email=reg_email.strip(),
                                    password=reg_password,
                                    workspace_name=reg_workspace.strip() or None,
                                )
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))


# Enforce login gate before anything else runs
if not verify_active_session():
    render_auth_page()
    st.stop()


# ==========================================
# Authenticated Tenant Workspace Context
# ==========================================
current_user: Dict[str, Any] = st.session_state.current_user
tenant_id: str = current_user["tenant_id"]

active_docs, total_chunks = get_tenant_active_documents(current_user)
st.session_state.session_docs = active_docs
if active_docs and (not st.session_state.selected_doc or st.session_state.selected_doc not in active_docs):
    st.session_state.selected_doc = active_docs[0]
elif not active_docs:
    st.session_state.selected_doc = None


def set_pdf_page_jump(page: int, filename: Optional[str] = None, snippet: Optional[str] = None):
    """Safely update session state keys to jump the document viewer to a page."""
    try:
        page_num = max(1, int(float(page)))
    except (ValueError, TypeError):
        page_num = 1
    st.session_state.pdf_page = page_num
    st.session_state.view_mode = "Split View"
    if filename:
        st.session_state.selected_doc = filename
    if snippet:
        st.session_state.active_snippet = snippet.strip()[:300]


# ==========================================
# 1. Header & Authenticated Tenant Status Bar
# ==========================================
top_col1, top_col2, top_col3 = st.columns([2.5, 1.0, 0.5])

with top_col1:
    safe_user = html.escape(current_user["username"])
    st.markdown(f'<div class="main-header">{ICON_BOOK} <span>PDF Assistant</span></div>', unsafe_allow_html=True)
    st.markdown(
        f'<div class="sub-header">'
        f'<span class="tenant-pill">{ICON_USER} {safe_user}</span>'
        f'<span>Side-by-Side Document Workspace</span>'
        f'</div>',
        unsafe_allow_html=True,
    )

with top_col2:
    if active_docs:
        st.markdown("<div style='height: 14px;'></div>", unsafe_allow_html=True)
        view_idx = 0 if st.session_state.view_mode == "Split View" else 1
        view_choice = st.radio(
            "Layout Mode",
            options=["Split View", "Full Chat"],
            index=view_idx,
            horizontal=True,
            label_visibility="collapsed",
            key=f"layout_mode_radio_{st.session_state.view_mode}",
        )
        st.session_state.view_mode = view_choice

with top_col3:
    st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)
    if st.button("Sign Out", icon=":material/logout:", use_container_width=True, key="logout_btn"):
        perform_logout()
        st.rerun()


def render_indexing_progress_html(
    filename: str,
    size_bytes: int,
    workspace_name: str,
    elapsed_sec: float,
    done: bool = False,
) -> str:
    """Render an animated 4-step indexing progress view matching the Next.js UI."""
    pct = 100 if done else min(94, max(8, 12 + int(82 * (1.0 - math.exp(-elapsed_sec / 5.5)))))
    active_idx = 4 if done else (0 if elapsed_sec < 0.8 else 1 if elapsed_sec < 2.4 else 2 if elapsed_sec < 4.8 else 3)

    steps = [
        ("Uploading document", "Saving your file securely to your private workspace"),
        ("Reading text &amp; visuals", "Scanning pages, tables, and diagrams"),
        ("Organizing sections", "Mapping content to exact page numbers"),
        ("Preparing search", "Getting everything ready for your questions"),
    ]

    spinner_svg = (
        '<svg class="rag-spin" xmlns="http://www.w3.org/2000/svg" width="15" height="15" '
        'viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" '
        'stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-6.219-8.56"/></svg>'
    )
    check_svg = (
        '<span style="display:inline-flex;align-items:center;justify-content:center;width:16px;height:16px;'
        'border-radius:9999px;background:rgba(16,185,129,0.18);color:#10B981;">'
        '<svg xmlns="http://www.w3.org/2000/svg" width="11" height="11" viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M20 6 9 17l-5-5"/></svg></span>'
    )
    dot_svg = '<span style="display:inline-block;width:7px;height:7px;border-radius:9999px;background:rgba(148,163,184,0.5);margin:4px;"></span>'

    steps_html = []
    for idx, (title, detail) in enumerate(steps):
        is_done = idx < active_idx
        is_cur = idx == active_idx and not done
        cls = "idx-step idx-step-active" if is_cur else ("idx-step" if is_done else "idx-step idx-step-pending")
        icon = check_svg if is_done else (spinner_svg if is_cur else dot_svg)
        steps_html.append(
            f'<div class="{cls}">'
            f'<div style="margin-top:2px;">{icon}</div>'
            f'<div><div style="font-size:0.83rem;font-weight:600;color:var(--text-color);">{title}</div>'
            f'<div style="font-size:0.75rem;opacity:0.65;color:var(--text-color);">{detail}</div></div>'
            f'</div>'
        )

    safe_name = html.escape(filename)
    safe_ws = html.escape(workspace_name)
    kb = size_bytes / 1024.0
    status_label = f"Ready in {safe_ws}" if done else f"Preparing {safe_ws}"

    return (
        f'<div class="idx-header">'
        f'<div>'
        f'<div style="font-size:0.78rem;opacity:0.7;display:flex;align-items:center;gap:6px;">{check_svg if done else spinner_svg} <span>{status_label}</span></div>'
        f'<div style="font-size:1.05rem;font-weight:700;margin-top:4px;color:var(--text-color);">{safe_name}</div>'
        f'<div style="font-size:0.76rem;opacity:0.6;margin-top:2px;">{kb:.1f} KB &middot; {elapsed_sec:.1f}s elapsed</div>'
        f'</div>'
        f'<span class="idx-pct-badge">{pct}%</span>'
        f'</div>'
        f'<div class="idx-track"><div class="idx-fill" style="width:{pct}%;"></div></div>'
        f'{"".join(steps_html)}'
    )


@st.dialog("Upload Document", width="large", icon=":material/upload_file:")
def open_upload_dialog() -> None:
    """Modal dialog for uploading and indexing a document with live progress animation."""
    upload_slot = st.empty()
    with upload_slot.container():
        st.caption("Supports PDF, PNG, JPG, WEBP, Markdown, and TXT. Files stay private to your account.")

        uploaded_file = st.file_uploader(
            "Choose file",
            type=["pdf", "png", "jpg", "jpeg", "webp", "md", "txt"],
            label_visibility="collapsed",
            key="dialog_session_uploader",
        )

        start_indexing = False
        replace_chk = False
        if uploaded_file is not None:
            if active_docs:
                replace_chk = st.checkbox("Replace my existing files", value=False, key="dialog_replace_chk")
            start_indexing = st.button(
                "Upload & Start Chatting",
                icon=":material/upload_file:",
                type="primary",
                use_container_width=True,
                key="dialog_start_chat_btn",
            )
        else:
            st.caption("Drop or browse a file above to begin.")

    if uploaded_file is not None and start_indexing:
        file_bytes = uploaded_file.getvalue()
        fname = uploaded_file.name
        auth_tok = st.session_state.get("auth_token")
        t0 = time.time()
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                fut = pool.submit(
                    upload_document_universal,
                    file_bytes,
                    fname,
                    replace_chk,
                    current_user,
                    auth_tok,
                )
                while not fut.done():
                    elapsed = time.time() - t0
                    upload_slot.markdown(
                        render_indexing_progress_html(
                            filename=fname,
                            size_bytes=len(file_bytes),
                            workspace_name=current_user["workspace_name"],
                            elapsed_sec=elapsed,
                            done=False,
                        ),
                        unsafe_allow_html=True,
                    )
                    time.sleep(0.15)
                fut.result()

            upload_slot.markdown(
                render_indexing_progress_html(
                    filename=fname,
                    size_bytes=len(file_bytes),
                    workspace_name=current_user["workspace_name"],
                    elapsed_sec=time.time() - t0,
                    done=True,
                ),
                unsafe_allow_html=True,
            )
            time.sleep(0.25)
            st.session_state.selected_doc = sanitize_filename(fname)
            st.session_state.pdf_page = 1
            st.session_state.active_snippet = None
            st.session_state.show_uploader = False
            if replace_chk:
                st.session_state.messages = []
            st.session_state.view_mode = "Split View"
            st.rerun()
        except AuthError as ae:
            perform_logout()
            st.error(str(ae))
            st.rerun()
        except Exception as e:
            st.error(f"Failed to index document: {str(e)}")


# ==========================================
# 2. Document Banner & Home Screen
# ==========================================
selected_target_doc: Optional[str] = st.session_state.selected_doc

if active_docs:
    doc_info = (
        f"Active File: <strong>{html.escape(active_docs[0])}</strong>"
        if len(active_docs) == 1
        else f"<strong>{len(active_docs)} Files</strong> in Your Workspace"
    )
    st.markdown(
        f'<div class="doc-banner">'
        f'{ICON_FILE} <span>{doc_info}</span>'
        f'&nbsp;&middot;&nbsp; <span style="color:#10B981; font-weight:600;">{ICON_LOCK} Private Workspace</span>'
        f'</div>',
        unsafe_allow_html=True,
    )

else:
    st.markdown("<div id='home-center-anchor' style='height: clamp(44px, 12vh, 140px);'></div>", unsafe_allow_html=True)
    _, home_left, home_right, _ = st.columns([0.12, 1.15, 1.0, 0.12], gap="large")

    with home_left:
        st.markdown(
            f"<div style='font-size:0.75rem; font-weight:600; text-transform:uppercase; letter-spacing:0.08em; opacity:0.6; margin-top:12px;'>Welcome, {safe_user}</div>"
            f"<h1 style='margin:10px 0 12px 0; font-size:2.55rem; font-weight:700; letter-spacing:-0.03em; line-height:1.12;'>Understand any document in seconds.</h1>"
            f"<p style='font-size:0.98rem; opacity:0.76; line-height:1.6; margin-bottom:24px; max-width:520px;'>"
            f"Drop in a PDF, diagram, image, or note. Summarize long files, ask follow-up questions, "
            f"and jump straight to the exact page behind every answer."
            f"</p>",
            unsafe_allow_html=True,
        )

        cta_col, _ = st.columns([1.1, 1.4])
        with cta_col:
            if st.button(
                "Upload & Summarize",
                icon=":material/upload_file:",
                type="primary",
                use_container_width=True,
                key="home_open_upload_btn",
            ):
                open_upload_dialog()

        st.markdown(
            """
            <div style="display:grid; grid-template-columns:repeat(3,1fr); gap:16px; margin-top:34px; padding-top:20px; border-top:1px solid rgba(148,163,184,0.2);">
                <div>
                    <div style="font-family:ui-monospace,monospace; font-size:0.75rem; opacity:0.5;">01</div>
                    <div style="font-size:0.84rem; font-weight:600; margin-top:4px;">Upload a file</div>
                    <div style="font-size:0.76rem; opacity:0.65; margin-top:2px;">PDF, image, Markdown, or text</div>
                </div>
                <div>
                    <div style="font-family:ui-monospace,monospace; font-size:0.75rem; opacity:0.5;">02</div>
                    <div style="font-size:0.84rem; font-weight:600; margin-top:4px;">Ask or summarize</div>
                    <div style="font-size:0.76rem; opacity:0.65; margin-top:2px;">Reads both text and visuals</div>
                </div>
                <div>
                    <div style="font-family:ui-monospace,monospace; font-size:0.75rem; opacity:0.5;">03</div>
                    <div style="font-size:0.84rem; font-weight:600; margin-top:4px;">Verify on page</div>
                    <div style="font-size:0.76rem; opacity:0.65; margin-top:2px;">Click references to jump</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with home_right:
        with st.container(border=True):
            st.markdown(
                f"""
                <div style="display:flex; align-items:center; justify-content:space-between; padding-bottom:10px; border-bottom:1px solid rgba(148,163,184,0.18); font-size:0.78rem;">
                    <span style="display:inline-flex; align-items:center; gap:6px; font-weight:600; opacity:0.85;">{ICON_FILE} Workspace Preview</span>
                    <span style="display:inline-flex; align-items:center; gap:5px; color:#10B981; font-weight:600;">{ICON_LOCK} Private</span>
                </div>
                <div style="display:grid; grid-template-columns:5fr 7fr; gap:12px; margin-top:12px;">
                    <div style="border:1px solid rgba(148,163,184,0.2); border-radius:10px; padding:12px; background:rgba(148,163,184,0.04);">
                        <div style="display:flex; justify-content:space-between; font-size:0.7rem; opacity:0.55; margin-bottom:10px;">
                            <span>report.pdf</span><span>Page 3</span>
                        </div>
                        <div style="height:7px; width:75%; border-radius:4px; background:rgba(148,163,184,0.25); margin-bottom:7px;"></div>
                        <div style="height:7px; width:100%; border-radius:4px; background:rgba(148,163,184,0.22); margin-bottom:9px;"></div>
                        <div style="border-left:2px solid #F59E0B; background:rgba(245,158,11,0.14); padding:6px 8px; border-radius:4px; margin-bottom:9px;">
                            <div style="font-size:0.68rem; font-weight:600; color:#F59E0B;">{ICON_BOOKMARK} Highlighted source</div>
                            <div style="height:6px; width:85%; border-radius:4px; background:rgba(245,158,11,0.3); margin-top:5px;"></div>
                        </div>
                        <div style="height:7px; width:82%; border-radius:4px; background:rgba(148,163,184,0.22); margin-bottom:10px;"></div>
                        <div style="height:44px; border:1px dashed rgba(148,163,184,0.3); border-radius:6px; display:flex; align-items:center; justify-content:center; font-size:0.7rem; opacity:0.55;">
                            {ICON_LAYERS} &nbsp;Diagram
                        </div>
                    </div>
                    <div style="border:1px solid rgba(148,163,184,0.2); border-radius:10px; padding:12px; background:rgba(148,163,184,0.04); display:flex; flex-direction:column; justify-content:space-between;">
                        <div>
                            <div style="margin-left:auto; width:82%; background:rgba(244,244,245,0.92); color:#09090B; border-radius:8px; padding:7px 10px; font-size:0.74rem; font-weight:500; margin-bottom:9px;">
                                Summarize the system architecture on page 3.
                            </div>
                            <div style="border:1px solid rgba(148,163,184,0.2); border-radius:8px; padding:9px 10px; font-size:0.73rem; line-height:1.45; opacity:0.9;">
                                The document outlines a modular workflow that reads both written sections and embedded diagrams, returning answers with direct page links.
                                <div style="display:flex; justify-content:space-between; align-items:center; margin-top:8px; padding-top:7px; border-top:1px solid rgba(148,163,184,0.16); font-size:0.68rem; opacity:0.75;">
                                    <span>Source 1 &middot; report.pdf</span>
                                    <span style="border:1px solid rgba(148,163,184,0.3); border-radius:4px; padding:1px 6px;">{ICON_SEARCH} P.3</span>
                                </div>
                            </div>
                        </div>
                        <div style="margin-top:10px; border:1px solid rgba(148,163,184,0.22); border-radius:6px; padding:6px 9px; font-size:0.7rem; opacity:0.5;">
                            Ask a follow-up question...
                        </div>
                    </div>
                </div>
                <div style="display:flex; justify-content:space-between; font-size:0.72rem; opacity:0.6; margin-top:12px; padding:0 2px;">
                    <span>Supports PDF, PNG, JPG, WEBP, Markdown &amp; TXT</span>
                    <span>One-click report export</span>
                </div>
                """,
                unsafe_allow_html=True,
            )


# ==========================================
# 3. Interactive Document Viewer (Left Pane)
# ==========================================
def render_document_viewer(docs: List[str], current_target_doc: Optional[str]):
    """Render the left column document previewer strictly from the tenant's raw storage."""
    target_name = current_target_doc or (docs[0] if docs else None)
    if not target_name:
        st.info("No document selected.")
        return

    safe_name = sanitize_filename(target_name)
    raw_path = os.path.join(tenant_raw_dir(tenant_id), safe_name)
    ext = os.path.splitext(safe_name)[1].lower()

    with st.container(border=True):
        if len(docs) > 1:
            chosen_doc = st.selectbox(
                "Preview Document",
                options=docs,
                index=docs.index(target_name) if target_name in docs else 0,
                key="viewer_doc_selector",
            )
            if chosen_doc != target_name:
                st.session_state.selected_doc = chosen_doc
                st.session_state.pdf_page = 1
                st.session_state.active_snippet = None
                st.rerun()

        if ext == ".pdf" and os.path.exists(raw_path):
            try:
                doc = None
                total_pages = 1
                if HAS_PYMUPDF:
                    try:
                        doc = pymupdf.open(raw_path)
                        total_pages = max(1, len(doc))
                    except Exception:
                        doc = None

                if doc is None and HAS_PYPDF:
                    try:
                        reader = pypdf.PdfReader(raw_path)
                        total_pages = max(1, len(reader.pages))
                    except Exception:
                        total_pages = 1

                if st.session_state.pdf_page < 1:
                    st.session_state.pdf_page = 1
                elif st.session_state.pdf_page > total_pages:
                    st.session_state.pdf_page = total_pages

                cur_page = st.session_state.pdf_page

                vc1, vc2, vc3, vc4 = st.columns([1, 1.8, 1, 1.2])
                with vc1:
                    if st.button("Prev", icon=":material/chevron_left:", disabled=(cur_page <= 1), use_container_width=True, key=f"viewer_prev_{cur_page}"):
                        set_pdf_page_jump(cur_page - 1)
                        st.session_state.active_snippet = None
                        st.rerun()
                with vc2:
                    st.markdown(
                        f"<div style='text-align: center; font-weight:600; padding-top:4px;'>Page {cur_page} of {total_pages}</div>",
                        unsafe_allow_html=True,
                    )
                with vc3:
                    if st.button("Next", icon=":material/chevron_right:", disabled=(cur_page >= total_pages), use_container_width=True, key=f"viewer_next_{cur_page}"):
                        set_pdf_page_jump(cur_page + 1)
                        st.session_state.active_snippet = None
                        st.rerun()
                with vc4:
                    jump_to = st.number_input(
                        "Go to",
                        min_value=1,
                        max_value=total_pages,
                        value=cur_page,
                        step=1,
                        label_visibility="collapsed",
                        key=f"viewer_page_input_{cur_page}",
                    )
                    if jump_to != cur_page:
                        set_pdf_page_jump(jump_to)
                        st.session_state.active_snippet = None
                        st.rerun()

                if st.session_state.get("active_snippet"):
                    safe_snip = html.escape(st.session_state.active_snippet)
                    st.markdown(
                        f'<div class="highlight-badge">{ICON_BOOKMARK} <strong>Focused Citation (Page {cur_page}):</strong><br/>'
                        f'<em>"{safe_snip}"</em></div>',
                        unsafe_allow_html=True,
                    )

                def render_native_pdf(t_name: str, r_path: str, page_num: int):
                    if HAS_FASTAPI_SERVER and st.session_state.get("auth_token"):
                        encoded_name = urllib.parse.quote(t_name)
                        encoded_token = urllib.parse.quote(st.session_state["auth_token"])
                        raw_url = (
                            f"{API_BASE_URL}/api/v1/documents/raw/{encoded_name}"
                            f"?token={encoded_token}&p={page_num}&ts={int(time.time()*1000)}#page={page_num}&view=FitH,0,0"
                        )
                        components.html(
                            f"""
                            <iframe id="pdf_frame_{page_num}"
                                    src="{raw_url}"
                                    width="100%"
                                    height="430px"
                                    style="border: 1px solid rgba(148,163,184,0.3); border-radius: 8px;">
                            </iframe>
                            """,
                            height=440,
                        )
                    else:
                        with open(r_path, "rb") as f:
                            b64_pdf = base64.b64encode(f.read()).decode("utf-8")
                        components.html(
                            f"""
                            <iframe id="pdf_frame_{page_num}_{int(time.time()*1000)}"
                                    src="data:application/pdf;base64,{b64_pdf}#page={page_num}&view=FitH,0,0"
                                    width="100%"
                                    height="430px"
                                    type="application/pdf"
                                    style="border: 1px solid rgba(148,163,184,0.3); border-radius: 8px;">
                            </iframe>
                            """,
                            height=440,
                        )

                if doc is not None:
                    tab_slide, tab_embed = st.tabs(["Slide View", "Native PDF"])

                    with tab_slide:
                        page_obj = doc.load_page(cur_page - 1)

                        if st.session_state.get("active_snippet"):
                            try:
                                clean_text = re.sub(r'[\r\n\t]+', ' ', st.session_state.active_snippet).strip()
                                words = [w for w in clean_text.split() if len(w) > 3][:6]
                                search_phrase = " ".join(words[:4]) if words else clean_text[:25]
                                rects = page_obj.search_for(search_phrase)
                                if not rects and words:
                                    rects = page_obj.search_for(words[0])
                                for r in rects:
                                    annot = page_obj.add_highlight_annot(r)
                                    if annot:
                                        annot.set_colors(stroke=(1.0, 0.82, 0.0))
                                        annot.update()
                            except Exception:
                                pass

                        pix = page_obj.get_pixmap(dpi=140)
                        with st.container(height=440, border=False):
                            st.image(pix.tobytes("png"), use_container_width=True)

                    with tab_embed:
                        render_native_pdf(safe_name, raw_path, cur_page)
                else:
                    render_native_pdf(safe_name, raw_path, cur_page)

            except Exception as e:
                st.error(f"Error rendering PDF: {str(e)}")

        elif ext in [".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"] and os.path.exists(raw_path):
            st.markdown(f"#### {safe_name}")
            with st.container(height=440, border=False):
                st.image(raw_path, use_container_width=True)
            if st.session_state.get("active_snippet"):
                safe_snip = html.escape(st.session_state.active_snippet)
                st.markdown(
                    f'<div class="highlight-badge">{ICON_BOOKMARK} <strong>Focused Citation:</strong><br/>'
                    f'<em>"{safe_snip}"</em></div>',
                    unsafe_allow_html=True,
                )

        elif ext in [".md", ".txt"] and os.path.exists(raw_path):
            with open(raw_path, "r", encoding="utf-8", errors="ignore") as f:
                text_content = f.read()
            st.markdown(f"#### {safe_name}")
            st.text_area("Document Content", value=text_content, height=450, disabled=True)

        else:
            st.warning(f"Document **'{safe_name}'** is not available in your workspace storage. Please re-upload it.", icon=":material/warning:")


# ==========================================
# 4. Chat Feed & Query Stream (Right Pane / Full)
# ==========================================
def render_chat_interface(docs: List[str], current_target_doc: Optional[str]):
    """Render the conversational chat interface scoped strictly to the tenant."""
    if not docs:
        st.info("Upload a document above to activate your private RAG assistant.", icon=":material/info:")
        return

    chat_container = st.container(height=450, border=True)

    with chat_container:
        if not st.session_state.messages:
            st.markdown("#### Ask anything about your documents")
            st.caption("Select a starter prompt or type a question below:")
            sp1, sp2, sp3 = st.columns(3)
            with sp1:
                if st.button("Summarize document", icon=":material/summarize:", use_container_width=True, key="starter_summary"):
                    st.session_state.pending_query = "Give me a clear, structured summary of the key topics in this document."
                    st.rerun()
            with sp2:
                if st.button("Key takeaways", icon=":material/key:", use_container_width=True, key="starter_takeaways"):
                    st.session_state.pending_query = "List the most important takeaways and facts with page citations."
                    st.rerun()
            with sp3:
                if st.button("Diagrams & visuals", icon=":material/analytics:", use_container_width=True, key="starter_visuals"):
                    st.session_state.pending_query = "Explain any diagrams, charts, tables, or visual workflows present."
                    st.rerun()

        for msg_idx, message in enumerate(st.session_state.messages):
            with st.chat_message(message["role"]):
                st.markdown(message["content"])

                if message.get("citations"):
                    with st.expander(f"Source Citations ({len(message['citations'])} references)", icon=":material/description:"):
                        for cite_idx, cite in enumerate(message["citations"]):
                            c_col1, c_col2 = st.columns([3.5, 1.2])
                            with c_col1:
                                st.markdown(
                                    f"**Source {cite['source_id']} — {cite['filename']} (Page {cite['page']})** "
                                    f"| Relevance: `{cite.get('score', 0.0):.2f}`"
                                )
                                st.markdown(f"> {cite['content']}")
                            with c_col2:
                                if st.button(
                                    f"Jump to P.{cite['page']}",
                                    icon=":material/search:",
                                    key=f"btn_jump_{msg_idx}_{cite_idx}",
                                    use_container_width=True,
                                ):
                                    set_pdf_page_jump(int(cite["page"]), cite.get("filename"), cite.get("content"))
                                    st.rerun()
                            st.divider()

                if message.get("metric"):
                    st.markdown(f'<div class="metric-pill">{message["metric"]}</div>', unsafe_allow_html=True)

    # Bottom Action Toolbar
    act_c1, act_c2, act_c3, act_c4 = st.columns([1.6, 1.3, 1.1, 4.0])

    with act_c1:
        with st.popover("Upload", icon=":material/attach_file:", use_container_width=True):
            pop_slot = st.empty()
            with pop_slot.container():
                st.markdown("##### Upload Document or Image")
                pop_file = st.file_uploader(
                    "Select file",
                    type=["pdf", "png", "jpg", "jpeg", "webp", "md", "txt"],
                    key="pop_uploader_input",
                    label_visibility="collapsed",
                )
                pop_clean = st.checkbox("Replace my workspace docs", value=False, key="pop_clean_check")
                pop_start = False
                if pop_file is not None:
                    pop_start = st.button("Index Document", icon=":material/upload_file:", type="primary", use_container_width=True, key="pop_idx_btn")

            if pop_file is not None and pop_start:
                p_bytes = pop_file.getvalue()
                p_name = pop_file.name
                auth_tok = st.session_state.get("auth_token")
                t0 = time.time()
                try:
                    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                        fut = pool.submit(
                            upload_document_universal,
                            p_bytes,
                            p_name,
                            pop_clean,
                            current_user,
                            auth_tok,
                        )
                        while not fut.done():
                            pop_slot.markdown(
                                render_indexing_progress_html(
                                    filename=p_name,
                                    size_bytes=len(p_bytes),
                                    workspace_name=current_user["workspace_name"],
                                    elapsed_sec=time.time() - t0,
                                    done=False,
                                ),
                                unsafe_allow_html=True,
                            )
                            time.sleep(0.15)
                        fut.result()

                    pop_slot.markdown(
                        render_indexing_progress_html(
                            filename=p_name,
                            size_bytes=len(p_bytes),
                            workspace_name=current_user["workspace_name"],
                            elapsed_sec=time.time() - t0,
                            done=True,
                        ),
                        unsafe_allow_html=True,
                    )
                    time.sleep(0.25)
                    if pop_clean:
                        st.session_state.messages = []
                    st.session_state.selected_doc = sanitize_filename(p_name)
                    st.session_state.pdf_page = 1
                    st.session_state.active_snippet = None
                    st.rerun()
                except AuthError as ae:
                    perform_logout()
                    st.error(str(ae))
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

    with act_c2:
        if st.session_state.messages:
            report_text = generate_chat_report(st.session_state.messages, docs, total_chunks, current_user)
            st.download_button(
                "Export",
                icon=":material/download:",
                data=report_text,
                file_name=f"chat_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md",
                mime="text/markdown",
                use_container_width=True,
                key="bottom_export_btn",
            )
        else:
            st.button("Export", icon=":material/download:", disabled=True, use_container_width=True, key="bottom_export_dis")

    with act_c3:
        if st.button("Clear", icon=":material/delete_outline:", use_container_width=True, key="bottom_clear_btn", help="Clear your workspace documents and conversation"):
            try:
                delete_all_documents_universal(current_user)
                reset_workspace_view_state()
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    session_only = False
    with act_c4:
        scope_options = ["All Workspace Files", "Uploaded This Session"] + docs
        scope_val = st.selectbox(
            "Scope",
            options=scope_options,
            index=0,
            label_visibility="collapsed",
            key="bottom_scope_dropdown",
        )
        if scope_val == "All Workspace Files":
            current_target_doc = None
        elif scope_val == "Uploaded This Session":
            current_target_doc = None
            session_only = True
        else:
            current_target_doc = scope_val

    input_query = st.chat_input("Ask any question about your documents...")
    active_prompt = input_query or st.session_state.get("pending_query")

    if active_prompt:
        st.session_state.pending_query = None

        with chat_container:
            with st.chat_message("user"):
                st.markdown(active_prompt)

            with st.chat_message("assistant"):
                start_time = time.time()
                try:
                    with st.spinner("Reading your documents..."):
                        token_stream, state_box = query_rag_stream_universal(
                            question=active_prompt,
                            current_user=current_user,
                            target_doc=current_target_doc,
                            chat_history=st.session_state.messages,
                            session_only=session_only,
                        )
                        token_iter = iter(token_stream)
                        first_chunk = None
                        try:
                            first_chunk = next(token_iter)
                        except StopIteration:
                            pass

                    def combined_stream():
                        if first_chunk is not None:
                            yield first_chunk
                        for chunk in token_iter:
                            yield chunk

                    full_answer = st.write_stream(fluid_word_stream(combined_stream(), delay=0.008))
                    elapsed = time.time() - start_time
                    citations = state_box.get("citations", [])
                    effective_query = state_box.get("effective_query", active_prompt)

                    if citations:
                        with st.expander(f"Source Citations ({len(citations)} references)", icon=":material/description:"):
                            for cite_idx, cite in enumerate(citations):
                                c_col1, c_col2 = st.columns([3.5, 1.2])
                                with c_col1:
                                    st.markdown(
                                        f"**Source {cite['source_id']} — {cite['filename']} (Page {cite['page']})** "
                                        f"| Relevance: `{cite.get('score', 0.0):.2f}`"
                                    )
                                    st.markdown(f"> {cite['content']}")
                                with c_col2:
                                    if st.button(
                                        f"Jump to P.{cite['page']}",
                                        icon=":material/search:",
                                        key=f"live_jump_{cite_idx}",
                                        use_container_width=True,
                                    ):
                                        set_pdf_page_jump(int(cite["page"]), cite.get("filename"), cite.get("content"))
                                        st.rerun()
                                st.divider()

                    metric_str = f"{elapsed:.1f}s &nbsp;&middot;&nbsp; Private &nbsp;&middot;&nbsp; {len(citations)} sources"
                    if effective_query != active_prompt:
                        metric_str += f' &nbsp;&middot;&nbsp; <i>Context: "{html.escape(effective_query)}"</i>'

                    st.markdown(f'<div class="metric-pill">{metric_str}</div>', unsafe_allow_html=True)

                    st.session_state.messages.append({"role": "user", "content": active_prompt})
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": full_answer,
                        "citations": citations,
                        "metric": metric_str,
                    })

                except Exception as e:
                    st.error(f"Error generating answer: {str(e)}")


# ==========================================
# 5. Dual-Pane Layout Assembly
# ==========================================
if active_docs and st.session_state.view_mode == "Split View":
    pane_col1, pane_col2 = st.columns([45, 55], gap="medium")
    with pane_col1:
        render_document_viewer(active_docs, selected_target_doc)
    with pane_col2:
        render_chat_interface(active_docs, selected_target_doc)
elif active_docs:
    # Wrap Full Chat in a centered column so st.chat_input renders inline right below the toolbar
    _, center_chat, _ = st.columns([0.1, 0.8, 0.1])
    with center_chat:
        render_chat_interface(active_docs, selected_target_doc)
