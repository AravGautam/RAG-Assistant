"""
Qdrant Cloud / Qdrant persistent vector store implementation.
Lightweight HTTP/gRPC client requiring zero local PyTorch or ChromaDB dependencies.
"""
import logging
import uuid
from typing import Any, Dict, List, Optional, Set, Tuple

from langchain_core.documents import Document

from src.embeddings.embedder import Embedder
from src.vectorstore.base import BaseVectorStore

logger = logging.getLogger(__name__)


class QdrantVectorStore(BaseVectorStore):
    """
    Production vector store backed by Qdrant Cloud (or self-hosted Qdrant)
    with strict tenant, session, and filename payload filtering.
    """

    def __init__(
        self,
        url: str,
        api_key: Optional[str] = None,
        collection_name: str = "rag_documents",
        embedder: Optional[Embedder] = None,
        timeout: int = 30,
    ) -> None:
        from qdrant_client import QdrantClient

        self.url = (url or "").strip()
        if not self.url:
            raise ValueError("QDRANT_URL is required to initialize QdrantVectorStore.")
        self.collection_name = collection_name
        self.embedder = embedder or Embedder.get_instance(prefer_gemini=True)
        self._client = QdrantClient(
            url=self.url,
            api_key=(api_key or "").strip() or None,
            timeout=timeout,
        )
        self._collection_ready = False
        self._ensure_collection()

    def _ensure_collection(self) -> None:
        """Create collection and keyword payload indexes if they do not exist yet."""
        if self._collection_ready:
            return
        from qdrant_client.models import Distance, PayloadSchemaType, VectorParams

        exists = self._client.collection_exists(self.collection_name)
        if not exists:
            dim = self.embedder.dimension
            self._client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(size=dim, distance=Distance.COSINE),
            )
            logger.info(
                "Created Qdrant collection '%s' (dim=%d, distance=COSINE)",
                self.collection_name,
                dim,
            )

        for field_name in ("tenant_id", "session_id", "filename"):
            try:
                self._client.create_payload_index(
                    collection_name=self.collection_name,
                    field_name=field_name,
                    field_schema=PayloadSchemaType.KEYWORD,
                )
            except Exception:
                # Index already exists or server manages it automatically
                pass

        self._collection_ready = True

    @staticmethod
    def _build_filter(filter_dict: Optional[Dict[str, Any]]) -> Optional[Any]:
        """Build a Qdrant Filter matching all non-empty scalar metadata keys."""
        if not filter_dict:
            return None
        from qdrant_client.models import FieldCondition, Filter, MatchValue

        conditions = []
        for k, v in filter_dict.items():
            if not k or str(k).startswith("$") or v is None or v == "":
                continue
            conditions.append(FieldCondition(key=str(k), match=MatchValue(value=str(v))))

        return Filter(must=conditions) if conditions else None

    @staticmethod
    def _payload_to_document(payload: Optional[Dict[str, Any]]) -> Document:
        p = payload or {}
        text = str(p.get("page_content", ""))
        meta = dict(p.get("metadata") or {})
        for key in ("tenant_id", "session_id", "filename", "page_number", "chunk_index"):
            if key in p and key not in meta and p[key] is not None:
                meta[key] = p[key]
        return Document(page_content=text, metadata=meta)

    def _scroll_points(
        self,
        filter_dict: Optional[Dict[str, Any]] = None,
        with_payload: Any = True,
    ) -> List[Any]:
        self._ensure_collection()
        q_filter = self._build_filter(filter_dict)
        collected: List[Any] = []
        offset = None
        while True:
            points, next_offset = self._client.scroll(
                collection_name=self.collection_name,
                scroll_filter=q_filter,
                limit=256,
                offset=offset,
                with_payload=with_payload,
                with_vectors=False,
            )
            collected.extend(points)
            if next_offset is None:
                break
            offset = next_offset
        return collected

    def add_documents(self, documents: List[Document]) -> List[str]:
        """Embed and upsert document chunks into Qdrant, replacing any prior version for (filename, tenant_id)."""
        if not documents:
            return []
        from qdrant_client.models import PointStruct

        self._ensure_collection()
        filename = documents[0].metadata.get("filename")
        tenant_id = documents[0].metadata.get("tenant_id")
        if filename:
            self.delete_by_source(str(filename), tenant_id=str(tenant_id) if tenant_id else None)

        texts = [doc.page_content for doc in documents]
        vectors = self.embedder.embed_documents(texts)

        points: List[PointStruct] = []
        point_ids: List[str] = []
        for idx, (doc, vec) in enumerate(zip(documents, vectors)):
            meta = dict(doc.metadata or {})
            t_id = str(meta.get("tenant_id") or "default")
            s_id = str(meta.get("session_id") or "")
            f_name = str(meta.get("filename") or meta.get("source") or "document")
            page = meta.get("page_number", meta.get("page", 1))
            chunk_idx = meta.get("chunk_index", idx + 1)

            pid = str(
                uuid.uuid5(
                    uuid.NAMESPACE_URL,
                    f"rag:{t_id}:{f_name}:{page}:{chunk_idx}:{idx}",
                )
            )
            payload = {
                "page_content": doc.page_content,
                "tenant_id": t_id,
                "session_id": s_id,
                "filename": f_name,
                "page_number": int(page) if str(page).isdigit() else 1,
                "chunk_index": int(chunk_idx) if str(chunk_idx).isdigit() else idx + 1,
                "metadata": meta,
            }
            points.append(PointStruct(id=pid, vector=vec, payload=payload))
            point_ids.append(pid)

        # Upsert in batches of 100
        for start in range(0, len(points), 100):
            self._client.upsert(
                collection_name=self.collection_name,
                points=points[start : start + 100],
                wait=True,
            )

        logger.info(
            "Indexed %d chunks into Qdrant collection '%s' (tenant='%s')",
            len(point_ids),
            self.collection_name,
            tenant_id,
        )
        return point_ids

    def similarity_search(
        self, query: str, k: int = 4, filter_dict: Optional[Dict[str, Any]] = None
    ) -> List[Document]:
        return [doc for doc, _ in self.similarity_search_with_score(query=query, k=k, filter_dict=filter_dict)]

    def similarity_search_with_score(
        self, query: str, k: int = 4, filter_dict: Optional[Dict[str, Any]] = None
    ) -> List[Tuple[Document, float]]:
        """Search Qdrant by cosine similarity and return (Document, distance_like_score)."""
        self._ensure_collection()
        query_vec = self.embedder.embed_query(query)
        q_filter = self._build_filter(filter_dict)

        response = self._client.query_points(
            collection_name=self.collection_name,
            query=query_vec,
            query_filter=q_filter,
            limit=k,
            with_payload=True,
        )
        results: List[Tuple[Document, float]] = []
        for hit in getattr(response, "points", []) or []:
            doc = self._payload_to_document(hit.payload)
            sim = float(getattr(hit, "score", 0.0) or 0.0)
            distance_like = max(0.0, round(1.0 - sim, 4))
            results.append((doc, distance_like))
        return results

    def get_initial_chunks(
        self,
        filename: Optional[str] = None,
        max_chunks: int = 6,
        tenant_id: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> List[Tuple[Document, float]]:
        try:
            points = self._scroll_points(
                filter_dict={
                    "filename": filename,
                    "tenant_id": tenant_id,
                    "session_id": session_id,
                },
                with_payload=True,
            )
            parsed: List[Tuple[int, int, Document]] = []
            for pt in points:
                doc = self._payload_to_document(pt.payload)
                page = int(doc.metadata.get("page_number", doc.metadata.get("page", 1)))
                chunk_idx = int(doc.metadata.get("chunk_index", 1))
                parsed.append((page, chunk_idx, doc))
            parsed.sort(key=lambda x: (x[0], x[1]))
            return [(item[2], 0.0) for item in parsed[:max_chunks]]
        except Exception as exc:
            logger.error("Failed to retrieve initial chunks from Qdrant: %s", exc)
            return []

    def get_all_documents(self, filter_dict: Optional[Dict[str, Any]] = None) -> List[Document]:
        try:
            points = self._scroll_points(filter_dict=filter_dict, with_payload=True)
            return [self._payload_to_document(pt.payload) for pt in points]
        except Exception as exc:
            logger.error("Failed to retrieve all documents from Qdrant: %s", exc)
            return []

    def delete_by_source(self, filename: str, tenant_id: Optional[str] = None) -> int:
        from qdrant_client.models import FilterSelector

        self._ensure_collection()
        filter_dict: Dict[str, Any] = {"filename": filename}
        if tenant_id:
            filter_dict["tenant_id"] = tenant_id

        q_filter = self._build_filter(filter_dict)
        if q_filter is None:
            return 0
        try:
            cnt = int(
                self._client.count(
                    collection_name=self.collection_name,
                    count_filter=q_filter,
                    exact=True,
                ).count
            )
            if cnt > 0:
                self._client.delete(
                    collection_name=self.collection_name,
                    points_selector=FilterSelector(filter=q_filter),
                    wait=True,
                )
            return cnt
        except Exception as exc:
            logger.error("Error deleting Qdrant chunks for '%s': %s", filename, exc)
            return 0

    def clear_all(
        self, tenant_id: Optional[str] = None, session_id: Optional[str] = None
    ) -> int:
        from qdrant_client.models import Filter, FilterSelector

        self._ensure_collection()
        q_filter = self._build_filter({"tenant_id": tenant_id, "session_id": session_id})
        try:
            cnt = int(
                self._client.count(
                    collection_name=self.collection_name,
                    count_filter=q_filter,
                    exact=True,
                ).count
            )
            if cnt > 0:
                selector = FilterSelector(filter=q_filter if q_filter is not None else Filter(must=[]))
                self._client.delete(
                    collection_name=self.collection_name,
                    points_selector=selector,
                    wait=True,
                )
            return cnt
        except Exception as exc:
            logger.error("Error clearing Qdrant collection: %s", exc)
            return 0

    def count(
        self, tenant_id: Optional[str] = None, session_id: Optional[str] = None
    ) -> int:
        self._ensure_collection()
        try:
            q_filter = self._build_filter({"tenant_id": tenant_id, "session_id": session_id})
            return int(
                self._client.count(
                    collection_name=self.collection_name,
                    count_filter=q_filter,
                    exact=True,
                ).count
            )
        except Exception as exc:
            logger.warning("Qdrant count failed: %s", exc)
            return 0

    def list_sources(
        self, tenant_id: Optional[str] = None, session_id: Optional[str] = None
    ) -> List[str]:
        try:
            points = self._scroll_points(
                filter_dict={"tenant_id": tenant_id, "session_id": session_id},
                with_payload=["filename", "metadata"],
            )
            names: Set[str] = set()
            for pt in points:
                p = pt.payload or {}
                fname = p.get("filename") or (p.get("metadata") or {}).get("filename")
                if fname:
                    names.add(str(fname))
            return sorted(names)
        except Exception as exc:
            logger.error("Failed to list Qdrant sources: %s", exc)
            return []
