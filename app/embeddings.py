import logging
import os
import time
from typing import Any

import numpy as np
import requests

logger = logging.getLogger(__name__)

_JINA_EMBED_URL = "https://api.jina.ai/v1/embeddings"


def _normalize_vectors(arr: np.ndarray) -> list[list[float]]:
    if arr.ndim == 3:
        arr = arr.mean(axis=1)
    elif arr.ndim == 1:
        arr = arr.reshape(1, -1)

    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms = np.where(norms == 0, 1.0, norms)
    normalized = arr / norms
    return normalized.astype(float).tolist()


class LocalSentenceTransformerEmbeddings:
    """Direct local SentenceTransformer embedder (all-MiniLM-L6-v2, 384-dim)."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        from sentence_transformers import SentenceTransformer

        clean_name = (model_name or "all-MiniLM-L6-v2").strip()
        try:
            self.model = SentenceTransformer(clean_name, local_files_only=True)
        except Exception:
            logger.info(f"Local embedding cache miss for '{clean_name}'; downloading from HuggingFace...")
            self.model = SentenceTransformer(clean_name)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        clean = [str(t or "") for t in texts]
        if not clean:
            return []
        vecs = self.model.encode(clean, normalize_embeddings=True)
        return vecs.tolist()

    def embed_query(self, text: str) -> list[float]:
        vec = self.model.encode([str(text or "")], normalize_embeddings=True)[0]
        return vec.tolist()


class JinaEmbeddings:
    """Optional hosted Jina AI embedder for 512MB cloud deploys (set USE_JINA_EMBEDDINGS=true)."""

    def __init__(
        self,
        model_name: str = "jina-embeddings-v3",
        dimensions: int = 384,
        timeout: float = 30.0,
        batch_size: int = 16,
    ):
        env_model = (os.getenv("JINA_EMBED_MODEL") or "").strip()
        candidate = env_model or (model_name or "").strip()
        self.model_name = candidate if candidate.startswith("jina-") else "jina-embeddings-v3"
        self.dimensions = int(os.getenv("EMBEDDING_DIM", str(dimensions)))
        self.timeout = timeout
        self.batch_size = max(1, int(batch_size))

    @staticmethod
    def _get_api_key() -> str:
        val = (os.getenv("JINA_API_KEY") or "").strip()
        if val:
            return val
        raise RuntimeError(
            "JINA_API_KEY is not set. Sign up free (no card required) at https://jina.ai/ and set JINA_API_KEY."
        )

    def _post_with_retry(self, payload: dict[str, Any]) -> dict[str, Any]:
        api_key = self._get_api_key()
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        last_error = ""
        for attempt in range(3):
            resp = requests.post(_JINA_EMBED_URL, headers=headers, json=payload, timeout=self.timeout)
            if resp.status_code == 429 and attempt < 2:
                wait_sec = 2.0 * (attempt + 1)
                logger.warning(f"Jina embedding rate limit (429); retrying in {wait_sec:.0f}s...")
                time.sleep(wait_sec)
                continue
            if resp.status_code >= 400:
                last_error = f"Jina Embedding API error ({resp.status_code}): {resp.text[:300]}"
                raise RuntimeError(last_error)
            return resp.json()
        raise RuntimeError(last_error or "Jina Embedding API rate limited (429).")

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        clean_texts = [str(t or "").strip() or " " for t in texts]
        if not clean_texts:
            return []
        all_vectors: list[list[float]] = []

        for start in range(0, len(clean_texts), self.batch_size):
            batch = clean_texts[start : start + self.batch_size]
            payload = {
                "model": self.model_name,
                "task": "retrieval.passage",
                "dimensions": self.dimensions,
                "input": batch,
            }
            data = self._post_with_retry(payload)
            items = sorted(data.get("data") or [], key=lambda x: x.get("index", 0))
            raw_vecs = [item["embedding"] for item in items]
            if len(raw_vecs) != len(batch):
                raise RuntimeError(f"Jina API returned {len(raw_vecs)} vectors for {len(batch)} inputs.")
            arr = np.asarray(raw_vecs, dtype=np.float32)
            all_vectors.extend(_normalize_vectors(arr))
        return all_vectors

    def embed_query(self, text: str) -> list[float]:
        payload = {
            "model": self.model_name,
            "task": "retrieval.query",
            "dimensions": self.dimensions,
            "input": [str(text or "").strip() or " "],
        }
        data = self._post_with_retry(payload)
        items = data.get("data") or []
        if not items or not items[0].get("embedding"):
            raise RuntimeError("Jina API returned empty embedding values.")
        arr = np.asarray([items[0]["embedding"]], dtype=np.float32)
        return _normalize_vectors(arr)[0]

# ---------------------------------------------------------------------------
# Commented Out Alternative: Google Gemini Embeddings (Requires linked billing)
# Model: models/gemini-embedding-001 (outputDimensionality=384)
# ---------------------------------------------------------------------------
# _GEMINI_EMBED_URL = "https://generativelanguage.googleapis.com/v1beta/{model}:embedContent"
# _GEMINI_BATCH_EMBED_URL = "https://generativelanguage.googleapis.com/v1beta/{model}:batchEmbedContents"
#
# class GeminiEmbeddings:
#     def __init__(self, model_name: str = "models/gemini-embedding-001", output_dimensionality: int = 384, timeout: float = 30.0, batch_size: int = 16):
#         self.model_name = model_name
#         self.output_dimensionality = output_dimensionality
#         self.timeout = timeout
#         self.batch_size = batch_size
#
#     def embed_documents(self, texts: list[str]) -> list[list[float]]:
#         api_key = os.getenv("GEMINI_API_KEY", "").strip()
#         headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
#         url = _GEMINI_BATCH_EMBED_URL.format(model=self.model_name)
#         all_vectors: list[list[float]] = []
#         for start in range(0, len(texts), self.batch_size):
#             batch = texts[start : start + self.batch_size]
#             payload = {
#                 "requests": [
#                     {
#                         "model": self.model_name,
#                         "content": {"parts": [{"text": str(t or "").strip() or " "}]},
#                         "taskType": "RETRIEVAL_DOCUMENT",
#                         "outputDimensionality": self.output_dimensionality,
#                     }
#                     for t in batch
#                 ]
#             }
#             resp = requests.post(url, headers=headers, json=payload, timeout=self.timeout)
#             resp.raise_for_status()
#             raw_vecs = [item["values"] for item in resp.json().get("embeddings", [])]
#             all_vectors.extend(_normalize_vectors(np.asarray(raw_vecs, dtype=np.float32)))
#         return all_vectors
#
#     def embed_query(self, text: str) -> list[float]:
#         api_key = os.getenv("GEMINI_API_KEY", "").strip()
#         headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
#         url = _GEMINI_EMBED_URL.format(model=self.model_name)
#         payload = {
#             "model": self.model_name,
#             "content": {"parts": [{"text": str(text or "").strip() or " "}]},
#             "taskType": "RETRIEVAL_QUERY",
#             "outputDimensionality": self.output_dimensionality,
#         }
#         resp = requests.post(url, headers=headers, json=payload, timeout=self.timeout)
#         resp.raise_for_status()
#         values = resp.json()["embedding"]["values"]
#         return _normalize_vectors(np.asarray([values], dtype=np.float32))[0]


def get_embeddings(model_name: str = "all-MiniLM-L6-v2"):
    """Return local SentenceTransformer embeddings by default (set USE_JINA_EMBEDDINGS=true for Jina API)."""
    if os.getenv("USE_JINA_EMBEDDINGS", "false").strip().lower() == "true":
        return JinaEmbeddings(model_name="jina-embeddings-v3")
    # if os.getenv("GEMINI_API_KEY", "").strip():
    #     return GeminiEmbeddings()
    return LocalSentenceTransformerEmbeddings(model_name=model_name)
