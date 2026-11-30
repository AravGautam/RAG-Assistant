"""
Tenant-isolated chat routes for synchronous and streaming RAG question-answering.
"""
import json
import logging
from typing import AsyncGenerator

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse

from src.api.dependencies import get_current_user, get_pipeline
from src.api.schemas import ChatRequest, ChatResponse, Citation
from src.auth.service import AuthenticatedUser
from src.pipeline.rag_pipeline import RAGPipeline

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["Chat"])


@router.post(
    "",
    response_model=ChatResponse,
    summary="Query the RAG system (tenant-isolated)",
    description="Ask a question strictly against the authenticated tenant's indexed documents.",
)
async def chat(
    request: ChatRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    pipeline: RAGPipeline = Depends(get_pipeline),
) -> ChatResponse:
    """Standard synchronous question-answering endpoint scoped to the caller's tenant."""
    if not pipeline.llm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google Gemini API Key is not configured. Set GOOGLE_API_KEY in .env.",
        )

    try:
        sid = current_user.session_id if request.session_only else None
        result = await pipeline.query(
            question=request.query,
            top_k=request.top_k,
            filter_dict=request.filter,
            chat_history=request.chat_history,
            tenant_id=current_user.tenant_id,
            session_id=sid,
        )

        citations_pydantic = [Citation(**cite) for cite in result["citations"]]

        return ChatResponse(
            answer=result["answer"],
            citations=citations_pydantic,
            model=result["model"],
            is_grounded=result["is_grounded"],
            effective_query=result.get("effective_query"),
        )
    except Exception as e:
        logger.error("Chat generation failed: %s", str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Query execution failed: {str(e)}",
        )


@router.post(
    "/stream",
    summary="Stream RAG answer tokens (tenant-isolated)",
    description="Streams answer tokens in real-time via Server-Sent Events (SSE) strictly for the caller's tenant.",
)
async def chat_stream(
    request: ChatRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    pipeline: RAGPipeline = Depends(get_pipeline),
) -> StreamingResponse:
    """Server-Sent Events (SSE) streaming endpoint scoped to the authenticated tenant."""
    if not pipeline.llm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google Gemini API Key is not configured. Set GOOGLE_API_KEY in .env.",
        )

    async def event_generator() -> AsyncGenerator[str, None]:
        try:
            sid = current_user.session_id if request.session_only else None
            token_stream, citations, effective_query = await pipeline.query_stream(
                question=request.query,
                top_k=request.top_k,
                filter_dict=request.filter,
                chat_history=request.chat_history,
                tenant_id=current_user.tenant_id,
                session_id=sid,
            )

            # Emit query metadata (including rewritten follow-up query if applicable)
            meta_payload = json.dumps({"effective_query": effective_query})
            yield f"event: meta\ndata: {meta_payload}\n\n"

            # Stream text tokens
            async for token in token_stream:
                payload = json.dumps({"token": token})
                yield f"event: token\ndata: {payload}\n\n"

            # Stream citations at the end of the response
            citations_payload = json.dumps({"citations": citations})
            yield f"event: citations\ndata: {citations_payload}\n\n"

            # End of stream indicator
            yield "event: done\ndata: [DONE]\n\n"

        except Exception as e:
            logger.error("Stream generation failed: %s", str(e))
            error_payload = json.dumps({"error": str(e)})
            yield f"event: error\ndata: {error_payload}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Content-Type": "text/event-stream",
        },
    )
