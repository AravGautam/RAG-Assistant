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


class AdminLoginRequest(BaseModel):
    """Request body for unlocking the hidden admin console via PIN."""

    pin: str = Field(..., min_length=1, max_length=64)


class AdminLoginResponse(BaseModel):
    """Admin JWT response."""

    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int


class AdminPinChangeRequest(BaseModel):
    """Request body to rotate the 4-character alphanumeric admin PIN."""

    current_pin: str = Field(..., min_length=4, max_length=4)
    new_pin: str = Field(..., min_length=4, max_length=4)


class AdminSuspendRequest(BaseModel):
    """Toggle suspension status for a user."""

    suspended: bool


class AdminUserItem(BaseModel):
    """Summary of a registered tenant user and their vector footprint."""

    user_id: str
    tenant_id: str
    username: str
    email: str
    workspace_name: str
    is_active: bool = True
    created_at: Optional[str] = None
    last_login_at: Optional[str] = None
    suspended_at: Optional[str] = None
    document_count: int = 0
    chunk_count: int = 0
    image_count: int = 0
    active_sessions: int = 0


class AdminSessionItem(BaseModel):
    """Login session record for the admin activity log."""

    session_id: str
    user_id: str
    tenant_id: str
    email: str
    username: str = ""
    active: bool = True
    ip_address: str = ""
    user_agent: str = ""
    created_at: Optional[str] = None
    expires_at: Optional[str] = None
    logged_out_at: Optional[str] = None
    revoked_by: Optional[str] = None


class AdminOverviewResponse(BaseModel):
    """Full admin dashboard snapshot."""

    total_users: int
    active_users: int
    suspended_users: int
    active_sessions: int
    total_chunks: int
    total_images: int
    users: List[AdminUserItem]
    sessions: List[AdminSessionItem]
    team: List["TeamDeveloperItem"] = Field(default_factory=list)


class AdminSuspendResponse(BaseModel):
    """Response returned after suspending or unsuspending a user."""

    user_id: str
    is_active: bool
    revoked_sessions: int = 0
    message: str


class AdminCleanEmbeddingsResponse(BaseModel):
    """Response returned after purging a tenant's embeddings."""

    tenant_id: str
    text_chunks_deleted: int
    image_embeddings_deleted: int
    mongo_docs_deleted: int
    files_cleared: bool
    message: str


class AdminDeleteUserResponse(BaseModel):
    """Response returned after permanently deleting a user and their tenant data."""

    user_id: str
    tenant_id: str
    sessions_deleted: int
    documents_deleted: int
    text_chunks_deleted: int
    image_embeddings_deleted: int
    message: str


class TeamCustomLink(BaseModel):
    """Custom labeled external link for a developer card."""

    label: str = Field(..., min_length=1, max_length=40)
    url: str = Field(..., min_length=1, max_length=500)


class TeamDeveloperItem(BaseModel):
    """Developer profile rendered on /about and editable in /admin."""

    dev_id: str
    name: str
    initials: str
    role: str = ""
    email: str = ""
    portfolio: str = ""
    github: str = ""
    linkedin: str = ""
    bio: str = ""
    extra_links: List[TeamCustomLink] = Field(default_factory=list)
    order: int = 1


class TeamDeveloperUpsertRequest(BaseModel):
    """Payload to create or update a developer profile and their links."""

    name: str = Field(..., min_length=1, max_length=100)
    initials: Optional[str] = Field(default=None, max_length=4)
    role: str = Field(default="", max_length=120)
    email: str = Field(default="", max_length=254)
    portfolio: str = Field(default="", max_length=500)
    github: str = Field(default="", max_length=500)
    linkedin: str = Field(default="", max_length=500)
    bio: str = Field(default="", max_length=600)
    extra_links: List[TeamCustomLink] = Field(default_factory=list)
    order: Optional[int] = None


class TeamListResponse(BaseModel):
    """List of developers shown on the About page."""

    developers: List[TeamDeveloperItem]
