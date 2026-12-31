import logging
import os
import re
import time
from typing import Any

from pinecone import Pinecone, ServerlessSpec
from pinecone.models.documents.score_by import DenseVectorQuery, EmbedQuery

from . import constant as CONSTANT

logger = logging.getLogger(__name__)

_TEXT_META_KEY = "_text"
_MAX_METADATA_TEXT_CHARS = 32000
_UPSERT_BATCH_SIZE = 100
_DOC_UPSERT_BATCH_SIZE = 90
_FETCH_BATCH_SIZE = 100
_DELETE_BATCH_SIZE = 500

_vector_client = None


def _normalize_index_name(raw_name: str | None) -> str:
    """Normalize a collection/index name to Pinecone's lowercase alphanumeric-hyphen rules (<=45 chars)."""
    base = re.sub(r"[^a-z0-9-]+", "-", (raw_name or CONSTANT.PINECONE_INDEX_NAME).strip().lower()).strip("-")
    base = re.sub(r"-{2,}", "-", base)[:45].strip("-")
    return base or "vk-collection-v0"


def _sanitize_metadata(meta: dict[str, Any] | None, text: str | None = None, text_key: str = _TEXT_META_KEY) -> dict[str, Any]:
    """Sanitize metadata for Pinecone (primitives/list[str] only, no None) and attach chunk text."""
    clean: dict[str, Any] = {}
    if isinstance(meta, dict):
        for key, val in meta.items():
            if val is None:
                continue
            k = str(key)
            if isinstance(val, (bool, int, float, str)):
                clean[k] = val
            elif isinstance(val, (list, tuple)):
                str_items = [str(item) for item in val if item is not None]
                if str_items:
                    clean[k] = str_items
            else:
                clean[k] = str(val)
    if text is not None:
        clean[text_key] = (str(text).strip() or " ")[:_MAX_METADATA_TEXT_CHARS]
    return clean


def _extract_text_and_meta(raw_meta: dict[str, Any] | None, doc_text_field: str = "chunk_text") -> tuple[str, dict[str, Any]]:
    """Split stored chunk text from clean metadata dictionary."""
    if not isinstance(raw_meta, dict):
        return "", {}
    meta_copy = dict(raw_meta)
    meta_copy.pop("_id", None)
    meta_copy.pop("_score", None)
    text = str(
        meta_copy.pop(_TEXT_META_KEY, None)
        or meta_copy.pop(doc_text_field, None)
        or meta_copy.pop("text", "")
        or ""
    )
    return text, meta_copy


def _normalize_filter(where: dict[str, Any] | None) -> dict[str, Any] | None:
    """Translate Chroma-style where filters into Pinecone metadata filter syntax."""
    if not where or not isinstance(where, dict):
        return None
    normalized: dict[str, Any] = {}
    for key, val in where.items():
        if key in ("$and", "$or") and isinstance(val, list):
            items = [item for item in (_normalize_filter(v) for v in val) if item]
            if items:
                normalized[key] = items
        elif isinstance(val, dict):
            normalized[key] = val
        elif isinstance(val, (list, tuple)):
            normalized[key] = {"$in": list(val)}
        elif val is not None:
            normalized[key] = {"$eq": val}
    return normalized or None


def _matches_local_filter(meta: dict[str, Any], where: dict[str, Any] | None) -> bool:
    """Evaluate a Chroma/Pinecone-style filter dictionary against a metadata dict."""
    if not where:
        return True
    for key, expected in where.items():
        if key == "$and" and isinstance(expected, list):
            if not all(_matches_local_filter(meta, clause) for clause in expected):
                return False
            continue
        if key == "$or" and isinstance(expected, list):
            if not any(_matches_local_filter(meta, clause) for clause in expected):
                return False
            continue

        actual = meta.get(key)
        if isinstance(expected, dict):
            if "$eq" in expected and actual != expected["$eq"]:
                return False
            if "$ne" in expected and actual == expected["$ne"]:
                return False
            if "$in" in expected and actual not in expected["$in"]:
                return False
            if "$nin" in expected and actual in expected["$nin"]:
                return False
        elif isinstance(expected, (list, tuple)):
            if actual not in expected:
                return False
        elif actual != expected:
            return False
    return True


def _extract_attr_or_key(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _is_not_found_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "404" in msg or "not found" in msg or "notfound" in type(exc).__name__.lower()


class PineconeCollection:
    """Collection-compatible adapter supporting both Pinecone Vector Indexes and Document Schema Indexes."""

    def __init__(self, client: "PineconeVectorClient", namespace: str, dimension: int = CONSTANT.EMBEDDING_DIM):
        self._client = client
        self.name = namespace
        self.namespace = namespace
        self.dimension = dimension

    def _index(self):
        return self._client._ensure_index()

    @property
    def uses_integrated_embed(self) -> bool:
        self._index()
        return bool(self._client.is_document_index and self._client.doc_embed_field)

    def count(self) -> int:
        stats = self._index().describe_index_stats()
        namespaces = _extract_attr_or_key(stats, "namespaces", {}) or {}
        ns_entry = namespaces.get(self.namespace)
        if ns_entry is None:
            return 0
        return int(_extract_attr_or_key(ns_entry, "vector_count", 0) or 0)

    def add(
        self,
        ids: list[str],
        documents: list[str] | None = None,
        metadatas: list[dict[str, Any]] | None = None,
        embeddings: list[list[float]] | None = None,
    ) -> None:
        if not ids:
            return

        index = self._index()
        docs = documents if documents is not None else [""] * len(ids)
        metas = metadatas if metadatas is not None else [{}] * len(ids)

        prev_count = 0
        try:
            prev_count = self.count()
        except Exception:
            prev_count = 0

        if self._client.is_document_index:
            text_field = self._client.doc_text_field
            vec_field = self._client.doc_vector_field
            records: list[dict[str, Any]] = []
            for idx_pos, (vid, doc, meta) in enumerate(zip(ids, docs, metas)):
                rec = _sanitize_metadata(meta, doc, text_key=text_field)
                rec["_id"] = str(vid)
                if vec_field and embeddings and idx_pos < len(embeddings):
                    rec[vec_field] = [float(v) for v in embeddings[idx_pos]]
                records.append(rec)

            for start in range(0, len(records), _DOC_UPSERT_BATCH_SIZE):
                batch = records[start : start + _DOC_UPSERT_BATCH_SIZE]
                index.documents.upsert(namespace=self.namespace, documents=batch)
        else:
            if not embeddings or len(embeddings) != len(ids):
                raise ValueError("Embeddings matching ids length must be provided for Pinecone vector upsert.")
            records = []
            for vid, emb, doc, meta in zip(ids, embeddings, docs, metas):
                records.append({
                    "id": str(vid),
                    "values": [float(v) for v in emb],
                    "metadata": _sanitize_metadata(meta, doc, text_key=_TEXT_META_KEY),
                })

            for start in range(0, len(records), _UPSERT_BATCH_SIZE):
                batch = records[start : start + _UPSERT_BATCH_SIZE]
                index.upsert(vectors=batch, namespace=self.namespace)

        # Pinecone Serverless stats can lag briefly after initial upsert; wait up to 5s if namespace was empty
        if prev_count == 0:
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                try:
                    if self.count() > 0:
                        break
                except Exception:
                    break
                time.sleep(0.5)

    def query(
        self,
        query_embeddings: list[list[float]] | None = None,
        n_results: int = 6,
        where: dict[str, Any] | None = None,
        query_text: str | None = None,
    ) -> dict[str, list[list[Any]]]:
        if n_results <= 0:
            return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}

        index = self._index()
        if self._client.is_document_index:
            score_by = []
            clean_query = (query_text or "").strip()
            if self._client.doc_embed_field and clean_query:
                score_by.append(EmbedQuery(field=self._client.doc_embed_field, query=clean_query))
            elif self._client.doc_vector_field and query_embeddings:
                score_by.append(
                    DenseVectorQuery(
                        field=self._client.doc_vector_field,
                        values=[float(v) for v in query_embeddings[0]],
                    )
                )
            if not score_by:
                return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}

            try:
                resp = index.documents.search(
                    namespace=self.namespace,
                    score_by=score_by,
                    top_k=max(1, int(n_results)),
                    include_fields=["*"],
                    filter=_normalize_filter(where),
                )
            except Exception as exc:
                if _is_not_found_error(exc):
                    return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}
                raise

            matches = _extract_attr_or_key(resp, "matches", []) or []
            out_ids: list[str] = []
            out_docs: list[str] = []
            out_metas: list[dict[str, Any]] = []
            out_dists: list[float] = []
            for match in matches:
                raw_dict = match.to_dict() if hasattr(match, "to_dict") else dict(match)
                vid = str(_extract_attr_or_key(match, "id", None) or raw_dict.get("_id") or "")
                score = float(_extract_attr_or_key(match, "score", None) or raw_dict.get("_score") or 0.0)
                text, clean_meta = _extract_text_and_meta(raw_dict, doc_text_field=self._client.doc_text_field)
                out_ids.append(vid)
                out_docs.append(text)
                out_metas.append(clean_meta)
                out_dists.append(round(1.0 - score, 6))

            return {
                "ids": [out_ids],
                "documents": [out_docs],
                "metadatas": [out_metas],
                "distances": [out_dists],
            }

        if not query_embeddings:
            return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}

        query_vec = [float(v) for v in query_embeddings[0]]
        resp = index.query(
            vector=query_vec,
            top_k=max(1, int(n_results)),
            namespace=self.namespace,
            filter=_normalize_filter(where),
            include_metadata=True,
        )
        matches = _extract_attr_or_key(resp, "matches", []) or []
        out_ids = []
        out_docs = []
        out_metas = []
        out_dists = []

        for match in matches:
            vid = str(_extract_attr_or_key(match, "id", ""))
            score = float(_extract_attr_or_key(match, "score", 0.0) or 0.0)
            raw_meta = _extract_attr_or_key(match, "metadata", {}) or {}
            text, clean_meta = _extract_text_and_meta(raw_meta, doc_text_field=self._client.doc_text_field)
            out_ids.append(vid)
            out_docs.append(text)
            out_metas.append(clean_meta)
            out_dists.append(round(1.0 - score, 6))

        return {
            "ids": [out_ids],
            "documents": [out_docs],
            "metadatas": [out_metas],
            "distances": [out_dists],
        }

    def _list_all_ids(self) -> list[str]:
        index = self._index()
        all_ids: list[str] = []
        if self._client.is_document_index:
            try:
                for doc in index.documents.list(namespace=self.namespace, limit=100):
                    vid = _extract_attr_or_key(doc, "id", None) or _extract_attr_or_key(doc, "_id", None)
                    if vid:
                        all_ids.append(str(vid))
            except Exception as exc:
                if _is_not_found_error(exc):
                    return []
                raise
            return all_ids

        for page in index.list(namespace=self.namespace, limit=100):
            vectors = _extract_attr_or_key(page, "vectors", None)
            if vectors is None and isinstance(page, list):
                vectors = page
            for item in vectors or []:
                vid = item if isinstance(item, str) else _extract_attr_or_key(item, "id", None)
                if vid:
                    all_ids.append(str(vid))
        return all_ids

    def _fetch_batch_records(self, batch_ids: list[str]) -> dict[str, dict[str, Any]]:
        index = self._index()
        if self._client.is_document_index:
            try:
                resp = index.documents.fetch(namespace=self.namespace, ids=batch_ids)
            except Exception as exc:
                if _is_not_found_error(exc):
                    return {}
                raise
            docs_map = _extract_attr_or_key(resp, "documents", {}) or {}
            out: dict[str, dict[str, Any]] = {}
            for vid, doc_obj in docs_map.items():
                out[str(vid)] = doc_obj.to_dict() if hasattr(doc_obj, "to_dict") else dict(doc_obj)
            return out

        resp = index.fetch(ids=batch_ids, namespace=self.namespace)
        vectors_map = _extract_attr_or_key(resp, "vectors", {}) or {}
        out = {}
        for vid, vec_obj in vectors_map.items():
            out[str(vid)] = dict(_extract_attr_or_key(vec_obj, "metadata", {}) or {})
        return out

    def get(
        self,
        ids: list[str] | None = None,
        where: dict[str, Any] | None = None,
        limit: int | None = None,
        offset: int = 0,
        include: list[str] | None = None,
    ) -> dict[str, list[Any]]:
        index = self._index()
        include_set = set(include) if include is not None else {"documents", "metadatas"}

        # Fast O(1) existence probe (used by roadmap node lookups)
        if ids is None and where and limit == 1 and offset == 0 and not include_set:
            if self._client.is_document_index:
                if self._client.doc_embed_field:
                    try:
                        resp = index.documents.search(
                            namespace=self.namespace,
                            score_by=[EmbedQuery(field=self._client.doc_embed_field, query="topic")],
                            top_k=1,
                            filter=_normalize_filter(where),
                        )
                        matches = _extract_attr_or_key(resp, "matches", []) or []
                        probe_ids = [
                            str(_extract_attr_or_key(m, "id", ""))
                            for m in matches
                            if _extract_attr_or_key(m, "id", "")
                        ]
                        return {"ids": probe_ids, "documents": [], "metadatas": []}
                    except Exception as exc:
                        if _is_not_found_error(exc):
                            return {"ids": [], "documents": [], "metadatas": []}
                        raise
                # Fallback to local filtered scan when no embed field is present on schema
                return self.get(where=where, limit=1, offset=0, include=["metadatas"])

            probe_vec = [1.0] + [0.0] * max(0, self.dimension - 1)
            resp = index.query(
                vector=probe_vec,
                top_k=1,
                namespace=self.namespace,
                filter=_normalize_filter(where),
                include_metadata=False,
            )
            matches = _extract_attr_or_key(resp, "matches", []) or []
            probe_ids = [str(_extract_attr_or_key(m, "id", "")) for m in matches if _extract_attr_or_key(m, "id", "")]
            return {"ids": probe_ids, "documents": [], "metadatas": []}

        candidate_ids = [str(i) for i in ids] if ids is not None else self._list_all_ids()
        if not candidate_ids:
            return {"ids": [], "documents": [], "metadatas": []}

        # When no metadata filter is set, slice candidate IDs before fetching (O(N))
        if not where:
            candidate_ids = candidate_ids[offset : (offset + limit if limit is not None else None)]
            if not candidate_ids:
                return {"ids": [], "documents": [], "metadatas": []}
            if not include_set:
                return {"ids": candidate_ids, "documents": [], "metadatas": []}
            offset = 0
            limit = None

        matched_ids: list[str] = []
        matched_docs: list[str] = []
        matched_metas: list[dict[str, Any]] = []
        skipped = 0

        for start in range(0, len(candidate_ids), _FETCH_BATCH_SIZE):
            batch = candidate_ids[start : start + _FETCH_BATCH_SIZE]
            records_map = self._fetch_batch_records(batch)
            for vid in batch:
                raw_meta = records_map.get(vid)
                if raw_meta is None:
                    continue
                text, clean_meta = _extract_text_and_meta(raw_meta, doc_text_field=self._client.doc_text_field)
                if where and not _matches_local_filter(clean_meta, where):
                    continue
                if skipped < offset:
                    skipped += 1
                    continue
                matched_ids.append(vid)
                if "documents" in include_set:
                    matched_docs.append(text)
                if "metadatas" in include_set:
                    matched_metas.append(clean_meta)
                if limit is not None and len(matched_ids) >= limit:
                    return {
                        "ids": matched_ids,
                        "documents": matched_docs,
                        "metadatas": matched_metas,
                    }

        return {
            "ids": matched_ids,
            "documents": matched_docs,
            "metadatas": matched_metas,
        }

    def delete(self, ids: list[str] | None = None, where: dict[str, Any] | None = None) -> None:
        index = self._index()
        if self._client.is_document_index:
            try:
                if ids:
                    str_ids = [str(i) for i in ids]
                    for start in range(0, len(str_ids), _DELETE_BATCH_SIZE):
                        index.documents.delete(namespace=self.namespace, ids=str_ids[start : start + _DELETE_BATCH_SIZE])
                elif where:
                    index.documents.delete(namespace=self.namespace, filter=_normalize_filter(where))
            except Exception as exc:
                if _is_not_found_error(exc):
                    return
                raise
            return

        target_ids = [str(i) for i in ids] if ids else []
        if not target_ids and where:
            try:
                probe_vec = [1.0] + [0.0] * max(0, self.dimension - 1)
                resp = index.query(
                    vector=probe_vec,
                    top_k=10000,
                    namespace=self.namespace,
                    filter=_normalize_filter(where),
                    include_metadata=False,
                )
                matches = _extract_attr_or_key(resp, "matches", []) or []
                target_ids = [
                    str(_extract_attr_or_key(m, "id", ""))
                    for m in matches
                    if _extract_attr_or_key(m, "id", "")
                ]
            except Exception:
                found = self.get(where=where, include=[])
                target_ids = found.get("ids") or []
        if not target_ids:
            return
        for start in range(0, len(target_ids), _DELETE_BATCH_SIZE):
            batch = target_ids[start : start + _DELETE_BATCH_SIZE]
            index.delete(ids=batch, namespace=self.namespace)


class PineconeVectorClient:
    """Client wrapper managing a Pinecone Serverless index (Vector or Document Schema) and namespaces."""

    def __init__(
        self,
        index_name: str | None = None,
        api_key: str | None = None,
        cloud: str | None = None,
        region: str | None = None,
        dimension: int | None = None,
        metric: str | None = None,
        pinecone_client: Any = None,
        index_handle: Any = None,
        is_document_index: bool | None = None,
        doc_text_field: str | None = None,
        doc_embed_field: str | None = None,
        doc_vector_field: str | None = None,
    ):
        self.api_key = (api_key if api_key is not None else os.getenv("PINECONE_API_KEY", "")).strip()
        raw_index = index_name or os.getenv("PINECONE_INDEX_NAME") or CONSTANT.PINECONE_INDEX_NAME
        self.index_name = _normalize_index_name(raw_index)
        self.cloud = (cloud or os.getenv("PINECONE_CLOUD") or CONSTANT.PINECONE_CLOUD).strip()
        self.region = (region or os.getenv("PINECONE_REGION") or CONSTANT.PINECONE_REGION).strip()
        self.dimension = int(dimension or os.getenv("EMBEDDING_DIM") or CONSTANT.EMBEDDING_DIM)
        self.metric = (metric or os.getenv("PINECONE_METRIC") or CONSTANT.PINECONE_METRIC).strip()
        self._pc = pinecone_client
        self._index = index_handle
        self.is_document_index = bool(is_document_index) if is_document_index is not None else False
        self.doc_text_field = doc_text_field or os.getenv("PINECONE_TEXT_FIELD", "chunk_text").strip() or "chunk_text"
        self.doc_embed_field = doc_embed_field
        self.doc_vector_field = doc_vector_field

    def _inspect_schema(self, desc: Any) -> None:
        schema = _extract_attr_or_key(desc, "schema", None)
        fields = _extract_attr_or_key(schema, "fields", None) if schema is not None else None
        if not fields or not isinstance(fields, dict):
            self.is_document_index = False
            return

        self.is_document_index = True
        embed_field = None
        vector_field = None
        fallback_text_field = None
        for fname, fspec in fields.items():
            if _extract_attr_or_key(fspec, "embed", None) is not None and not embed_field:
                embed_field = fname
            ftype_name = type(fspec).__name__.lower()
            if "vector" in ftype_name and "sparse" not in ftype_name and not vector_field:
                vector_field = fname
            if not fallback_text_field and ("text" in fname or "chunk" in fname or _extract_attr_or_key(fspec, "store_text", False)):
                fallback_text_field = fname

        self.doc_embed_field = embed_field
        self.doc_vector_field = vector_field
        self.doc_text_field = embed_field or fallback_text_field or self.doc_text_field

    def _ensure_index(self):
        if self._index is not None:
            return self._index

        resolved_key = (self.api_key or os.getenv("PINECONE_API_KEY", "")).strip()
        if not resolved_key:
            raise RuntimeError(
                "PINECONE_API_KEY is not set. Create a free index at https://app.pinecone.io/ and set PINECONE_API_KEY in .env."
            )
        self.api_key = resolved_key

        if self._pc is None:
            logger.info(
                f"Connecting to Pinecone Cloud index '{self.index_name}' ({self.cloud}/{self.region})..."
            )
            self._pc = Pinecone(api_key=self.api_key)

        if not self._pc.has_index(self.index_name):
            logger.info(
                f"Creating Pinecone serverless index '{self.index_name}' "
                f"(dim={self.dimension}, metric={self.metric}, cloud={self.cloud}, region={self.region})..."
            )
            self._pc.create_index(
                name=self.index_name,
                dimension=self.dimension,
                metric=self.metric,
                spec=ServerlessSpec(cloud=self.cloud, region=self.region),
            )
            deadline = time.monotonic() + 45.0
            while time.monotonic() < deadline:
                desc = self._pc.describe_index(self.index_name)
                status_obj = _extract_attr_or_key(desc, "status", {}) or {}
                if _extract_attr_or_key(status_obj, "ready", False):
                    break
                time.sleep(1.5)

        desc = self._pc.describe_index(self.index_name)
        self._inspect_schema(desc)

        if not self.doc_embed_field:
            actual_dim = _extract_attr_or_key(desc, "dimension", None)
            if actual_dim is not None and int(actual_dim) != self.dimension:
                raise RuntimeError(
                    f"Pinecone index '{self.index_name}' has dimension {actual_dim}, "
                    f"but EMBEDDING_DIM is {self.dimension}. Update EMBEDDING_DIM or create a {self.dimension}-dim index."
                )

        host = _extract_attr_or_key(desc, "host", None)
        self._index = self._pc.Index(host=host) if host else self._pc.Index(self.index_name)
        return self._index

    def get_or_create_collection(self, name: str = CONSTANT.VECTOR_COLLECTION) -> PineconeCollection:
        namespace = (os.getenv("PINECONE_NAMESPACE") or name or CONSTANT.PINECONE_NAMESPACE).strip()
        return PineconeCollection(client=self, namespace=namespace, dimension=self.dimension)

    def delete_collection(self, name: str = CONSTANT.VECTOR_COLLECTION) -> None:
        namespace = (os.getenv("PINECONE_NAMESPACE") or name or CONSTANT.PINECONE_NAMESPACE).strip()
        col = PineconeCollection(client=self, namespace=namespace, dimension=self.dimension)
        if col.count() <= 0:
            raise RuntimeError(f"Collection/namespace '{namespace}' not found.")
        idx = self._ensure_index()
        if self.is_document_index:
            idx.documents.delete(namespace=namespace, delete_all=True)
        else:
            idx.delete(delete_all=True, namespace=namespace)


def get_vector_client(index_name: str | None = None, persist_directory: str | None = None) -> PineconeVectorClient:
    """Return cached Pinecone Cloud vector store client (persist_directory kept unused for compatibility)."""
    global _vector_client
    _ = persist_directory
    if _vector_client is not None and not index_name:
        return _vector_client

    client = PineconeVectorClient(index_name=index_name)
    if not index_name:
        _vector_client = client
    return client
