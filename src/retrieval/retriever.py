"""
Retriever component interfacing between query processing, vector store, and BM25 search.
Implements Hybrid Dense + Lexical Retrieval with Reciprocal Rank Fusion (RRF).
"""
import logging
from typing import List, Tuple, Dict, Any, Optional
from langchain_core.documents import Document

from src.vectorstore.base import BaseVectorStore
from src.retrieval.bm25 import BM25Retriever

logger = logging.getLogger(__name__)

SUMMARY_KEYWORDS = [
    "summar",
    "overview",
    "outline",
    "agenda",
    "main points",
    "key points",
    "key takeaways",
    "table of contents",
    "what is this pdf",
    "what is this document",
    "what is the document about",
    "what is the pdf about",
    "explain this pdf",
    "explain this document",
    "tell me about this",
    "what does this contain",
]


class HybridRetriever:
    """
    Hybrid Retriever combining:
    1. Dense Vector Similarity (ChromaDB + sentence-transformers)
    2. BM25 Lexical Keyword Matching
    3. Reciprocal Rank Fusion (RRF)
    4. Structural / Summary query detection
    """

    def __init__(
        self,
        vector_store: BaseVectorStore,
        top_k: int = 4,
        score_threshold: float = 0.0,
    ) -> None:
        self.vector_store = vector_store
        self.top_k = top_k
        self.score_threshold = score_threshold
        self._bm25_by_tenant: Dict[str, Tuple[int, BM25Retriever]] = {}

    def invalidate_bm25(self, tenant_id: Optional[str] = None) -> None:
        """Drop cached in-memory BM25 index for a tenant (or all tenants if None)."""
        if tenant_id is None:
            self._bm25_by_tenant.clear()
        else:
            self._bm25_by_tenant.pop(tenant_id, None)

    def _get_bm25_for_tenant(self, tenant_id: Optional[str] = None) -> BM25Retriever:
        """Ensure a tenant-isolated BM25 index reflects only that tenant's documents."""
        scope_key = tenant_id or "__global__"
        try:
            current_count = self.vector_store.count(tenant_id=tenant_id)
            cached = self._bm25_by_tenant.get(scope_key)
            if cached is None or cached[0] != current_count or current_count == 0:
                tenant_filter = {"tenant_id": tenant_id} if tenant_id else None
                all_docs = self.vector_store.get_all_documents(filter_dict=tenant_filter)
                bm25 = BM25Retriever()
                bm25.index_documents(all_docs)
                self._bm25_by_tenant[scope_key] = (current_count, bm25)
                logger.info("Synchronized BM25 index for tenant '%s' (%d documents)", scope_key, len(all_docs))
                return bm25
            return cached[1]
        except Exception as e:
            logger.warning("Failed to synchronize BM25 index: %s", str(e))
            return BM25Retriever()

    @classmethod
    def is_summary_query(cls, query: str) -> bool:
        """
        Check if the user is asking for a summary, overview, or document-level explanation.
        """
        lower_query = query.lower().strip()
        for kw in SUMMARY_KEYWORDS:
            if kw in lower_query:
                return True
        return False

    def retrieve(
        self,
        query: str,
        k: Optional[int] = None,
        filter_dict: Optional[Dict[str, Any]] = None,
        top_k: Optional[int] = None,
        tenant_id: Optional[str] = None,
        session_id: Optional[str] = None,
        **kwargs: Any,
    ) -> List[Tuple[Document, float]]:
        """
        Perform tenant-isolated hybrid retrieval combining dense vector search,
        BM25 keyword search, and CLIP visual search using Reciprocal Rank Fusion (RRF).
        """
        limit = k or top_k or self.top_k

        effective_filter: Dict[str, Any] = dict(filter_dict or {})
        if tenant_id:
            effective_filter["tenant_id"] = tenant_id
        if session_id:
            effective_filter["session_id"] = session_id

        scoped_filter = effective_filter if effective_filter else None
        target_file = effective_filter.get("filename")
        effective_tenant = effective_filter.get("tenant_id")
        effective_session = effective_filter.get("session_id")

        results: List[Tuple[Document, float]] = []

        # 1. Structural / Summary Query Handling
        if self.is_summary_query(query):
            logger.info("Detected summary query: '%s'. Fetching initial document chunks.", query)
            initial_chunks = self.vector_store.get_initial_chunks(
                filename=target_file,
                max_chunks=6,
                tenant_id=effective_tenant,
                session_id=effective_session,
            )
            results.extend(initial_chunks)

        # 2. Dense Vector Similarity Search
        try:
            dense_matches = self.vector_store.similarity_search_with_score(
                query=query,
                k=limit * 2,
                filter_dict=scoped_filter,
            )
        except Exception as e:
            logger.warning("Dense vector search failed: %s", str(e))
            dense_matches = []

        # 3. BM25 Lexical Keyword Search (strictly tenant-isolated corpus)
        bm25_engine = self._get_bm25_for_tenant(effective_tenant)
        try:
            bm25_matches = bm25_engine.search(
                query=query,
                k=limit * 2,
                filter_dict=scoped_filter,
            )
        except Exception as e:
            logger.warning("BM25 lexical search failed: %s", str(e))
            bm25_matches = []

        # 4. Visual Cross-Modal CLIP Search (strictly tenant-isolated)
        visual_matches: List[Document] = []
        try:
            from src.embeddings.image_embedder import ImageEmbedder
            query_img_emb = ImageEmbedder.get_instance().embed_text(query)
            if query_img_emb:
                img_hits = self.vector_store.search_images(
                    query_embedding=query_img_emb,
                    k=limit,
                    filter_dict=scoped_filter,
                )
                for hit in img_hits:
                    if hit.get("distance", 1.0) < 0.45:
                        meta = hit.get("metadata", {})
                        doc_text = hit.get("document", "") or f"Visual diagram / image in {meta.get('filename')} (Page {meta.get('page_number', 1)})"
                        visual_matches.append(Document(page_content=doc_text, metadata=meta))
        except Exception as e:
            logger.debug("Visual CLIP search skipped: %s", str(e))

        # 5. Reciprocal Rank Fusion (RRF)
        # RRF Score = sum(weight / (60 + rank))
        rrf_scores: Dict[str, float] = {}
        doc_map: Dict[str, Document] = {}

        # Dense rank scoring (weight = 1.0)
        for rank, (doc, _) in enumerate(dense_matches):
            doc_key = doc.page_content.strip()[:120]
            doc_map[doc_key] = doc
            rrf_scores[doc_key] = rrf_scores.get(doc_key, 0.0) + (1.0 / (60.0 + rank))

        # BM25 rank scoring (weight = 0.8)
        for rank, (doc, _) in enumerate(bm25_matches):
            doc_key = doc.page_content.strip()[:120]
            doc_map[doc_key] = doc
            rrf_scores[doc_key] = rrf_scores.get(doc_key, 0.0) + (0.8 / (60.0 + rank))

        # Visual CLIP rank scoring (weight = 1.0)
        for rank, doc in enumerate(visual_matches):
            doc_key = doc.page_content.strip()[:120]
            doc_map[doc_key] = doc
            rrf_scores[doc_key] = rrf_scores.get(doc_key, 0.0) + (1.0 / (60.0 + rank))

        # Merge ranked hybrid results
        sorted_hybrid = sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)
        for doc_key, score in sorted_hybrid[:limit * 2]:
            # Convert RRF score into distance-like metric for downstream compatibility (smaller distance = better)
            # Distance approximation: max(0.0, 1.0 - (score * 30.0))
            sim_dist = max(0.01, round(1.0 - (score * 25.0), 4))
            results.append((doc_map[doc_key], sim_dist))

        logger.debug(
            "Hybrid retrieval returned %d total candidates (Dense: %d, BM25: %d)",
            len(results),
            len(dense_matches),
            len(bm25_matches),
        )
        return results


# Backward compatibility alias
VectorRetriever = HybridRetriever
