"""
Tenant-isolated document management routes for uploading, listing, viewing, and deleting documents.
"""
import logging
import os
import shutil
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from src.api.dependencies import get_current_user, get_pipeline
from src.api.schemas import (
    DocumentDeleteResponse,
    DocumentListResponse,
    DocumentUploadResponse,
)
from src.auth.mongo_store import get_mongo_store
from src.auth.security import sanitize_filename
from src.auth.service import AuthenticatedUser
from src.pipeline.rag_pipeline import RAGPipeline

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/documents", tags=["Documents"])

ALLOWED_EXTENSIONS = {
    ".pdf",
    ".md",
    ".markdown",
    ".txt",
    ".text",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".bmp",
    ".tiff",
}
RAW_DATA_DIR = Path("data/raw")
EXTRACTED_IMAGES_DIR = Path("data/extracted_images")


def _tenant_raw_dir(tenant_id: str) -> Path:
    return RAW_DATA_DIR / tenant_id


def _tenant_images_dir(tenant_id: str) -> Path:
    return EXTRACTED_IMAGES_DIR / tenant_id


def _cleanup_tenant_files(tenant_id: str, filename: Optional[str] = None) -> None:
    """Remove raw and extracted image files belonging strictly to one tenant."""
    raw_dir = _tenant_raw_dir(tenant_id)
    img_dir = _tenant_images_dir(tenant_id)

    if filename is None:
        for d in (raw_dir, img_dir):
            if d.exists():
                shutil.rmtree(d, ignore_errors=True)
        return

    raw_file = raw_dir / filename
    if raw_file.exists() and raw_file.is_file():
        try:
            os.remove(raw_file)
        except OSError:
            pass

    if img_dir.exists():
        for p in img_dir.iterdir():
            if p.is_file() and (p.name == filename or p.name.startswith(f"{filename}_p")):
                try:
                    os.remove(p)
                except OSError:
                    pass


@router.post(
    "/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and index a document for the current tenant session",
)
async def upload_document(
    file: UploadFile = File(...),
    clear_existing: bool = Query(
        False, description="If True, clear all existing documents for THIS tenant before indexing."
    ),
    current_user: AuthenticatedUser = Depends(get_current_user),
    pipeline: RAGPipeline = Depends(get_pipeline),
) -> DocumentUploadResponse:
    """
    Ingest a document file, clean it, chunk it, and index it strictly under the caller's tenant_id and session_id.
    """
    try:
        filename = sanitize_filename(file.filename or "uploaded_document")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    try:
        content = await file.read()
        if not content:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Uploaded file '{filename}' is empty.",
            )

        tenant_id = current_user.tenant_id
        if clear_existing:
            _cleanup_tenant_files(tenant_id)
            try:
                get_mongo_store().clear_tenant_documents(tenant_id)
            except Exception as exc:
                logger.warning("Could not clear MongoDB document metadata: %s", exc)

        # Save raw copy strictly inside data/raw/<tenant_id>/
        tenant_raw_dir = _tenant_raw_dir(tenant_id)
        tenant_raw_dir.mkdir(parents=True, exist_ok=True)
        raw_file_path = tenant_raw_dir / filename
        with open(raw_file_path, "wb") as f:
            f.write(content)

        # Chunk, embed, and index under tenant_id + session_id in worker thread
        stats = await run_in_threadpool(
            pipeline.index_document,
            file_bytes=content,
            filename=filename,
            clear_existing=clear_existing,
            tenant_id=tenant_id,
            user_id=current_user.user_id,
            session_id=current_user.session_id,
        )

        # Record document ownership in MongoDB
        try:
            get_mongo_store().upsert_document_record(
                tenant_id=tenant_id,
                user_id=current_user.user_id,
                session_id=current_user.session_id,
                filename=filename,
                stats=stats,
            )
        except Exception as exc:
            logger.warning("Could not persist document record to MongoDB: %s", exc)

        return DocumentUploadResponse(
            filename=filename,
            total_pages=stats.get("total_pages", 1),
            total_chunks=stats.get("total_chunks", 0),
            total_characters=stats.get("total_characters", 0),
            tenant_id=tenant_id,
            session_id=current_user.session_id,
            message=f"Successfully indexed {stats.get('total_chunks', 0)} chunks from '{filename}'.",
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to process document '%s': %s", filename, str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Document ingestion failed: {str(e)}",
        )


@router.get(
    "",
    response_model=DocumentListResponse,
    summary="List indexed documents for the authenticated tenant",
)
async def list_documents(
    session_only: bool = Query(False, description="If True, return only documents from the current login session."),
    current_user: AuthenticatedUser = Depends(get_current_user),
    pipeline: RAGPipeline = Depends(get_pipeline),
) -> DocumentListResponse:
    """
    Get the list of active documents and chunk count belonging strictly to the caller's tenant.
    """
    try:
        sid = current_user.session_id if session_only else None
        documents = pipeline.list_documents(tenant_id=current_user.tenant_id, session_id=sid)
        total_chunks = pipeline.count(tenant_id=current_user.tenant_id, session_id=sid)

        return DocumentListResponse(
            documents=documents,
            total_documents=len(documents),
            total_chunks=total_chunks,
            tenant_id=current_user.tenant_id,
        )
    except Exception as e:
        logger.error("Failed to list documents: %s", str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to query indexed documents: {str(e)}",
        )


@router.api_route(
    "/raw/{filename:path}",
    methods=["GET", "HEAD"],
    summary="Get raw document file for inline viewing (tenant-isolated)",
)
async def get_raw_document(
    filename: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """
    Stream the raw document file owned by the authenticated tenant for inline browser rendering.
    """
    try:
        safe_name = sanitize_filename(filename)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    raw_path = _tenant_raw_dir(current_user.tenant_id) / safe_name
    if not raw_path.exists() or not raw_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{safe_name}' not found in your workspace.",
        )

    ext = raw_path.suffix.lower()
    if ext == ".pdf":
        media_type = "application/pdf"
    elif ext in [".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"]:
        sub_type = "jpeg" if ext in [".jpg", ".jpeg"] else ext.lstrip(".")
        media_type = f"image/{sub_type}"
    else:
        media_type = "text/plain; charset=utf-8"

    return FileResponse(
        path=raw_path,
        media_type=media_type,
        filename=safe_name,
        content_disposition_type="inline",
    )


@router.delete(
    "/clear-all",
    summary="Clear all indexed documents for the current tenant",
)
async def clear_all_documents(
    session_only: bool = Query(False, description="If True, clear only documents from the current login session."),
    current_user: AuthenticatedUser = Depends(get_current_user),
    pipeline: RAGPipeline = Depends(get_pipeline),
) -> dict:
    """
    Wipe documents from the vector database and disk strictly for the caller's tenant (or current session).
    """
    try:
        sid = current_user.session_id if session_only else None
        if sid:
            docs_to_remove = pipeline.list_documents(tenant_id=current_user.tenant_id, session_id=sid)
            for fname in docs_to_remove:
                _cleanup_tenant_files(current_user.tenant_id, fname)
        else:
            _cleanup_tenant_files(current_user.tenant_id)

        deleted = pipeline.clear_all(tenant_id=current_user.tenant_id, session_id=sid)
        try:
            get_mongo_store().clear_tenant_documents(current_user.tenant_id, session_id=sid)
        except Exception as exc:
            logger.warning("Could not clear MongoDB document records: %s", exc)

        return {
            "status": "success",
            "tenant_id": current_user.tenant_id,
            "chunks_cleared": deleted,
            "message": "Your workspace documents were cleared.",
        }
    except Exception as e:
        logger.error("Failed to clear vector store: %s", str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to clear vector store: {str(e)}",
        )


@router.delete(
    "/{filename}",
    response_model=DocumentDeleteResponse,
    summary="Delete a document owned by the current tenant",
)
async def delete_document(
    filename: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    pipeline: RAGPipeline = Depends(get_pipeline),
) -> DocumentDeleteResponse:
    """
    Remove all vector records, raw files, and metadata for a specific document owned by the current tenant.
    """
    try:
        safe_name = sanitize_filename(filename)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    try:
        deleted_count = pipeline.delete_document(safe_name, tenant_id=current_user.tenant_id)
        _cleanup_tenant_files(current_user.tenant_id, safe_name)
        try:
            get_mongo_store().delete_tenant_document(current_user.tenant_id, safe_name)
        except Exception as exc:
            logger.warning("Could not delete MongoDB document record: %s", exc)

        return DocumentDeleteResponse(
            filename=safe_name,
            chunks_deleted=deleted_count,
            message=f"Successfully deleted {deleted_count} chunks for '{safe_name}'.",
        )
    except Exception as e:
        logger.error("Failed to delete document '%s': %s", safe_name, str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete document: {str(e)}",
        )
