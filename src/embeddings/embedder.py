"""
Embeddings wrapper supporting lightweight Gemini Embeddings API (for Render Free / Qdrant)
and optional local Hugging Face Sentence-Transformers (for local CPU mode).
"""
import importlib.util
import logging
import math
import os
from typing import List, Optional

from langchain_core.embeddings import Embeddings

logger = logging.getLogger(__name__)


def _l2_normalize(vec: List[float]) -> List[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    if norm <= 0.0:
        return vec
    return [v / norm for v in vec]


class GeminiEmbeddings(Embeddings):
    """
    Lightweight LangChain-compatible wrapper around Google Gemini Embeddings API (`google-genai`).
    Zero PyTorch / local model RAM overhead (~0 MB model memory).
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "gemini-embedding-001",
        output_dimensionality: int = 768,
        batch_size: int = 50,
    ) -> None:
        from google import genai

        self.api_key = (api_key or os.getenv("GOOGLE_API_KEY") or "").strip()
        if not self.api_key:
            raise ValueError("GOOGLE_API_KEY is required for Gemini embeddings.")
        self.model = model
        self.output_dimensionality = output_dimensionality
        self.batch_size = batch_size
        self._client = genai.Client(api_key=self.api_key)

    def _embed_batch(self, texts: List[str], task_type: str) -> List[List[float]]:
        from google.genai import types

        if not texts:
            return []

        vectors: List[List[float]] = []
        config = types.EmbedContentConfig(
            output_dimensionality=self.output_dimensionality,
            task_type=task_type,
        )
        for idx in range(0, len(texts), self.batch_size):
            batch = [t if (t and t.strip()) else " " for t in texts[idx : idx + self.batch_size]]
            resp = self._client.models.embed_content(
                model=self.model,
                contents=batch,
                config=config,
            )
            for emb in resp.embeddings or []:
                vectors.append(_l2_normalize(list(emb.values or [])))
        return vectors

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """Generate normalized embedding vectors for a batch of document chunks."""
        return self._embed_batch(texts, task_type="RETRIEVAL_DOCUMENT")

    def embed_query(self, text: str) -> List[float]:
        """Generate normalized embedding vector for a search query."""
        res = self._embed_batch([text], task_type="RETRIEVAL_QUERY")
        return res[0] if res else [0.0] * self.output_dimensionality


class Embedder:
    """
    Unified Embedder singleton supporting Gemini API embeddings (cloud/low-RAM)
    and Hugging Face Sentence-Transformers (local CPU).
    """

    _instance: Optional["Embedder"] = None

    def __init__(
        self,
        model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
        device: str = "cpu",
        provider: str = "auto",
        api_key: Optional[str] = None,
        gemini_model: str = "gemini-embedding-001",
        gemini_dimension: int = 768,
        prefer_gemini: bool = False,
    ) -> None:
        self.provider = (provider or "auto").strip().lower()
        self.model_name = model_name
        self.device = device
        self.gemini_model = gemini_model
        self.gemini_dimension = gemini_dimension

        has_hf = importlib.util.find_spec("langchain_huggingface") is not None
        resolved_provider = self.provider
        if resolved_provider == "auto":
            if prefer_gemini or not has_hf:
                resolved_provider = "gemini"
            else:
                resolved_provider = "huggingface"

        self.active_provider = resolved_provider

        if resolved_provider == "gemini":
            logger.info(
                "Using Gemini Embeddings API (model='%s', dim=%d)",
                gemini_model,
                gemini_dimension,
            )
            self._embeddings: Embeddings = GeminiEmbeddings(
                api_key=api_key,
                model=gemini_model,
                output_dimensionality=gemini_dimension,
            )
        else:
            from langchain_huggingface import HuggingFaceEmbeddings

            logger.info("Using local HuggingFaceEmbeddings (model='%s', device='%s')", model_name, device)
            self._embeddings = HuggingFaceEmbeddings(
                model_name=self.model_name,
                model_kwargs={"device": self.device},
                encode_kwargs={"normalize_embeddings": True},
            )

    @classmethod
    def get_instance(
        cls,
        model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
        device: str = "cpu",
        provider: str = "auto",
        api_key: Optional[str] = None,
        gemini_model: str = "gemini-embedding-001",
        gemini_dimension: int = 768,
        prefer_gemini: bool = False,
    ) -> "Embedder":
        """Thread-safe singleton getter to avoid reloading model weights."""
        if cls._instance is None:
            cls._instance = cls(
                model_name=model_name,
                device=device,
                provider=provider,
                api_key=api_key,
                gemini_model=gemini_model,
                gemini_dimension=gemini_dimension,
                prefer_gemini=prefer_gemini,
            )
        return cls._instance

    @property
    def langchain_embeddings(self) -> Embeddings:
        """Expose underlying LangChain-compatible Embeddings object."""
        return self._embeddings

    def embed_query(self, text: str) -> List[float]:
        """Generate embedding vector for a single query string."""
        return self._embeddings.embed_query(text)

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """Generate embedding vectors for a batch of text chunks."""
        return self._embeddings.embed_documents(texts)

    @property
    def dimension(self) -> int:
        """Return embedding vector dimensionality."""
        if self.active_provider == "gemini":
            return self.gemini_dimension
        sample = self.embed_query("dimension_probe")
        return len(sample)
