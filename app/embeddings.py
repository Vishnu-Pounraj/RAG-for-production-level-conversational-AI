import logging
import os
from typing import Any

import numpy as np
import requests

logger = logging.getLogger(__name__)

_HF_MODEL_ALIASES = {
    "all-MiniLM-L6-v2": "sentence-transformers/all-MiniLM-L6-v2",
}
_HF_ROUTER_URL = "https://router.huggingface.co/hf-inference/models/{repo_id}/pipeline/feature-extraction"


def _resolve_repo_id(model_name: str) -> str:
    clean = (model_name or "all-MiniLM-L6-v2").strip()
    if clean in _HF_MODEL_ALIASES:
        return _HF_MODEL_ALIASES[clean]
    if "/" not in clean:
        return f"sentence-transformers/{clean}"
    return clean


def _normalize_vectors(arr: np.ndarray) -> list[list[float]]:
    if arr.ndim == 3:
        # Token-level output (batch, tokens, dim) -> mean-pool into sentence vectors
        arr = arr.mean(axis=1)
    elif arr.ndim == 1:
        arr = arr.reshape(1, -1)

    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms = np.where(norms == 0, 1.0, norms)
    normalized = arr / norms
    return normalized.astype(float).tolist()


class HFRouterEmbeddings:
    """Lightweight Hugging Face Router API embedder compatible with 384-dim sentence-transformers vectors."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2", timeout: float = 30.0, batch_size: int = 32):
        self.model_name = model_name
        self.repo_id = _resolve_repo_id(model_name)
        self.endpoint_url = _HF_ROUTER_URL.format(repo_id=self.repo_id)
        self.timeout = timeout
        self.batch_size = max(1, int(batch_size))

    @staticmethod
    def _get_token() -> str:
        for env_key in ("HF_TOKEN", "HF_API_KEY", "HUGGINGFACEHUB_API_TOKEN"):
            val = (os.getenv(env_key) or "").strip()
            if val:
                return val
        raise RuntimeError(
            "HF_TOKEN is not set. Create a free Read token at huggingface.co/settings/tokens and set HF_TOKEN."
        )

    def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        token = self._get_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "inputs": texts,
            "options": {"wait_for_model": True},
        }
        resp = requests.post(self.endpoint_url, headers=headers, json=payload, timeout=self.timeout)
        if resp.status_code >= 400:
            raise RuntimeError(f"HF Router API error ({resp.status_code}): {resp.text[:300]}")
        data = resp.json()
        if isinstance(data, dict) and data.get("error"):
            raise RuntimeError(f"HF Router API returned error: {data['error']}")
        arr = np.asarray(data, dtype=np.float32)
        return _normalize_vectors(arr)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        clean_texts = [str(t or "") for t in texts]
        if not clean_texts:
            return []
        all_vectors: list[list[float]] = []
        for start in range(0, len(clean_texts), self.batch_size):
            batch = clean_texts[start : start + self.batch_size]
            all_vectors.extend(self._embed_batch(batch))
        return all_vectors

    def embed_query(self, text: str) -> list[float]:
        vectors = self._embed_batch([str(text or "")])
        return vectors[0]


def get_embeddings(model_name: str = "all-MiniLM-L6-v2"):
    """Return HF Router API embeddings by default, or local HuggingFaceEmbeddings only when explicitly enabled."""
    use_api = os.getenv("USE_HF_ROUTER_EMBEDDINGS", "true").strip().lower() != "false"
    if use_api:
        return HFRouterEmbeddings(model_name=model_name)

    from langchain_huggingface import HuggingFaceEmbeddings

    try:
        return HuggingFaceEmbeddings(
            model_name=model_name,
            model_kwargs={"local_files_only": True},
            encode_kwargs={"normalize_embeddings": True},
        )
    except Exception:
        return HuggingFaceEmbeddings(model_name=model_name, encode_kwargs={"normalize_embeddings": True})
