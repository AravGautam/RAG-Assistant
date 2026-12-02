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
        position: relative !important;
        z-index: 2 !important;
    }

    [data-testid="stAppViewContainer"],
    [data-testid="stMain"],
    section.main {
        background: transparent !important;
        position: relative !important;
        z-index: 2 !important;
    }

    .home-preview-shell {
        border-radius: 16px !important;
        border: 1px solid rgba(148, 163, 184, 0.22) !important;
        background-color: color-mix(in srgb, var(--secondary-background-color, #18181b) 84%, transparent) !important;
        backdrop-filter: blur(12px) !important;
        -webkit-backdrop-filter: blur(12px) !important;
        padding: 18px 20px !important;
        box-shadow: 0 8px 32px rgba(0, 0, 0, 0.22) !important;
        min-height: 418px !important;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
    }

    /* Polish Upload Modal Dialog to match Next.js UploadDropzone */
    [data-testid="stDialog"] > div {
        align-items: center !important;
        justify-content: center !important;
    }
    [role="dialog"] {
        max-width: 580px !important;
        width: 92vw !important;
        border-radius: 16px !important;
        border: 1px solid rgba(148, 163, 184, 0.22) !important;
        box-shadow: 0 20px 50px rgba(0, 0, 0, 0.45) !important;
    }
    [role="dialog"] [data-testid="stFileUploaderDropzone"] {
        border: 2px dashed rgba(148, 163, 184, 0.34) !important;
        border-radius: 12px !important;
        padding: 26px 18px !important;
        background-color: color-mix(in srgb, var(--background-color, #09090b) 65%, transparent) !important;
        transition: border-color 0.15s ease, background-color 0.15s ease !important;
    }
    [role="dialog"] [data-testid="stFileUploaderDropzone"]:hover {
        border-color: rgba(148, 163, 184, 0.6) !important;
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

    /* Vertically & horizontally center the home screen & auth hero rows */
    [data-testid="stHorizontalBlock"]:has(#home-center-left) {
        align-items: center !important;
        min-height: calc(100vh - 150px) !important;
        max-width: 1220px !important;
        margin: 0 auto !important;
    }
    [data-testid="stVerticalBlock"]:has(#auth-center-anchor) [data-testid="stHorizontalBlock"] {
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

    /* ==========================================
       Crisp Loading Screen (No Stale Element Fade)
       ========================================== */
    [data-stale="true"],
    .stale-element,
    [data-testid="stAppViewBlockContainer"] [data-stale="true"],
    [data-testid="stVerticalBlock"] [data-stale="true"] {
        opacity: 1 !important;
        filter: none !important;
        transition: none !important;
    }

    [data-testid="stStatusWidget"] {
        display: none !important;
    }

    div[data-testid="stElementContainer"]:has(iframe[height="1"]),
    div[data-testid="element-container"]:has(iframe[height="1"]),
    div[data-testid="stElementContainer"]:has(iframe[height="0"]),
    div[data-testid="element-container"]:has(iframe[height="0"]) {
        position: fixed !important;
        left: -9999px !important;
        top: -9999px !important;
        width: 1px !important;
        height: 1px !important;
        opacity: 0 !important;
        pointer-events: none !important;
        overflow: hidden !important;
        margin: 0 !important;
        padding: 0 !important;
    }

    @keyframes rag-loader-fade-in {
        0% { opacity: 0; }
        100% { opacity: 1; }
    }

    /* Full-screen loading backdrop during blocking reruns (hidden during upload dialog & chat streaming) */
    .stApp[data-test-script-state="running"]:not(:has([role="dialog"])):not(:has(#rag-streaming-active))::before {
        content: "";
        position: fixed;
        inset: 0;
        z-index: 9998;
        background-color: color-mix(in srgb, var(--background-color, #09090b) 84%, transparent);
        backdrop-filter: blur(8px);
        -webkit-backdrop-filter: blur(8px);
        opacity: 0;
        animation: rag-loader-fade-in 180ms ease-out 120ms forwards;
        pointer-events: all;
    }

    .stApp[data-test-script-state="running"]:not(:has([role="dialog"])):not(:has(#rag-streaming-active))::after {
        content: "";
        position: fixed;
        top: 50%;
        left: 50%;
        width: 44px;
        height: 44px;
        margin-top: -22px;
        margin-left: -22px;
        z-index: 9999;
        border-radius: 9999px;
        border: 3px solid rgba(148, 163, 184, 0.25);
        border-top-color: var(--text-color, #f4f4f5);
        opacity: 0;
        animation:
            rag-loader-fade-in 180ms ease-out 120ms forwards,
            rag-spin 0.75s linear infinite;
        pointer-events: none;
    }

    .rag-boot-screen {
        position: fixed;
        inset: 0;
        z-index: 9997;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        gap: 14px;
        background-color: var(--background-color, #09090b);
        color: var(--text-color, #f4f4f5);
    }
    .rag-boot-ring {
        width: 44px;
        height: 44px;
        border-radius: 9999px;
        border: 3px solid rgba(148, 163, 184, 0.24);
        border-top-color: var(--text-color, #f4f4f5);
        animation: rag-spin 0.75s linear infinite;
    }
    .rag-boot-title {
        font-size: 0.95rem;
        font-weight: 600;
        letter-spacing: -0.01em;
    }
    .rag-boot-sub {
        font-size: 0.78rem;
        opacity: 0.65;
    }
</style>
""", unsafe_allow_html=True)


def render_boot_loading_screen(slot: Any, title: str = "Loading PDF Assistant...", subtitle: str = "Connecting to your private workspace") -> None:
    """Display a full-screen theme-adaptive loading screen instead of stale faded UI."""
    slot.markdown(
        f"""
        <div class="rag-boot-screen">
            <div class="rag-boot-ring"></div>
            <div class="rag-boot-title">{html.escape(title)}</div>
            <div class="rag-boot-sub">{html.escape(subtitle)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


_boot_loader_slot = st.empty()
render_boot_loading_screen(_boot_loader_slot, "Starting workspace...", "Checking backend connection")


# ==========================================
# Hybrid Architecture: FastAPI & In-Process Fallback
# ==========================================
settings = get_settings()
API_BASE_URL = f"http://localhost:{settings.port}"


def check_fastapi_backend() -> bool:
    """Check if the local FastAPI server is reachable (without timing out on cold ML model load)."""
    try:
        res = requests.get(f"{API_BASE_URL}/", timeout=2.5)
        if res.status_code == 200:
            return True
    except Exception:
        pass
    try:
        res = requests.get(f"{API_BASE_URL}/health", timeout=8.0)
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
AUTH_COOKIE_NAME = "rag_auth_jwt"
AUTH_COOKIE_MAX_AGE = 60 * 60 * 24  # 24 hours


def _read_auth_cookie() -> Optional[str]:
    """Read persisted JWT cookie from the incoming Streamlit browser context."""
    try:
        cookies = getattr(getattr(st, "context", None), "cookies", None)
        if cookies:
            val = cookies.get(AUTH_COOKIE_NAME)
            if val and str(val).strip():
                return str(val).strip()
    except Exception:
        pass
    return None


def sync_auth_cookie_if_needed() -> None:
    """Persist or clear the JWT cookie in the browser so F5/Cmd+R keeps the user signed in."""
    action = st.session_state.pop("_pending_cookie_action", None)
    if not action:
        return

    mode, token_val = action
    if mode == "set" and token_val:
        safe_tok = urllib.parse.quote(str(token_val), safe="")
        cookie_expr = f"{AUTH_COOKIE_NAME}={safe_tok}; Path=/; Max-Age={AUTH_COOKIE_MAX_AGE}; SameSite=Lax"
    else:
        cookie_expr = f"{AUTH_COOKIE_NAME}=; Path=/; Max-Age=0; SameSite=Lax"

    js_cookie = json.dumps(cookie_expr)
    components.html(
        f"""
        <script>
        (function() {{
            var c = {js_cookie};
            try {{ window.parent.document.cookie = c; }} catch (e) {{}}
            try {{ document.cookie = c; }} catch (e) {{}}
        }})();
        </script>
        """,
        height=1,
    )


def _sync_view_query_params() -> None:
    """Persist non-sensitive workspace view state (doc, page, mode) in URL query params."""
    try:
        doc = st.session_state.get("selected_doc")
        page = int(st.session_state.get("pdf_page", 1) or 1)
        view_mode = st.session_state.get("view_mode", "Split View")
        if doc:
            st.query_params["doc"] = str(doc)
            st.query_params["page"] = str(max(1, page))
        elif "doc" in st.query_params:
            del st.query_params["doc"]
            if "page" in st.query_params:
                del st.query_params["page"]
        st.query_params["view"] = "chat" if view_mode == "Full Chat" else "split"
    except Exception:
        pass


def init_session_state() -> None:
    qp_doc = None
    qp_page = 1
    qp_view = "Split View"
    try:
        qp_doc = st.query_params.get("doc") or None
        raw_page = st.query_params.get("page")
        if raw_page:
            qp_page = max(1, int(raw_page))
        if st.query_params.get("view") == "chat":
            qp_view = "Full Chat"
    except Exception:
        pass

    defaults: Dict[str, Any] = {
        "auth_token": None,
        "current_user": None,
        "messages": [],
        "show_uploader": False,
        "pending_query": None,
        "view_mode": qp_view,
        "pdf_page": qp_page,
        "active_snippet": None,
        "selected_doc": qp_doc,
        "session_docs": [],
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


init_session_state()


def reset_workspace_view_state(clear_query_params: bool = False) -> None:
    st.session_state.messages = []
    st.session_state.show_uploader = False
    st.session_state.pending_query = None
    st.session_state.pdf_page = 1
    st.session_state.active_snippet = None
    st.session_state.selected_doc = None
    st.session_state.session_docs = []
    if clear_query_params:
        try:
            st.query_params.clear()
        except Exception:
            pass


def auth_headers() -> Dict[str, str]:
    token = st.session_state.get("auth_token")
    return {"Authorization": f"Bearer {token}"} if token else {}


def _apply_auth_payload(payload: Dict[str, Any]) -> None:
    st.session_state.auth_token = payload["access_token"]
    st.session_state.current_user = payload["user"]
    st.session_state._pending_cookie_action = ("set", payload["access_token"])
    reset_workspace_view_state(clear_query_params=True)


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
    st.session_state._pending_cookie_action = ("clear", "")
    reset_workspace_view_state(clear_query_params=True)


def verify_active_session() -> bool:
    """Validate that the cached or cookie-restored JWT & MongoDB session are still active."""
    token = st.session_state.get("auth_token")
    restored_from_cookie = False
    if not token:
        cookie_token = _read_auth_cookie()
        if cookie_token:
            token = urllib.parse.unquote(cookie_token)
            st.session_state.auth_token = token
            restored_from_cookie = True

    if not token:
        return False

    try:
        if HAS_FASTAPI_SERVER:
            res = requests.get(f"{API_BASE_URL}/api/v1/auth/me", headers=auth_headers(), timeout=5)
            if res.status_code == 200:
                st.session_state.current_user = res.json()
                return True
            if res.status_code in (401, 403):
                st.session_state.auth_token = None
                st.session_state.current_user = None
                st.session_state._pending_cookie_action = ("clear", "")
                reset_workspace_view_state(clear_query_params=True)
                return False
            return bool(st.session_state.get("current_user"))
        else:
            verified = get_auth_service().verify_token(token)
            st.session_state.current_user = verified.model_dump()
            return True
    except Exception:
        if restored_from_cookie:
            st.session_state.auth_token = None
            st.session_state.current_user = None
            st.session_state._pending_cookie_action = ("clear", "")
        else:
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
render_boot_loading_screen(_boot_loader_slot, "Verifying session...", "Securing your tenant workspace")
if not verify_active_session():
    _boot_loader_slot.empty()
    sync_auth_cookie_if_needed()
    components.html(
        "<script>try{if(window.parent.__ragSnakeCleanup)window.parent.__ragSnakeCleanup();}catch(e){}</script>",
        height=1,
    )
    render_auth_page()
    st.stop()

sync_auth_cookie_if_needed()


# ==========================================
# Authenticated Tenant Workspace Context
# ==========================================
current_user: Dict[str, Any] = st.session_state.current_user
tenant_id: str = current_user["tenant_id"]

render_boot_loading_screen(_boot_loader_slot, "Loading workspace...", "Fetching your indexed documents")
active_docs, total_chunks = get_tenant_active_documents(current_user)
_boot_loader_slot.empty()
st.session_state.session_docs = active_docs
if active_docs and (not st.session_state.selected_doc or st.session_state.selected_doc not in active_docs):
    st.session_state.selected_doc = active_docs[0]
elif not active_docs:
    st.session_state.selected_doc = None
_sync_view_query_params()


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
    _sync_view_query_params()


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
        if view_choice != st.session_state.view_mode:
            st.session_state.view_mode = view_choice
            _sync_view_query_params()
            st.rerun()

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


@st.dialog("Upload Document", width="small")
def open_upload_dialog() -> None:
    """Modal dialog for uploading and indexing a document with live progress animation."""
    upload_slot = st.empty()
    ws_name = html.escape(current_user.get("workspace_name") or "Workspace")
    with upload_slot.container():
        st.markdown(
            f"<div style='font-size:0.82rem; opacity:0.68; margin-top:-6px; margin-bottom:14px;'>"
            f"Add a PDF, image, Markdown, or text file to <strong>{ws_name}</strong> to ask questions with page references."
            f"</div>",
            unsafe_allow_html=True,
        )

        uploaded_file = st.file_uploader(
            "Choose file",
            type=["pdf", "png", "jpg", "jpeg", "webp", "md", "txt"],
            label_visibility="collapsed",
            key="dialog_session_uploader",
        )

        if not active_docs:
            st.markdown(
                f"""
                <div style="display:grid; grid-template-columns:repeat(3,1fr); gap:8px; margin-top:10px; margin-bottom:12px;">
                    <div style="display:flex; align-items:center; gap:6px; border:1px solid rgba(148,163,184,0.2); border-radius:8px; padding:8px 10px; font-size:0.72rem; opacity:0.78; background:rgba(148,163,184,0.04);">
                        {ICON_LOCK} <span>Private to account</span>
                    </div>
                    <div style="display:flex; align-items:center; gap:6px; border:1px solid rgba(148,163,184,0.2); border-radius:8px; padding:8px 10px; font-size:0.72rem; opacity:0.78; background:rgba(148,163,184,0.04);">
                        {ICON_LAYERS} <span>Reads text &amp; visuals</span>
                    </div>
                    <div style="display:flex; align-items:center; gap:6px; border:1px solid rgba(148,163,184,0.2); border-radius:8px; padding:8px 10px; font-size:0.72rem; opacity:0.78; background:rgba(148,163,184,0.04);">
                        {ICON_SEARCH} <span>Instant page jump</span>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        start_indexing = False
        replace_chk = False
        if uploaded_file is not None:
            if active_docs:
                replace_chk = st.checkbox("Replace my existing files", value=False, key="dialog_replace_chk")
            start_indexing = st.button(
                "Upload & Continue  →",
                icon=":material/upload_file:",
                type="primary",
                use_container_width=True,
                key="dialog_start_chat_btn",
            )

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

def render_streamlit_background_snake(enabled: bool) -> None:
    """Mount or tear down the full-viewport Background Snake + dot grid matching Next.js."""
    if not enabled:
        components.html(
            "<script>try{if(window.parent.__ragSnakeCleanup)window.parent.__ragSnakeCleanup();}catch(e){}</script>",
            height=1,
        )
        return

    components.html(
        """
        <script>
        (function() {
            var w = window.parent;
            var doc = w.document;
            if (!doc || !doc.body) return;

            if (w.__ragSnakeMounted && doc.getElementById("st-bg-snake-root")) {
                return;
            }
            if (w.__ragSnakeCleanup) {
                try { w.__ragSnakeCleanup(); } catch (e) {}
            }

            var CELL = 24;
            var TICK_MS = 105;
            var INIT_LEN = 7;
            var MAX_AUTO_LEN = 15;
            var IDLE_MS = 30000;
            var BEST_KEY = "rag_snake_best_score";
            var OPP = { UP: "DOWN", DOWN: "UP", LEFT: "RIGHT", RIGHT: "LEFT" };

            var root = doc.createElement("div");
            root.id = "st-bg-snake-root";
            root.style.cssText = "position:fixed;inset:0;z-index:1;pointer-events:none;overflow:hidden;";

            var canvas = doc.createElement("canvas");
            canvas.style.cssText = "display:block;width:100%;height:100%;";
            root.appendChild(canvas);

            var hud = doc.createElement("div");
            hud.style.cssText = [
                "position:fixed",
                "bottom:14px",
                "right:16px",
                "z-index:30",
                "pointer-events:auto",
                "display:flex",
                "align-items:center",
                "gap:8px",
                "padding:6px 12px",
                "border-radius:9999px",
                "font-family:ui-sans-serif,system-ui,-apple-system,sans-serif",
                "font-size:11px",
                "backdrop-filter:blur(10px)",
                "-webkit-backdrop-filter:blur(10px)"
            ].join(";");
            root.appendChild(hud);

            var appHost = doc.querySelector('[data-testid="stApp"]') || doc.body;
            appHost.insertBefore(root, appHost.firstChild);

            var best = 0;
            try {
                var sv = Number(w.localStorage.getItem(BEST_KEY) || "0");
                if (isFinite(sv) && sv > 0) best = sv;
            } catch (e) {}

            var score = 0;
            var manual = false;
            var lastManualAt = 0;
            var crashFlash = 0;
            var cols = 48, rows = 28, width = 1200, height = 700;
            var dir = "RIGHT", nextDir = "RIGHT";
            var snake = [];
            var foods = [];

            function isDarkTheme() {
                try {
                    var bg = w.getComputedStyle(appHost).backgroundColor || "";
                    var m = bg.match(/\\d+/g);
                    if (m && m.length >= 3) {
                        var lum = (0.299 * +m[0] + 0.587 * +m[1] + 0.114 * +m[2]);
                        return lum < 128;
                    }
                } catch (e) {}
                return true;
            }

            function buildSnake() {
                var sy = Math.max(2, Math.floor(rows * 0.22));
                var sx = Math.max(INIT_LEN, Math.floor(cols * 0.25));
                var arr = [];
                for (var i = 0; i < INIT_LEN; i++) {
                    arr.push({ x: (sx - i + cols) % cols, y: sy });
                }
                return arr;
            }

            function spawnFood() {
                var taken = {};
                snake.forEach(function(p) { taken[p.x + "," + p.y] = 1; });
                foods.forEach(function(p) { taken[p.x + "," + p.y] = 1; });
                for (var a = 0; a < 60; a++) {
                    var x = Math.floor(Math.random() * Math.max(4, cols));
                    var y = Math.floor(Math.random() * Math.max(4, rows));
                    if (!taken[x + "," + y]) return { x: x, y: y };
                }
                return { x: Math.floor(cols / 2), y: Math.floor(rows / 2) };
            }

            function ensureFoods() {
                while (foods.length < 4) {
                    var pos = spawnFood();
                    var hasGolden = foods.some(function(f) { return f.golden; });
                    foods.push({ x: pos.x, y: pos.y, golden: !hasGolden && Math.random() < 0.25 });
                }
            }

            function updateHud() {
                var dark = isDarkTheme();
                hud.style.border = dark ? "1px solid rgba(63,63,70,0.9)" : "1px solid rgba(203,213,225,0.9)";
                hud.style.background = dark ? "rgba(24,24,27,0.82)" : "rgba(255,255,255,0.88)";
                hud.style.color = dark ? "#d4d4d8" : "#475569";

                var modeBtnBg = dark ? "#27272a" : "#f1f5f9";
                var modeBtnColor = dark ? "#e4e4e7" : "#334155";
                var modeBtnBorder = dark ? "rgba(63,63,70,0.9)" : "rgba(203,213,225,0.9)";

                hud.innerHTML =
                    '<span style="display:inline-flex;align-items:center;gap:5px;font-weight:600;">' +
                    '<span style="width:7px;height:7px;border-radius:9999px;background:#10b981;display:inline-block;"></span>' +
                    (manual ? "Manual" : "Auto") + '</span>' +
                    '<span style="opacity:0.35;">·</span>' +
                    '<span>Score <strong style="font-family:ui-monospace,monospace;color:#10b981;">' + score + '</strong></span>' +
                    '<span>Best <strong style="font-family:ui-monospace,monospace;color:#f59e0b;">' + best + '</strong></span>' +
                    '<span style="opacity:0.6;">· Arrows / WASD</span>' +
                    '<button id="st-snake-mode-btn" type="button" style="cursor:pointer;border:1px solid ' + modeBtnBorder + ';background:' + modeBtnBg + ';color:' + modeBtnColor + ';border-radius:6px;padding:2px 7px;font-size:10px;font-weight:600;">' + (manual ? "Auto" : "Steer") + '</button>' +
                    '<button id="st-snake-reset-btn" type="button" title="Reset" style="cursor:pointer;border:none;background:transparent;color:' + modeBtnColor + ';padding:0 3px;font-size:12px;">&#8635;</button>';

                var mb = doc.getElementById("st-snake-mode-btn");
                if (mb) {
                    mb.onclick = function() {
                        manual = !manual;
                        if (manual) {
                            lastManualAt = Date.now();
                        } else {
                            score = 0;
                            if (snake.length > INIT_LEN) snake = snake.slice(0, INIT_LEN);
                        }
                        updateHud();
                    };
                }
                var rb = doc.getElementById("st-snake-reset-btn");
                if (rb) {
                    rb.onclick = function() {
                        snake = buildSnake();
                        dir = "RIGHT"; nextDir = "RIGHT";
                        foods = []; score = 0;
                        ensureFoods();
                        updateHud();
                        draw();
                    };
                }
            }

            function draw() {
                var ctx = canvas.getContext("2d");
                if (!ctx) return;
                var dark = isDarkTheme();
                ctx.clearRect(0, 0, width, height);

                // Subtle ambient dot grid matching Next.js
                ctx.fillStyle = dark ? "rgba(161,161,170,0.12)" : "rgba(100,116,139,0.14)";
                for (var gx = 0; gx < cols; gx++) {
                    for (var gy = 0; gy < rows; gy++) {
                        ctx.fillRect(gx * CELL + CELL / 2 - 0.75, gy * CELL + CELL / 2 - 0.75, 1.5, 1.5);
                    }
                }

                // Food orbs
                foods.forEach(function(f) {
                    var cx = f.x * CELL + CELL / 2;
                    var cy = f.y * CELL + CELL / 2;
                    ctx.save();
                    if (f.golden) {
                        ctx.fillStyle = dark ? "rgba(251,191,36,0.85)" : "rgba(217,119,6,0.85)";
                        ctx.shadowColor = "rgba(245,158,11,0.7)";
                        ctx.shadowBlur = 14;
                        ctx.beginPath();
                        ctx.arc(cx, cy, CELL * 0.30, 0, Math.PI * 2);
                        ctx.fill();
                    } else {
                        ctx.fillStyle = dark ? "rgba(52,211,153,0.80)" : "rgba(16,185,129,0.82)";
                        ctx.shadowColor = "rgba(16,185,129,0.65)";
                        ctx.shadowBlur = 12;
                        ctx.beginPath();
                        ctx.arc(cx, cy, CELL * 0.27, 0, Math.PI * 2);
                        ctx.fill();
                    }
                    ctx.restore();
                });

                // Snake
                var crashing = crashFlash > 0;
                snake.forEach(function(seg, idx) {
                    var x = seg.x * CELL + 3;
                    var y = seg.y * CELL + 3;
                    var s = CELL - 6;
                    if (crashing) {
                        ctx.fillStyle = "rgba(239,68,68,0.72)";
                    } else if (idx === 0) {
                        ctx.fillStyle = dark ? "rgba(244,244,245,0.86)" : "rgba(15,23,42,0.82)";
                    } else {
                        var alpha = Math.max(0.24, 0.72 - idx * 0.022);
                        ctx.fillStyle = dark ? "rgba(16,185,129," + alpha + ")" : "rgba(5,150,105," + alpha + ")";
                    }
                    ctx.beginPath();
                    if (ctx.roundRect) {
                        ctx.roundRect(x, y, s, s, idx === 0 ? 7 : 5);
                    } else {
                        ctx.rect(x, y, s, s);
                    }
                    ctx.fill();

                    if (idx === 0) {
                        ctx.fillStyle = dark ? "#09090b" : "#ffffff";
                        var r = 1.9;
                        var e1, e2;
                        if (dir === "RIGHT") { e1 = { x: x + s * 0.72, y: y + s * 0.28 }; e2 = { x: x + s * 0.72, y: y + s * 0.72 }; }
                        else if (dir === "LEFT") { e1 = { x: x + s * 0.28, y: y + s * 0.28 }; e2 = { x: x + s * 0.28, y: y + s * 0.72 }; }
                        else if (dir === "UP") { e1 = { x: x + s * 0.28, y: y + s * 0.28 }; e2 = { x: x + s * 0.72, y: y + s * 0.28 }; }
                        else { e1 = { x: x + s * 0.28, y: y + s * 0.72 }; e2 = { x: x + s * 0.72, y: y + s * 0.72 }; }
                        ctx.beginPath(); ctx.arc(e1.x, e1.y, r, 0, Math.PI * 2);
                        ctx.arc(e2.x, e2.y, r, 0, Math.PI * 2); ctx.fill();
                    }
                });
            }

            function resize() {
                width = Math.max(320, w.innerWidth || 1200);
                height = Math.max(320, w.innerHeight || 700);
                cols = Math.max(12, Math.floor(width / CELL));
                rows = Math.max(10, Math.floor(height / CELL));
                var dpr = Math.min(w.devicePixelRatio || 1, 2);
                canvas.width = Math.floor(width * dpr);
                canvas.height = Math.floor(height * dpr);
                var ctx = canvas.getContext("2d");
                if (ctx) ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
                if (snake.length === 0) snake = buildSnake();
                else snake = snake.map(function(p) { return { x: ((p.x % cols) + cols) % cols, y: ((p.y % rows) + rows) % rows }; });
                foods = foods.map(function(f) { return { x: ((f.x % cols) + cols) % cols, y: ((f.y % rows) + rows) % rows, golden: f.golden }; });
                ensureFoods();
                draw();
            }

            function chooseAutoDir() {
                var head = snake[0];
                var target = foods[0];
                var dirs = ["UP", "DOWN", "LEFT", "RIGHT"];
                var valid = dirs.filter(function(d) { return OPP[dir] !== d; });
                var body = {};
                for (var i = 0; i < snake.length - 1; i++) body[snake[i].x + "," + snake[i].y] = 1;

                function step(d) {
                    return {
                        x: (head.x + (d === "RIGHT" ? 1 : d === "LEFT" ? -1 : 0) + cols) % cols,
                        y: (head.y + (d === "DOWN" ? 1 : d === "UP" ? -1 : 0) + rows) % rows
                    };
                }
                var safe = valid.filter(function(d) { var p = step(d); return !body[p.x + "," + p.y]; });
                var pool = safe.length ? safe : valid;
                if (!target) return pool[0];
                var bestD = pool[0], bestDist = 1e9;
                pool.forEach(function(d) {
                    var p = step(d);
                    var dx = Math.min(Math.abs(p.x - target.x), cols - Math.abs(p.x - target.x));
                    var dy = Math.min(Math.abs(p.y - target.y), rows - Math.abs(p.y - target.y));
                    var dist = dx + dy - (d === dir ? 0.15 : 0);
                    if (dist < bestDist) { bestDist = dist; bestD = d; }
                });
                return bestD;
            }

            function onKeyDown(e) {
                var t = e.target;
                if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.isContentEditable)) return;
                var k = (e.key || "").toLowerCase();
                var nd = null;
                if (k === "arrowup" || k === "w") nd = "UP";
                else if (k === "arrowdown" || k === "s") nd = "DOWN";
                else if (k === "arrowleft" || k === "a") nd = "LEFT";
                else if (k === "arrowright" || k === "d") nd = "RIGHT";
                if (!nd) return;
                e.preventDefault();
                lastManualAt = Date.now();
                if (!manual) {
                    manual = true;
                    score = 0;
                    updateHud();
                }
                if (OPP[dir] !== nd) nextDir = nd;
            }

            resize();
            updateHud();
            w.addEventListener("resize", resize);
            w.addEventListener("keydown", onKeyDown);

            var timer = w.setInterval(function() {
                ensureFoods();
                if (manual && lastManualAt > 0 && Date.now() - lastManualAt >= IDLE_MS) {
                    manual = false;
                    score = 0;
                    if (snake.length > INIT_LEN) snake = snake.slice(0, INIT_LEN);
                    updateHud();
                }
                if (crashFlash > 0) { crashFlash -= 1; draw(); return; }
                if (!manual) nextDir = chooseAutoDir();
                dir = nextDir;
                var h = snake[0];
                var nh = {
                    x: (h.x + (dir === "RIGHT" ? 1 : dir === "LEFT" ? -1 : 0) + cols) % cols,
                    y: (h.y + (dir === "DOWN" ? 1 : dir === "UP" ? -1 : 0) + rows) % rows
                };
                var eIdx = -1;
                for (var i = 0; i < foods.length; i++) {
                    if (foods[i].x === nh.x && foods[i].y === nh.y) { eIdx = i; break; }
                }
                var checkLen = eIdx >= 0 ? snake.length : snake.length - 1;
                var hit = false;
                for (var j = 0; j < checkLen; j++) {
                    if (snake[j].x === nh.x && snake[j].y === nh.y) { hit = true; break; }
                }
                if (hit) {
                    crashFlash = 4;
                    if (manual && score > best) {
                        best = score;
                        try { w.localStorage.setItem(BEST_KEY, String(best)); } catch (ex) {}
                    }
                    score = 0;
                    snake = buildSnake();
                    dir = "RIGHT"; nextDir = "RIGHT";
                    updateHud();
                    draw();
                    return;
                }
                var nextS = [nh].concat(snake);
                if (eIdx >= 0) {
                    var eaten = foods.splice(eIdx, 1)[0];
                    if (manual) {
                        score += eaten.golden ? 30 : 10;
                        if (score > best) {
                            best = score;
                            try { w.localStorage.setItem(BEST_KEY, String(best)); } catch (ex) {}
                        }
                        updateHud();
                    } else if (nextS.length > MAX_AUTO_LEN) {
                        nextS = nextS.slice(0, INIT_LEN);
                    }
                    ensureFoods();
                } else {
                    nextS.pop();
                }
                snake = nextS;
                draw();
            }, TICK_MS);

            w.__ragSnakeMounted = true;
            w.__ragSnakeCleanup = function() {
                w.clearInterval(timer);
                w.removeEventListener("resize", resize);
                w.removeEventListener("keydown", onKeyDown);
                var el = doc.getElementById("st-bg-snake-root");
                if (el && el.parentNode) el.parentNode.removeChild(el);
                w.__ragSnakeMounted = false;
            };
        })();
        </script>
        """,
        height=1,
    )


if active_docs:
    render_streamlit_background_snake(enabled=False)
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
    render_streamlit_background_snake(enabled=True)
    home_left, home_right = st.columns([1.08, 1.08], gap="large")

    with home_left:
        st.markdown(
            f"<div id='home-center-left'></div>"
            f"<div style='font-size:0.75rem; font-weight:600; text-transform:uppercase; letter-spacing:0.1em; opacity:0.55;'>WELCOME, {safe_user.upper()}</div>"
            f"<h1 style='margin:12px 0 16px 0; font-size:clamp(2.45rem, 3.8vw, 3.2rem); font-weight:800; letter-spacing:-0.035em; line-height:1.06;'>Understand any document in seconds.</h1>"
            f"<p style='font-size:1.02rem; opacity:0.74; line-height:1.65; margin-bottom:26px; max-width:520px;'>"
            f"Drop in a PDF, diagram, image, or note. Summarize long files, ask follow-up questions, "
            f"and jump straight to the exact page behind every answer."
            f"</p>",
            unsafe_allow_html=True,
        )

        cta_col, _ = st.columns([1.05, 1.45])
        with cta_col:
            if st.button(
                "Upload & Summarize  →",
                icon=":material/upload_file:",
                type="primary",
                use_container_width=True,
                key="home_open_upload_btn",
            ):
                open_upload_dialog()

        st.markdown(
            """
            <div style="display:grid; grid-template-columns:repeat(3,1fr); gap:18px; margin-top:34px; padding-top:22px; border-top:1px solid rgba(148,163,184,0.2);">
                <div>
                    <div style="font-family:ui-monospace,monospace; font-size:0.75rem; opacity:0.5;">01</div>
                    <div style="font-size:0.84rem; font-weight:600; margin-top:4px;">Upload a file</div>
                    <div style="font-size:0.76rem; opacity:0.62; margin-top:2px;">PDF, image, Markdown, or text</div>
                </div>
                <div>
                    <div style="font-family:ui-monospace,monospace; font-size:0.75rem; opacity:0.5;">02</div>
                    <div style="font-size:0.84rem; font-weight:600; margin-top:4px;">Ask or summarize</div>
                    <div style="font-size:0.76rem; opacity:0.62; margin-top:2px;">Reads both text and visuals</div>
                </div>
                <div>
                    <div style="font-family:ui-monospace,monospace; font-size:0.75rem; opacity:0.5;">03</div>
                    <div style="font-size:0.84rem; font-weight:600; margin-top:4px;">Verify on page</div>
                    <div style="font-size:0.76rem; opacity:0.62; margin-top:2px;">Click references to jump</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with home_right:
        st.markdown(
            f"""
            <div class="home-preview-shell">
                <div>
                    <div style="display:flex; align-items:center; justify-content:space-between; padding-bottom:13px; border-bottom:1px solid rgba(148,163,184,0.16); font-size:0.78rem;">
                        <span style="display:inline-flex; align-items:center; gap:6px; font-weight:600; opacity:0.85;">{ICON_FILE} Workspace Preview</span>
                        <span style="display:inline-flex; align-items:center; gap:5px; color:#10B981; font-weight:600;">{ICON_LOCK} Private</span>
                    </div>
                    <div style="display:grid; grid-template-columns:5fr 7fr; gap:14px; margin-top:16px;">
                        <div style="border:1px solid rgba(148,163,184,0.2); border-radius:12px; padding:14px; min-height:310px; display:flex; flex-direction:column; justify-content:space-between; background:color-mix(in srgb, var(--background-color, #09090b) 72%, transparent);">
                            <div>
                                <div style="display:flex; justify-content:space-between; font-size:0.7rem; opacity:0.55; margin-bottom:14px;">
                                    <span>report.pdf</span><span>Page 3</span>
                                </div>
                                <div style="height:8px; width:75%; border-radius:4px; background:rgba(148,163,184,0.24); margin-bottom:10px;"></div>
                                <div style="height:8px; width:100%; border-radius:4px; background:rgba(148,163,184,0.20); margin-bottom:14px;"></div>
                                <div style="border-left:2px solid #F59E0B; background:rgba(245,158,11,0.14); padding:10px 11px; border-radius:6px; margin-bottom:14px;">
                                    <div style="font-size:0.7rem; font-weight:600; color:#F59E0B;">{ICON_BOOKMARK} Highlighted source</div>
                                    <div style="height:6px; width:85%; border-radius:4px; background:rgba(245,158,11,0.32); margin-top:7px;"></div>
                                </div>
                                <div style="height:8px; width:82%; border-radius:4px; background:rgba(148,163,184,0.20);"></div>
                            </div>
                            <div style="height:76px; margin-top:14px; border:1px dashed rgba(148,163,184,0.28); border-radius:10px; display:flex; align-items:center; justify-content:center; font-size:0.72rem; opacity:0.55;">
                                {ICON_LAYERS} &nbsp;Diagram
                            </div>
                        </div>
                        <div style="border:1px solid rgba(148,163,184,0.2); border-radius:12px; padding:14px; min-height:310px; background:color-mix(in srgb, var(--background-color, #09090b) 72%, transparent); display:flex; flex-direction:column; justify-content:space-between;">
                            <div>
                                <div style="margin-left:auto; width:84%; background:var(--text-color, #f4f4f5); color:var(--background-color, #09090b); border-radius:10px; padding:10px 12px; font-size:0.75rem; font-weight:500; margin-bottom:12px;">
                                    Summarize the system architecture on page 3.
                                </div>
                                <div style="border:1px solid rgba(148,163,184,0.2); border-radius:10px; padding:12px 13px; font-size:0.74rem; line-height:1.55; opacity:0.92; background:color-mix(in srgb, var(--secondary-background-color, #18181b) 78%, transparent);">
                                    The document outlines a modular workflow that reads both written sections and embedded diagrams, returning answers with direct page links.
                                    <div style="display:flex; justify-content:space-between; align-items:center; margin-top:12px; padding-top:9px; border-top:1px solid rgba(148,163,184,0.16); font-size:0.69rem; opacity:0.75;">
                                        <span>Source 1 &middot; report.pdf</span>
                                        <span style="border:1px solid rgba(148,163,184,0.3); border-radius:5px; padding:2px 6px;">{ICON_SEARCH} P.3</span>
                                    </div>
                                </div>
                            </div>
                            <div style="margin-top:14px; border:1px solid rgba(148,163,184,0.2); border-radius:9px; padding:9px 11px; font-size:0.72rem; opacity:0.52; background:color-mix(in srgb, var(--secondary-background-color, #18181b) 78%, transparent);">
                                Ask a follow-up question...
                            </div>
                        </div>
                    </div>
                </div>
                <div style="display:flex; justify-content:space-between; font-size:0.72rem; opacity:0.58; margin-top:16px; padding:0 2px;">
                    <span>Supports PDF, PNG, JPG, WEBP, Markdown &amp; TXT</span>
                    <span>One-click report export</span>
                </div>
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
                _sync_view_query_params()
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
                stream_marker = st.empty()
                stream_marker.markdown('<div id="rag-streaming-active" style="display:none;"></div>', unsafe_allow_html=True)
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
                    stream_marker.empty()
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
                    stream_marker.empty()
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
