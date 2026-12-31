import logging
import os
import re
import numpy as np
from dotenv import load_dotenv
from rank_bm25 import BM25Okapi
from . import constant as CONSTANT
from . import get_vector_client
from .embeddings import get_embeddings

load_dotenv()

logger = logging.getLogger(__name__)

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does",
    "for", "from", "had", "has", "have", "how", "i", "in", "is", "it", "its",
    "me", "my", "of", "on", "or", "our", "tell", "that", "the", "their",
    "them", "there", "these", "they", "this", "to", "us", "was", "we",
    "were", "what", "when", "where", "which", "who", "why", "will", "with",
    "you", "your",
}


class HybridRetrieval:
    def __init__(self, collection_name: str = CONSTANT.VECTOR_COLLECTION, model_name: str = "all-MiniLM-L6-v2", reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"):
        """Initializes dense embeddings, Pinecone Cloud vector store, BM25 index, and optional CrossEncoder reranker."""
        logger.info(f"Loading QueryEmbedding: {model_name}...")
        self.embedding = self._load_embeddings(model_name)
        logger.info("Connecting to Pinecone Cloud vector store...")
        self.collection_name = collection_name
        self.client = get_vector_client()
        self.collection = self.client.get_or_create_collection(name=self.collection_name)

        self.corpus_texts = []
        self.corpus_ids = []
        self.corpus_metadatas = []
        self.bm25_index = None
        try:
            self._bm25_search_index()
        except Exception as exc:
            logger.warning(f"Initial Pinecone BM25 index sync skipped ({exc}); continuing without local BM25 cache.")

        self.reranker = self._load_reranker(reranker_model)

    def _load_embeddings(self, model_name: str):
        return get_embeddings(model_name)

    def _load_reranker(self, reranker_model: str):
        if os.getenv("ENABLE_LOCAL_RERANKER", "false").strip().lower() != "true":
            logger.info("Using lightweight BM25 + RRF ranking (local CrossEncoder disabled).")
            return None
        logger.info(f"Loading Reranker: {reranker_model}...")
        try:
            from sentence_transformers import CrossEncoder
            return CrossEncoder(reranker_model, local_files_only=True)
        except Exception:
            try:
                from sentence_transformers import CrossEncoder
                return CrossEncoder(reranker_model)
            except Exception as exc:
                logger.warning(f"CrossEncoder unavailable ({exc}); falling back to RRF ranking.")
                return None

    def _tokenize(self, text: str) -> list[str]:
        tokens = re.findall(r"[a-z0-9]+(?:[._-][a-z0-9]+)*", (text or "").lower())
        return [tok for tok in tokens if tok not in _STOPWORDS and len(tok) > 1]

    def _build_bm25_text(self, text: str, metadata: dict) -> str:
        if not metadata:
            return text
        meta_parts = [
            str(metadata.get(k, "") or "").strip()
            for k in ("document_title", "chapter", "section", "subsection", "heading", "title", "page_or_slide")
        ]
        prefix = " ".join(part for part in meta_parts if part)
        return f"{prefix}\n{text}" if prefix else text

    def _format_rerank_text(self, text: str, metadata: dict) -> str:
        if not metadata:
            return text
        parts = []
        for k in ("document_title", "chapter", "section", "subsection", "heading"):
            val = str(metadata.get(k, "") or "").strip()
            if val and val not in parts:
                parts.append(val)
        return f"[{' > '.join(parts)}]\n{text}" if parts else text

    def _matches_filters(self, metadata: dict, filters: dict) -> bool:
        if not filters:
            return True
        for key, expected in filters.items():
            actual = metadata.get(key)
            if isinstance(expected, dict):
                if "$in" in expected and actual not in expected["$in"]:
                    return False
                if "$eq" in expected and actual != expected["$eq"]:
                    return False
                if "$ne" in expected and actual == expected["$ne"]:
                    return False
            elif actual != expected:
                return False
        return True

    def _bm25_search_index(self):
        """Sync Pinecone Cloud documents and metadata into in-memory BM25."""
        total_count = self.collection.count()
        if total_count <= 0:
            self.corpus_texts = []
            self.corpus_ids = []
            self.corpus_metadatas = []
            self.bm25_index = None
            return

        data = self.collection.get(limit=total_count, include=["documents", "metadatas"])
        if data and data.get("documents"):
            self.corpus_texts = data["documents"]
            self.corpus_ids = data["ids"]
            self.corpus_metadatas = data["metadatas"] if data.get("metadatas") else [{}] * len(self.corpus_texts)

            tokenized_corpus = [
                self._tokenize(self._build_bm25_text(doc, meta or {}))
                for doc, meta in zip(self.corpus_texts, self.corpus_metadatas)
            ]
            self.bm25_index = BM25Okapi(tokenized_corpus)
        else:
            self.bm25_index = None

    def refresh_index(self):
        """Re-syncs collection handle and BM25 index after new documents are ingested."""
        self.collection = self.client.get_or_create_collection(name=self.collection_name)
        self._bm25_search_index()

    def add_documents(self, documents: list[str], ids: list[str], metadatas: list[dict] = None):
        """Adds documents to both Pinecone Cloud and the BM25 index."""
        use_integrated = False
        try:
            use_integrated = bool(getattr(self.collection, "uses_integrated_embed", False))
        except Exception:
            use_integrated = False
        doc_embeddings = None if use_integrated else self.embedding.embed_documents(documents)
        self.collection.add(documents=documents, embeddings=doc_embeddings, ids=ids, metadatas=metadatas)
        self._bm25_search_index()

    def search_dense(self, query: str, top_k: int = 6, filters: dict = None) -> list[dict]:
        """Runs semantic vector search against Pinecone Cloud."""
        try:
            total_count = self.collection.count()
            use_integrated = bool(getattr(self.collection, "uses_integrated_embed", False))
        except Exception as exc:
            logger.warning(f"Pinecone vector store unavailable ({exc}); skipping dense search.")
            return []
        if total_count <= 0 or top_k <= 0:
            return []

        query_embedding = None
        if not use_integrated:
            try:
                query_embedding = self.embedding.embed_query(query)
            except Exception as exc:
                logger.warning(f"Dense embedding unavailable ({exc}); falling back to BM25 sparse search.")
                return []
        query_kwargs = {
            "n_results": min(top_k, total_count),
            "query_text": query,
        }
        if query_embedding is not None:
            query_kwargs["query_embeddings"] = [query_embedding]
        if filters:
            # Wrap multi-key filters with $and for consistent vector-store filtering
            if len(filters) > 1 and not any(k.startswith("$") for k in filters):
                query_kwargs["where"] = {"$and": [{k: v} for k, v in filters.items()]}
            else:
                query_kwargs["where"] = filters

        try:
            results = self.collection.query(**query_kwargs)
        except Exception as exc:
            logger.warning(f"Pinecone dense query failed ({exc}); falling back to BM25 sparse search.")
            return []

        dense_result = []
        if results.get("ids") and results["ids"][0]:
            for doc_id, text, dist, meta in zip(results["ids"][0], results["documents"][0], results["distances"][0], results["metadatas"][0]):
                dense_result.append({
                    "id": doc_id,
                    "text": text,
                    "source": meta if isinstance(meta, dict) else {},
                })
        return dense_result

    def search_sparse(self, query: str, top_k: int = 2, filters: dict = None) -> list[dict]:
        """Runs metadata-aware lexical keyword search via BM25."""
        if not self.bm25_index or top_k <= 0:
            return []

        tokenized_query = self._tokenize(query)
        if not tokenized_query:
            return []

        scores = self.bm25_index.get_scores(tokenized_query)
        top_indices = np.argsort(scores)[::-1]

        sparse_result = []
        for idx in top_indices:
            score = float(scores[idx])
            if score <= 0:
                break
            meta = self.corpus_metadatas[idx] or {}
            if filters and not self._matches_filters(meta, filters):
                continue
            sparse_result.append({
                "id": self.corpus_ids[idx],
                "text": self.corpus_texts[idx],
                "source": meta,
            })
            if len(sparse_result) >= top_k:
                break
        return sparse_result

    def _rrf_fuse(self, dense_results: list[dict], sparse_results: list[dict], rrf_k: int = 60) -> list[dict]:
        """Combines dense and sparse results using Reciprocal Rank Fusion."""
        rrf_scores = {}
        hits_by_id = {}

        for rank, hit in enumerate(dense_results, start=1):
            doc_id = hit["id"]
            rrf_scores[doc_id] = rrf_scores.get(doc_id, 0.0) + 1.0 / (rrf_k + rank)
            hits_by_id[doc_id] = hit

        for rank, hit in enumerate(sparse_results, start=1):
            doc_id = hit["id"]
            rrf_scores[doc_id] = rrf_scores.get(doc_id, 0.0) + 1.0 / (rrf_k + rank)
            if doc_id not in hits_by_id:
                hits_by_id[doc_id] = hit

        fused = []
        for doc_id, score in sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True):
            hit = hits_by_id[doc_id]
            fused.append({
                "id": hit["id"],
                "text": hit["text"],
                "source": hit["source"],
                "rrf_score": round(score, 6),
            })
        return fused

    def _rerank(self, query: str, candidates: list[dict], score_threshold: float = None) -> list[dict]:
        """Reranks fused candidates using CrossEncoder."""
        if not candidates or self.reranker is None:
            return candidates

        pairs = [(query, self._format_rerank_text(h["text"], h.get("source"))) for h in candidates]
        scores = self.reranker.predict(pairs)

        reranked = []
        for hit, score in zip(candidates, scores):
            rerank_score = round(float(score), 4)
            if score_threshold is not None and rerank_score < score_threshold:
                continue
            reranked.append({
                "id": hit["id"],
                "text": hit["text"],
                "source": hit["source"],
                "rrf_score": hit["rrf_score"],
                "rerank_score": rerank_score,
            })

        reranked.sort(key=lambda x: (x["rerank_score"], x["rrf_score"]), reverse=True)
        return reranked

    def _format_result(self, hit: dict) -> dict:
        meta = hit.get("source") if isinstance(hit.get("source"), dict) else {}
        return {"title": meta.get("title") or meta.get("document_title") or "", "chapter": meta.get("chapter") or "", "heading": meta.get("heading") or meta.get("section") or "", "content": (hit.get("text") or "").strip(), "source_url": meta.get("source_url") or ""}

    def hybrid_search(self, query: str, top_k: int = 10, filters: dict = None, score_threshold: float = None) -> list[dict]:
        """Runs dense + BM25 search, fuses via RRF, reranks with CrossEncoder, and returns formatted LMS fields."""
        if not query or not query.strip() or top_k <= 0:
            return []

        candidate_k = max(top_k * 3, 15)
        dense_results = self.search_dense(query, top_k=candidate_k, filters=filters)
        sparse_results = self.search_sparse(query, top_k=candidate_k, filters=filters)

        fused = self._rrf_fuse(dense_results, sparse_results)[:20]
        reranked = self._rerank(query, fused, score_threshold=score_threshold)
        return [self._format_result(hit) for hit in reranked[:top_k]]


if __name__ == "__main__":
    import json
    logging.basicConfig(level=logging.INFO)
    retriever = HybridRetrieval()
    query = "what is switching?"
    results = retriever.hybrid_search(query, top_k=13)
    if not results:
        print(f"No results found in collection '{retriever.collection_name}' (count={retriever.collection.count()}).")
    else:
        print(json.dumps(results, indent=2))
