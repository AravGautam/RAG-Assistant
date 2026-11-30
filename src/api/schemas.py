"""
Pydantic v2 request and response schemas for auth, documents, chat, and health.
"""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    """Request model for creating a new isolated tenant user account."""

    username: str = Field(..., min_length=2, max_length=64)
    email: str = Field(..., min_length=5, max_length=254)
    password: str = Field(..., min_length=6, max_length=72)
    workspace_name: Optional[str] = Field(default=None, max_length=100)


class LoginRequest(BaseModel):
    """Request model for authenticating an existing user."""

    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=72)


class UserProfile(BaseModel):
    """Authenticated user and tenant session metadata."""

    user_id: str
    tenant_id: str
    session_id: str
    username: str
    email: str
    workspace_name: str


class AuthResponse(BaseModel):
    """Response model returned after successful registration or login."""

    access_token: str
    token_type: str = "bearer"
    user: UserProfile


class ChatRequest(BaseModel):
    """
    Request model for asking questions to the RAG system.
    """
    query: str = Field(
        ...,
        min_length=1,
        description="The question to ask about the indexed documents.",
        examples=["What is the main architecture described in the document?"],
    )
    top_k: Optional[int] = Field(
        default=None,
        ge=1,
        le=20,
        description="Optional override for the number of chunks to retrieve.",
    )
    filter: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Optional metadata filter (e.g. {'filename': 'report.pdf'}).",
    )
    chat_history: Optional[List[Dict[str, Any]]] = Field(
        default=None,
        description="Optional recent multi-turn conversation history for context re-writing.",
    )
    session_only: bool = Field(
        default=False,
        description="If True, restrict retrieval strictly to documents uploaded in the current login session.",
    )


class Citation(BaseModel):
    """
    Metadata citation identifying the source passage used for generation.
    """
    source_id: int
    filename: str
    page: int
    chunk_index: int
    content: str
    score: float


class ChatResponse(BaseModel):
    """
    Response model containing generated answer and verified source citations.
    """
    answer: str
    citations: List[Citation]
    model: str
    is_grounded: bool
    effective_query: Optional[str] = None


class DocumentUploadResponse(BaseModel):
    """
    Response model returned after indexing a document.
    """
    filename: str
    total_pages: int
    total_chunks: int
    total_characters: int
    tenant_id: str
    session_id: str
    message: str


class DocumentListResponse(BaseModel):
    """
    Response model listing all documents indexed for the authenticated tenant.
    """
    documents: List[str]
    total_documents: int
    total_chunks: int
    tenant_id: str


class DocumentDeleteResponse(BaseModel):
    """
    Response model returned when deleting a document.
    """
    filename: str
    chunks_deleted: int
    message: str


class HealthResponse(BaseModel):
    """
    Health check response model.
    """
    status: str
    app_name: str
    version: str
    total_chunks: int
    distinct_documents: int
    mongo_connected: bool = False
