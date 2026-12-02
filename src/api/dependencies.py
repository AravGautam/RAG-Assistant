"""
FastAPI dependency injection providers including JWT + MongoDB tenant authentication.
"""
from typing import Any, Dict, Optional
from fastapi import Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src.auth.admin_service import AdminAuthService, AdminSessionError, get_admin_auth_service
from src.auth.mongo_store import MongoTenantStore, get_mongo_store
from src.auth.service import (
    AccountSuspendedError,
    AuthService,
    AuthenticatedUser,
    DatabaseUnavailableError,
    SessionExpiredError,
    get_auth_service,
)
from src.config.settings import Settings, get_settings
from src.embeddings.embedder import Embedder
from src.generation.llm import GeminiLLM
from src.pipeline.rag_pipeline import RAGPipeline
from src.vectorstore.base import BaseVectorStore
from src.vectorstore.client import ChromaVectorStore
from src.vectorstore.qdrant_client import QdrantVectorStore

# Module-level singletons
_VECTOR_STORE: Optional[BaseVectorStore] = None
_PIPELINE: Optional[RAGPipeline] = None

bearer_scheme = HTTPBearer(auto_error=False)


def get_app_settings() -> Settings:
    """Dependency returning application settings."""
    return get_settings()


def get_embedder(settings: Settings = Depends(get_app_settings)) -> Embedder:
    """Dependency returning the shared Embedder instance (Gemini API or local Hugging Face)."""
    use_qdrant = (settings.vector_store_backend or "auto").strip().lower() == "qdrant" or bool(
        (settings.qdrant_url or "").strip()
    )
    return Embedder.get_instance(
        model_name=settings.embedding_model_name,
        device=settings.embedding_device,
        provider=settings.embedding_provider,
        api_key=settings.google_api_key,
        gemini_model=settings.gemini_embedding_model,
        gemini_dimension=settings.gemini_embedding_dimension,
        prefer_gemini=use_qdrant,
    )


def get_vector_store(
    settings: Settings = Depends(get_app_settings),
    embedder: Embedder = Depends(get_embedder),
) -> BaseVectorStore:
    """Dependency returning the active vector store (Qdrant Cloud or local ChromaDB)."""
    global _VECTOR_STORE
    if _VECTOR_STORE is None:
        backend = (settings.vector_store_backend or "auto").strip().lower()
        use_qdrant = backend == "qdrant" or (
            backend == "auto" and bool((settings.qdrant_url or "").strip())
        )
        if use_qdrant:
            _VECTOR_STORE = QdrantVectorStore(
                url=settings.qdrant_url,
                api_key=settings.qdrant_api_key,
                collection_name=settings.qdrant_collection_name,
                embedder=embedder,
            )
        else:
            _VECTOR_STORE = ChromaVectorStore(
                persist_directory=settings.chroma_persist_directory,
                collection_name=settings.chroma_collection_name,
                embedder=embedder,
            )
    return _VECTOR_STORE


def get_llm(settings: Settings = Depends(get_app_settings)) -> Optional[GeminiLLM]:
    """Dependency returning initialized Gemini LLM if API key is present."""
    if not settings.google_api_key:
        return None
    return GeminiLLM(
        api_key=settings.google_api_key,
        model=settings.gemini_model,
        temperature=settings.gemini_temperature,
        max_output_tokens=settings.gemini_max_output_tokens,
    )


def get_pipeline(
    settings: Settings = Depends(get_app_settings),
    vector_store: BaseVectorStore = Depends(get_vector_store),
    llm: Optional[GeminiLLM] = Depends(get_llm),
) -> RAGPipeline:
    """Dependency returning the unified RAGPipeline instance."""
    global _PIPELINE
    if _PIPELINE is None:
        _PIPELINE = RAGPipeline(
            vector_store=vector_store,
            llm=llm,
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
            top_k=settings.retrieval_top_k,
            similarity_threshold=settings.similarity_threshold,
        )
    else:
        _PIPELINE.llm = llm
    return _PIPELINE


def get_auth_service_dep() -> AuthService:
    """Dependency returning the AuthService."""
    return get_auth_service()


def get_mongo_store_dep() -> MongoTenantStore:
    """Dependency returning the shared MongoTenantStore."""
    try:
        return get_mongo_store()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"MongoDB is not available: {exc}",
        ) from exc


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    token: Optional[str] = Query(default=None, description="Optional JWT token query parameter for inline iframe rendering."),
    auth_service: AuthService = Depends(get_auth_service_dep),
) -> AuthenticatedUser:
    """
    Validate Bearer JWT (or ?token= for inline PDF iframe) and active MongoDB session.
    Returns the authenticated user along with their isolated tenant_id and session_id.
    """
    raw_token = credentials.credentials if credentials and credentials.credentials else token
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        return auth_service.verify_token(raw_token)
    except AccountSuspendedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except SessionExpiredError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except DatabaseUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


def get_admin_auth_service_dep() -> AdminAuthService:
    """Dependency returning the AdminAuthService."""
    return get_admin_auth_service()


def get_current_admin(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    admin_service: AdminAuthService = Depends(get_admin_auth_service_dep),
) -> Dict[str, Any]:
    """Validate Bearer admin JWT before executing privileged admin routes."""
    raw_token = credentials.credentials if credentials and credentials.credentials else None
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin PIN authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        return admin_service.verify_admin_token(raw_token)
    except AdminSessionError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except DatabaseUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
