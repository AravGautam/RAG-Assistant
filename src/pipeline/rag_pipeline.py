"""
RAG Pipeline Orchestrator coordinating ingestion, retrieval, reranking, and generation.
"""
import os
import logging
from typing import List, Dict, Any, Optional, Tuple, AsyncIterator, Callable

from src.ingestion.loaders import DocumentLoader
from src.ingestion.cleaners import clean_documents
from src.ingestion.chunkers import DocumentChunker
from src.vectorstore.base import BaseVectorStore
from src.retrieval.query_transform import QueryTransformer
from src.retrieval.retriever import VectorRetriever
from src.retrieval.reranker import Reranker
from src.generation.prompts import get_rag_prompt_template, format_context
from src.generation.llm import GeminiLLM
from src.generation.guardrails import Guardrails

logger = logging.getLogger(__name__)


class RAGPipeline:
    """
    Unified production RAG pipeline.
    """

    def __init__(
        self,
        vector_store: Optional[BaseVectorStore] = None,
        llm: Optional[GeminiLLM] = None,
        chunk_size: int = 1000,
        chunk_overlap: int = 200,
        top_k: int = 4,
        similarity_threshold: float = 0.0,
    ) -> None:
        if vector_store is None:
            from src.vectorstore.client import ChromaVectorStore

            self.vector_store: BaseVectorStore = ChromaVectorStore()
        else:
            self.vector_store = vector_store
        self.llm = llm
        self.chunker = DocumentChunker(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        self.retriever = VectorRetriever(
            vector_store=self.vector_store,
            top_k=top_k,
            score_threshold=similarity_threshold,
        )
        self.top_k = top_k
        self.similarity_threshold = similarity_threshold

    def index_document(
        self,
        file_bytes: bytes,
        filename: str,
        clear_existing: bool = False,
        tenant_id: str = "default",
        user_id: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Load, clean, chunk, and index a document into the vector store under a tenant/session scope.
        """
        logger.info(
            "Starting ingestion pipeline for file: '%s' (tenant='%s', session='%s', clear_existing=%s)",
            filename,
            tenant_id,
            session_id,
            clear_existing,
        )

        if clear_existing:
            self.clear_all(tenant_id=tenant_id)

        # 1. Load document (with multimodal vision & CLIP vector indexing)
        api_key = getattr(self.llm, "api_key", None) or os.getenv("GOOGLE_API_KEY")
        raw_docs = DocumentLoader.load_from_bytes(
            file_bytes,
            filename,
            api_key=api_key,
            vector_store=self.vector_store,
            tenant_id=tenant_id,
            user_id=user_id,
            session_id=session_id,
        )

        # 2. Clean and sanitize text
        cleaned_docs = clean_documents(raw_docs)

        # 3. Chunk documents with metadata
        chunks, stats = self.chunker.split_documents(cleaned_docs)

        # 4. Index into vector store
        self.vector_store.add_documents(chunks)
        self.retriever.invalidate_bm25(tenant_id=tenant_id)

        stats["total_pages"] = raw_docs[0].metadata.get("total_pages", len(raw_docs)) if raw_docs else 0
        stats["tenant_id"] = tenant_id
        stats["session_id"] = session_id or ""
        logger.info("Finished indexing '%s' for tenant '%s': %d chunks created", filename, tenant_id, len(chunks))
        return stats

    def index_file_from_path(
        self,
        file_path: str,
        clear_existing: bool = False,
        tenant_id: str = "default",
        user_id: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Ingest a file directly from a filesystem path.
        """
        with open(file_path, "rb") as f:
            content = f.read()
        filename = os.path.basename(file_path)
        return self.index_document(
            content,
            filename,
            clear_existing=clear_existing,
            tenant_id=tenant_id,
            user_id=user_id,
            session_id=session_id,
        )

    async def query(
        self,
        question: str,
        top_k: Optional[int] = None,
        filter_dict: Optional[Dict[str, Any]] = None,
        chat_history: Optional[List[Dict[str, str]]] = None,
        tenant_id: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Execute full RAG generation pipeline asynchronously with tenant isolation.
        """
        if not self.llm:
            raise ValueError("LLM is not initialized. Ensure GOOGLE_API_KEY is configured.")

        # 1. Transform and contextualize query with chat history
        clean_query = QueryTransformer.contextualize_query(
            question, chat_history=chat_history, llm=self.llm
        )

        # 2. Retrieve candidates scoped by tenant (and optional session/filename)
        k_val = top_k or self.top_k
        raw_candidates = self.retriever.retrieve(
            clean_query,
            k=k_val * 2,
            filter_dict=filter_dict,
            tenant_id=tenant_id,
            session_id=session_id,
        )

        # 3. Rerank & deduplicate
        ranked_docs = Reranker.rerank(
            raw_candidates, min_score=self.similarity_threshold, top_n=max(k_val, 6)
        )

        # 4. Format context & citations
        context_str, citations = format_context(ranked_docs)

        if not ranked_docs:
            return {
                "answer": "I could not find any relevant information in the uploaded documents.",
                "citations": [],
                "model": self.llm.model,
                "is_grounded": False,
                "effective_query": clean_query,
            }

        # 5. Build prompt messages
        prompt_template = get_rag_prompt_template()
        messages = prompt_template.format_messages(context=context_str, question=clean_query)

        # 6. Generate answer
        raw_answer = await self.llm.agenerate(messages)

        # 7. Apply guardrails
        validated_answer, is_grounded = Guardrails.validate_and_filter(raw_answer, citations)

        return {
            "answer": validated_answer,
            "citations": citations,
            "model": self.llm.model,
            "is_grounded": is_grounded,
            "effective_query": clean_query,
        }

    def query_stream_sync(
        self,
        question: str,
        top_k: Optional[int] = None,
        filter_dict: Optional[Dict[str, Any]] = None,
        chat_history: Optional[List[Dict[str, str]]] = None,
        status_callback: Optional[Callable[[str], None]] = None,
        tenant_id: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> Tuple[Any, List[Dict[str, Any]], str]:
        """
        Synchronously stream RAG tokens for Streamlit st.write_stream() with tenant isolation.
        """
        if not self.llm:
            raise ValueError("LLM is not initialized. Ensure GOOGLE_API_KEY is configured.")

        # 1. Transform & contextualize query
        if status_callback:
            status_callback("🧠 Step 1: Contextualizing query with conversation history...")
        effective_query = QueryTransformer.contextualize_query(
            question, chat_history=chat_history, llm=self.llm
        )

        # 2. Retrieve candidates
        if status_callback:
            target_info = f" in '{filter_dict['filename']}'" if (filter_dict and "filename" in filter_dict and filter_dict["filename"]) else ""
            status_callback(f"🔎 Step 2: Searching ChromaDB vector store & BM25 keyword index{target_info}...")
        k_val = top_k or self.top_k
        raw_candidates = self.retriever.retrieve(
            effective_query,
            k=k_val * 2,
            filter_dict=filter_dict,
            tenant_id=tenant_id,
            session_id=session_id,
        )

        # 3. Rerank & deduplicate
        if status_callback:
            status_callback(f"📊 Step 3: Reranking {len(raw_candidates)} candidate chunks & verifying citations...")
        ranked_docs = Reranker.rerank(
            raw_candidates, min_score=self.similarity_threshold, top_n=max(k_val, 6)
        )

        # 4. Format context & citations
        context_str, citations = format_context(ranked_docs)

        if not ranked_docs:
            if status_callback:
                status_callback("⚠️ No matching passages found in the uploaded documents.")
            def empty_stream():
                yield "I could not find any relevant information in the uploaded documents."
            return empty_stream(), [], effective_query

        if status_callback:
            status_callback(f"✅ Step 4: Grounded context ready ({len(citations)} source passages) — starting generation...")

        # 5. Format prompt
        prompt_template = get_rag_prompt_template()
        messages = prompt_template.format_messages(context=context_str, question=effective_query)

        # 6. Stream tokens
        token_stream = self.llm.stream(messages)
        return token_stream, citations, effective_query

    async def query_stream(
        self,
        question: str,
        top_k: Optional[int] = None,
        filter_dict: Optional[Dict[str, Any]] = None,
        chat_history: Optional[List[Dict[str, str]]] = None,
        tenant_id: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> Tuple[AsyncIterator[str], List[Dict[str, Any]], str]:
        """
        Stream RAG answer tokens asynchronously with tenant isolation.
        """
        if not self.llm:
            raise ValueError("LLM is not initialized. Ensure GOOGLE_API_KEY is configured.")

        clean_query = QueryTransformer.contextualize_query(
            question, chat_history=chat_history, llm=self.llm
        )
        k_val = top_k or self.top_k
        raw_candidates = self.retriever.retrieve(
            clean_query,
            k=k_val * 2,
            filter_dict=filter_dict,
            tenant_id=tenant_id,
            session_id=session_id,
        )

        ranked_docs = Reranker.rerank(
            raw_candidates, min_score=self.similarity_threshold, top_n=max(k_val, 6)
        )

        context_str, citations = format_context(ranked_docs)

        if not ranked_docs:
            async def empty_stream():
                yield "I could not find any relevant information in the uploaded documents."
            return empty_stream(), [], clean_query

        prompt_template = get_rag_prompt_template()
        messages = prompt_template.format_messages(context=context_str, question=clean_query)

        token_stream = self.llm.astream(messages)
        return token_stream, citations, clean_query

    def delete_document(self, filename: str, tenant_id: Optional[str] = None) -> int:
        """
        Remove document chunks by filename (scoped to tenant if provided).
        """
        deleted = self.vector_store.delete_by_source(filename, tenant_id=tenant_id)
        self.retriever.invalidate_bm25(tenant_id=tenant_id)
        return deleted

    def clear_all(
        self, tenant_id: Optional[str] = None, session_id: Optional[str] = None
    ) -> int:
        """
        Remove indexed documents (scoped to tenant/session if provided).
        """
        deleted = self.vector_store.clear_all(tenant_id=tenant_id, session_id=session_id)
        self.retriever.invalidate_bm25(tenant_id=tenant_id)
        return deleted

    def count_images(self, tenant_id: Optional[str] = None) -> int:
        """
        Total CLIP image embeddings indexed (scoped to tenant if provided).
        """
        if hasattr(self.vector_store, "count_images"):
            return self.vector_store.count_images(tenant_id=tenant_id)
        return 0

    def clean_tenant_embeddings(self, tenant_id: str) -> Dict[str, int]:
        """
        Purge all text chunks, CLIP image embeddings, and BM25 index cache for one tenant.
        """
        image_count_before = self.count_images(tenant_id=tenant_id)
        text_chunks_deleted = self.vector_store.clear_all(tenant_id=tenant_id)
        self.retriever.invalidate_bm25(tenant_id=tenant_id)
        image_count_after = self.count_images(tenant_id=tenant_id)
        return {
            "text_chunks_deleted": text_chunks_deleted,
            "image_embeddings_deleted": max(0, image_count_before - image_count_after),
        }

    def list_documents(
        self, tenant_id: Optional[str] = None, session_id: Optional[str] = None
    ) -> List[str]:
        """
        List distinct filenames indexed in the vector store (scoped to tenant/session if provided).
        """
        return self.vector_store.list_sources(tenant_id=tenant_id, session_id=session_id)

    def count(
        self, tenant_id: Optional[str] = None, session_id: Optional[str] = None
    ) -> int:
        """
        Total chunks indexed (scoped to tenant/session if provided).
        """
        return self.vector_store.count(tenant_id=tenant_id, session_id=session_id)
