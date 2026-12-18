import asyncio
import glob
import json
import logging
import os
import re
import threading
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

import yaml

try:
    import networkx as nx
except ImportError:
    nx = None

from . import constant as CONSTANT
from . import get_chroma_client, mongodb_conn
from .views import get_groq_client, get_latest_student_assessment, get_retriever

logger = logging.getLogger(__name__)

_STORE_LOCK = threading.Lock()
_PROMPT_PATH = os.path.join(os.path.dirname(__file__), "../prompts.yaml")
with open(_PROMPT_PATH, "r", encoding="utf-8") as _pf:
    _PROMPTS = yaml.safe_load(_pf) or {}
_ROADMAP_GEN_TEMPLATE = _PROMPTS.get("chatbot_prompts", {}).get("roadmap_generator_prompt", "")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")
    return slug or "custom_course"


def _youtube_search_url(query: str) -> str:
    return f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(query)}"


def _load_seed_roadmaps_from_dir(roadmaps_dir: str = CONSTANT.ROADMAPS_DIR) -> list[dict[str, Any]]:
    """Load curated roadmap JSON files from data/roadmaps/*.json."""
    now = _utc_now_iso()
    loaded: list[dict[str, Any]] = []
    if not os.path.isdir(roadmaps_dir):
        return loaded

    for path in sorted(glob.glob(os.path.join(roadmaps_dir, "*.json"))):
        try:
            with open(path, "r", encoding="utf-8") as f:
                doc = json.load(f)
            if not isinstance(doc, dict) or not doc.get("roadmap_id") or not doc.get("title"):
                continue
            doc.setdefault("course_slug", _slugify(doc["title"]))
            doc.setdefault("version", 1)
            doc.setdefault("status", "published")
            doc.setdefault("created_at", now)
            loaded.append(doc)
        except Exception as exc:
            logger.warning(f"Skipping invalid roadmap JSON '{path}': {exc}")
    return loaded


class _LearningStore:
    """MongoDB-first persistence with automatic local JSON fallback when MongoDB is unavailable."""

    def __init__(self, local_path: str = CONSTANT.LOCAL_STORE_PATH):
        self.local_path = local_path
        self._ensure_seeded()

    def _read_local(self) -> dict[str, Any]:
        with _STORE_LOCK:
            if not os.path.exists(self.local_path):
                return {"user_profiles": {}, "roadmaps": {}, "roadmap_progress": {}, "course_catalog": {}}
            try:
                with open(self.local_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    data.setdefault("user_profiles", {})
                    data.setdefault("roadmaps", {})
                    data.setdefault("roadmap_progress", {})
                    data.setdefault("course_catalog", {})
                    return data
            except Exception as exc:
                logger.warning(f"Failed reading local store {self.local_path}: {exc}")
            return {"user_profiles": {}, "roadmaps": {}, "roadmap_progress": {}, "course_catalog": {}}

    def _write_local(self, data: dict[str, Any]) -> None:
        with _STORE_LOCK:
            os.makedirs(os.path.dirname(self.local_path) or ".", exist_ok=True)
            with open(self.local_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)

    def _mongo_col(self, collection_name: str):
        return mongodb_conn(collection_name=collection_name, db_name=CONSTANT.MONGO_DB_NAME)

    def _ensure_seeded(self) -> None:
        seeds = _load_seed_roadmaps_from_dir()
        if not seeds:
            return
        local = self._read_local()
        changed = False
        for rm in seeds:
            if rm["roadmap_id"] not in local["roadmaps"]:
                local["roadmaps"][rm["roadmap_id"]] = rm
                changed = True
        if changed:
            self._write_local(local)

        col = self._mongo_col(CONSTANT.ROADMAPS_COLLECTION)
        if col is not None:
            try:
                for rm in seeds:
                    col.update_one(
                        {"roadmap_id": rm["roadmap_id"]},
                        {"$setOnInsert": rm},
                        upsert=True,
                    )
            except Exception as exc:
                logger.info(f"MongoDB roadmaps seed skipped (using local fallback): {exc}")

    def get_user_profile(self, user_id: str) -> dict[str, Any] | None:
        col = self._mongo_col(CONSTANT.USER_PROFILES_COLLECTION)
        if col is not None:
            try:
                doc = col.find_one({"user_id": user_id}, {"_id": 0})
                if doc:
                    return doc
            except Exception as exc:
                logger.info(f"MongoDB get_user_profile fallback to local: {exc}")
        return self._read_local()["user_profiles"].get(user_id)

    def upsert_user_profile(self, profile: dict[str, Any]) -> dict[str, Any]:
        user_id = profile["user_id"]
        local = self._read_local()
        local["user_profiles"][user_id] = profile
        self._write_local(local)

        col = self._mongo_col(CONSTANT.USER_PROFILES_COLLECTION)
        if col is not None:
            try:
                col.update_one({"user_id": user_id}, {"$set": profile}, upsert=True)
            except Exception as exc:
                logger.info(f"MongoDB upsert_user_profile saved locally only: {exc}")
        return profile

    def list_roadmaps(self, include_nodes: bool = True, published_only: bool = False) -> list[dict[str, Any]]:
        query: dict[str, Any] = {"status": "published"} if published_only else {}
        projection: dict[str, int] = {"_id": 0}
        if not include_nodes:
            projection.update({"nodes": 0, "edges": 0})

        col = self._mongo_col(CONSTANT.ROADMAPS_COLLECTION)
        if col is not None:
            try:
                docs = list(col.find(query, projection))
                if docs:
                    return docs
            except Exception as exc:
                logger.info(f"MongoDB list_roadmaps fallback to local: {exc}")

        docs = list(self._read_local()["roadmaps"].values())
        if published_only:
            docs = [d for d in docs if d.get("status", "published") == "published"]
        return docs

    def get_roadmap(self, roadmap_id: str) -> dict[str, Any] | None:
        col = self._mongo_col(CONSTANT.ROADMAPS_COLLECTION)
        if col is not None:
            try:
                doc = col.find_one({"roadmap_id": roadmap_id}, {"_id": 0})
                if doc:
                    return doc
            except Exception as exc:
                logger.info(f"MongoDB get_roadmap fallback to local: {exc}")
        return self._read_local()["roadmaps"].get(roadmap_id)

    def save_roadmap(self, roadmap_doc: dict[str, Any]) -> dict[str, Any]:
        roadmap_id = roadmap_doc["roadmap_id"]
        local = self._read_local()
        local["roadmaps"][roadmap_id] = roadmap_doc
        self._write_local(local)

        col = self._mongo_col(CONSTANT.ROADMAPS_COLLECTION)
        if col is not None:
            try:
                col.update_one({"roadmap_id": roadmap_id}, {"$set": roadmap_doc}, upsert=True)
            except Exception as exc:
                logger.info(f"MongoDB save_roadmap saved locally only: {exc}")
        return roadmap_doc

    def upsert_course_catalog(self, entries: list[dict[str, Any]]) -> None:
        if not entries:
            return
        now = _utc_now_iso()
        local = self._read_local()
        col = self._mongo_col(CONSTANT.COURSE_CATALOG_COLLECTION)

        for entry in entries:
            slug = entry.get("course_slug") or _slugify(entry.get("course_name", ""))
            if not slug:
                continue
            existing = local["course_catalog"].get(slug) or {}
            merged_docs = list(dict.fromkeys([*(existing.get("documents") or []), *(entry.get("documents") or [])]))
            merged_chapters = list(dict.fromkeys([*(existing.get("chapters") or []), *(entry.get("chapters") or [])]))
            record = {
                "course_slug": slug,
                "course_name": entry.get("course_name") or existing.get("course_name") or slug.replace("_", " ").title(),
                "documents": merged_docs,
                "chapters": merged_chapters,
                "updated_at": now,
            }
            local["course_catalog"][slug] = record
            if col is not None:
                try:
                    col.update_one({"course_slug": slug}, {"$set": record}, upsert=True)
                except Exception as exc:
                    logger.info(f"MongoDB course_catalog upsert saved locally only: {exc}")

        self._write_local(local)

    def list_course_catalog(self) -> list[dict[str, Any]]:
        col = self._mongo_col(CONSTANT.COURSE_CATALOG_COLLECTION)
        if col is not None:
            try:
                docs = list(col.find({}, {"_id": 0}))
                if docs:
                    return docs
            except Exception as exc:
                logger.info(f"MongoDB list_course_catalog fallback to local: {exc}")
        return list(self._read_local()["course_catalog"].values())

    def get_progress(self, user_id: str, roadmap_id: str) -> dict[str, Any]:
        col = self._mongo_col(CONSTANT.ROADMAP_PROGRESS_COLLECTION)
        if col is not None:
            try:
                doc = col.find_one({"user_id": user_id, "roadmap_id": roadmap_id}, {"_id": 0})
                if doc:
                    return doc
            except Exception as exc:
                logger.info(f"MongoDB get_progress fallback to local: {exc}")
        key = f"{user_id}::{roadmap_id}"
        return self._read_local()["roadmap_progress"].get(
            key, {"user_id": user_id, "roadmap_id": roadmap_id, "node_states": {}}
        )

    def update_node_progress(self, user_id: str, roadmap_id: str, node_id: str, status: str) -> dict[str, Any]:
        progress = self.get_progress(user_id, roadmap_id)
        node_states = dict(progress.get("node_states") or {})
        node_states[node_id] = {"status": status, "updated_at": _utc_now_iso()}
        updated = {"user_id": user_id, "roadmap_id": roadmap_id, "node_states": node_states}

        local = self._read_local()
        local["roadmap_progress"][f"{user_id}::{roadmap_id}"] = updated
        self._write_local(local)

        col = self._mongo_col(CONSTANT.ROADMAP_PROGRESS_COLLECTION)
        if col is not None:
            try:
                col.update_one(
                    {"user_id": user_id, "roadmap_id": roadmap_id},
                    {"$set": updated},
                    upsert=True,
                )
            except Exception as exc:
                logger.info(f"MongoDB update_node_progress saved locally only: {exc}")
        return updated


_store = _LearningStore()


def _get_chroma_collection_lightweight():
    """Open shared ChromaDB collection without initializing heavy embedding/reranker models."""
    client = get_chroma_client(persist_directory=CONSTANT.CHROMA_DIRS)
    return client.get_or_create_collection(name=CONSTANT.CHROMA_COLLECTIONS)


def _extract_chroma_toc(course_slug: str | None = None) -> list[dict[str, str]]:
    """Read all unique hierarchical TOC entries from ChromaDB metadata, optionally scoped to one course."""
    metadatas: list[Any] = []
    try:
        collection = _get_chroma_collection_lightweight()
        total = collection.count()
        if total <= 0:
            return []
        batch_size = 2000
        for offset in range(0, total, batch_size):
            get_kwargs: dict[str, Any] = {
                "limit": batch_size,
                "offset": offset,
                "include": ["metadatas"],
            }
            if course_slug:
                get_kwargs["where"] = {"course_slug": course_slug}
            data = collection.get(**get_kwargs)
            batch_metas = data.get("metadatas") or []
            if not batch_metas:
                break
            metadatas.extend(batch_metas)
            if len(batch_metas) < batch_size:
                break
    except Exception as exc:
        logger.warning(f"Unable to read ChromaDB TOC metadata: {exc}")
        return []

    seen: set[tuple[str, str, str, str, str, str]] = set()
    toc_entries: list[dict[str, str]] = []
    for meta in metadatas:
        if not isinstance(meta, dict):
            continue
        c_slug = str(meta.get("course_slug") or "").strip()
        c_name = str(meta.get("course_name") or "").strip()
        doc_title = str(meta.get("document_title") or meta.get("file_name") or "").strip()
        chapter = str(meta.get("chapter") or "").strip()
        section = str(meta.get("section") or "").strip()
        subsection = str(meta.get("subsection") or "").strip()
        heading = str(meta.get("heading") or meta.get("title") or "").strip()
        source_url = str(meta.get("source_url") or "").strip()
        key = (c_slug, doc_title, chapter, section, subsection, heading)
        if not any(key) or key in seen:
            continue
        seen.add(key)
        toc_entries.append({
            "course_slug": c_slug or _slugify(c_name or doc_title),
            "course_name": c_name or doc_title,
            "document_title": doc_title,
            "chapter": chapter,
            "section": section,
            "subsection": subsection,
            "heading": heading,
            "source_url": source_url,
        })
    return toc_entries


def _fetch_youtube_video(query: str) -> dict[str, str] | None:
    """Fetch top tutorial video via YouTube Data API v3 when YOUTUBE_API_KEY is set."""
    api_key = os.getenv("YOUTUBE_API_KEY", "").strip()
    if not api_key:
        return None
    params = urllib.parse.urlencode({
        "part": "snippet",
        "q": query,
        "type": "video",
        "maxResults": 1,
        "key": api_key,
    })
    url = f"https://www.googleapis.com/youtube/v3/search?{params}"
    try:
        with urllib.request.urlopen(url, timeout=6.0) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        items = payload.get("items") or []
        if not items:
            return None
        item = items[0]
        video_id = item.get("id", {}).get("videoId", "")
        snippet = item.get("snippet", {})
        if not video_id:
            return None
        return {
            "title": snippet.get("title", query),
            "video_id": video_id,
            "url": f"https://www.youtube.com/watch?v={video_id}",
            "channel": snippet.get("channelTitle", "YouTube"),
            "duration": "Video",
        }
    except Exception as exc:
        logger.warning(f"YouTube API lookup skipped for '{query}': {exc}")
        return None


def _validate_dag_edges(nodes: list[dict[str, Any]], raw_edges: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Ensure roadmap edges reference valid node IDs and contain no cycles."""
    valid_ids = {n["id"] for n in nodes}
    clean_edges = [
        {"from": str(e["from"]), "to": str(e["to"]), "type": str(e.get("type") or "prerequisite")}
        for e in raw_edges
        if isinstance(e, dict) and e.get("from") in valid_ids and e.get("to") in valid_ids and e["from"] != e["to"]
    ]
    if nx is not None and clean_edges:
        graph = nx.DiGraph()
        graph.add_nodes_from(valid_ids)
        acyclic_edges: list[dict[str, str]] = []
        for edge in clean_edges:
            graph.add_edge(edge["from"], edge["to"])
            if nx.is_directed_acyclic_graph(graph):
                acyclic_edges.append(edge)
            else:
                graph.remove_edge(edge["from"], edge["to"])
        clean_edges = acyclic_edges

    if not clean_edges and len(nodes) > 1:
        clean_edges = [
            {"from": nodes[i]["id"], "to": nodes[i + 1]["id"], "type": "prerequisite"}
            for i in range(len(nodes) - 1)
        ]
    return clean_edges


def sync_course_catalog(summaries: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Persist extracted course summaries or derive them from ChromaDB metadata."""
    if summaries:
        _store.upsert_course_catalog(summaries)
        return summaries

    grouped: dict[str, dict[str, Any]] = {}
    for entry in _extract_chroma_toc():
        slug = entry.get("course_slug") or _slugify(entry.get("document_title", ""))
        if not slug:
            continue
        item = grouped.setdefault(
            slug,
            {
                "course_slug": slug,
                "course_name": entry.get("course_name") or entry.get("document_title") or slug,
                "documents": [],
                "chapters": [],
            },
        )
        doc_t = entry.get("document_title")
        if doc_t and doc_t not in item["documents"]:
            item["documents"].append(doc_t)
        chap = entry.get("chapter") or entry.get("heading")
        if chap and chap not in item["chapters"]:
            item["chapters"].append(chap)

    derived = list(grouped.values())
    _store.upsert_course_catalog(derived)
    return derived


def get_course_suggestions(query: str = "") -> list[dict[str, Any]]:
    """Return available published courses from roadmaps, course_catalog, and ChromaDB documents."""
    roadmaps = _store.list_roadmaps(include_nodes=False, published_only=True)
    q = (query or "").strip().lower()
    suggestions: list[dict[str, Any]] = []
    known_titles: set[str] = set()
    known_slugs: set[str] = set()

    for rm in roadmaps:
        title = rm.get("title", "")
        slug = rm.get("course_slug") or _slugify(title)
        details = rm.get("course_details") or {}
        tags = details.get("tags") or []
        haystack = " ".join([title, details.get("overview", ""), *tags]).lower()
        if q and q not in haystack:
            continue
        known_titles.add(title.lower())
        known_slugs.add(slug)
        suggestions.append({
            "roadmap_id": rm["roadmap_id"],
            "course_slug": slug,
            "title": title,
            "level": details.get("level", "Beginner"),
            "estimated_hours": details.get("estimated_hours", 12),
            "tags": tags,
            "source_type": rm.get("source_type", "curated"),
        })

    for cat in _store.list_course_catalog():
        c_name = cat.get("course_name") or ""
        c_slug = cat.get("course_slug") or _slugify(c_name)
        if not c_name or c_name.lower() in known_titles or c_slug in known_slugs:
            continue
        if q and q not in c_name.lower():
            continue
        known_titles.add(c_name.lower())
        known_slugs.add(c_slug)
        suggestions.append({
            "roadmap_id": None,
            "course_slug": c_slug,
            "title": c_name,
            "level": "Course Material",
            "estimated_hours": max(6, len(cat.get("chapters") or []) * 2),
            "tags": ["Uploaded KB"],
            "source_type": "course_catalog",
        })

    for entry in _extract_chroma_toc():
        doc_title = entry.get("course_name") or entry.get("document_title")
        c_slug = entry.get("course_slug") or _slugify(doc_title)
        if not doc_title or doc_title.lower() in known_titles or c_slug in known_slugs:
            continue
        if q and q not in doc_title.lower():
            continue
        known_titles.add(doc_title.lower())
        known_slugs.add(c_slug)
        suggestions.append({
            "roadmap_id": None,
            "course_slug": c_slug,
            "title": doc_title,
            "level": "Course Material",
            "estimated_hours": 10,
            "tags": ["Uploaded KB"],
            "source_type": "chroma_kb",
        })

    return suggestions


def _find_matching_roadmap(course_name: str) -> dict[str, Any] | None:
    target = (course_name or "").strip().lower()
    if not target:
        return None
    target_slug = _slugify(target)
    roadmaps = _store.list_roadmaps(include_nodes=True, published_only=False)
    for rm in roadmaps:
        if (
            rm.get("title", "").lower() == target
            or rm.get("roadmap_id", "").lower() == target
            or rm.get("course_slug", "").lower() == target_slug
        ):
            return rm
    for rm in roadmaps:
        title_l = rm.get("title", "").lower()
        tags = [t.lower() for t in (rm.get("course_details") or {}).get("tags", [])]
        if target in title_l or title_l in target or any(target == t or target in t for t in tags):
            return rm
    return None


def _toc_concept_info(entry: dict[str, str], course_title: str) -> tuple[str, str, dict[str, str]]:
    """Resolve the most specific concept title, module category, and metadata filter from a TOC entry."""
    subsection = (entry.get("subsection") or "").strip()
    heading = (entry.get("heading") or "").strip()
    section = (entry.get("section") or "").strip()
    chapter = (entry.get("chapter") or "").strip()
    doc_title = (entry.get("document_title") or "").strip()

    label = subsection or heading or section or chapter or doc_title
    category = chapter or section or doc_title or "Course Module"
    meta_filter: dict[str, str] = {}
    if subsection:
        meta_filter["subsection"] = subsection
    elif heading:
        meta_filter["heading"] = heading
    elif section:
        meta_filter["section"] = section
    elif chapter:
        meta_filter["chapter"] = chapter

    return label, category, meta_filter


def _build_fallback_roadmap(
    course_title: str,
    roadmap_id: str,
    course_slug: str,
    level: str,
    status: str,
    toc_entries: list[dict[str, str]],
) -> dict[str, Any]:
    """Deterministic exhaustive roadmap builder when Groq is unavailable or TOC is minimal."""
    nodes: list[dict[str, Any]] = []
    if toc_entries:
        seen_titles: set[str] = set()
        for entry in toc_entries:
            label, category, meta_filter = _toc_concept_info(entry, course_title)
            if not label or label.lower() in seen_titles:
                continue
            seen_titles.add(label.lower())
            idx = len(nodes) + 1
            node_id = f"{course_slug}_node_{idx}"

            resources = []
            if entry.get("source_url"):
                resources.append({"title": entry.get("document_title") or label, "source_url": entry["source_url"]})

            yt_query = f"{course_title} {label} tutorial"
            nodes.append({
                "id": node_id,
                "title": label[:100],
                "category": category[:60],
                "level": idx,
                "description": f"Study {label} from your uploaded {course_title} course materials.",
                "metadata_filter": meta_filter,
                "youtube_videos": [{
                    "title": f"{label} — YouTube Tutorials",
                    "video_id": "",
                    "url": _youtube_search_url(yt_query),
                    "channel": "YouTube Search",
                    "duration": "Playlist",
                }],
                "external_links": [],
                "resources": resources,
            })
    else:
        templates = [
            ("Core Concepts & Setup", "Fundamentals", f"Understand the core principles, setup, and terminology of {course_title}."),
            ("Data Types & Fundamental Syntax", "Fundamentals", f"Master the core representations, primitives, and structure of {course_title}."),
            ("Essential Building Blocks", "Core Skills", f"Practice the foundational patterns, control flow, and operations in {course_title}."),
            ("Functions, Modules & Reuse", "Core Skills", f"Structure reusable components, modules, and clean abstractions in {course_title}."),
            ("Data Handling & Integration", "Intermediate", f"Work with files, APIs, datasets, and external tools in {course_title}."),
            ("Applied Workflows & Projects", "Intermediate", f"Apply {course_title} concepts to realistic end-to-end exercises and mini-projects."),
            ("Testing, Debugging & Optimization", "Advanced", f"Diagnose issues, write checks, and optimize performance in {course_title}."),
            ("Advanced Patterns & Capstone", "Advanced", f"Master production architecture, best practices, and a capstone review in {course_title}."),
        ]
        for idx, (title, cat, desc) in enumerate(templates, start=1):
            yt_query = f"{course_title} {title} tutorial"
            nodes.append({
                "id": f"{course_slug}_node_{idx}",
                "title": f"{course_title}: {title}" if idx == 1 else title,
                "category": cat,
                "level": idx,
                "description": desc,
                "metadata_filter": {},
                "youtube_videos": [{
                    "title": f"{course_title} {title}",
                    "video_id": "",
                    "url": _youtube_search_url(yt_query),
                    "channel": "YouTube Search",
                    "duration": "Search",
                }],
                "external_links": [],
                "resources": [],
            })

    edges = _validate_dag_edges(nodes, [])
    return {
        "roadmap_id": roadmap_id,
        "course_id": None,
        "course_slug": course_slug,
        "title": course_title,
        "version": 1,
        "status": status,
        "course_details": {
            "overview": f"Complete structured learning path for {course_title} covering all {len(nodes)} concepts from fundamentals to mastery.",
            "level": level,
            "estimated_hours": max(8, len(nodes) * 2),
            "tags": [course_title],
        },
        "source_type": "auto_extracted" if toc_entries else "generated",
        "nodes": nodes,
        "edges": edges,
        "created_at": _utc_now_iso(),
    }


def _backfill_missing_toc_nodes(
    nodes: list[dict[str, Any]],
    matching_toc: list[dict[str, str]],
    course_title: str,
    resolved_slug: str,
) -> list[dict[str, Any]]:
    """Ensure every distinct TOC concept from ChromaDB is represented as a node so nothing is omitted from progress."""
    if not matching_toc:
        return nodes

    def _norm(s: str) -> str:
        return re.sub(r"\s+", " ", (s or "").strip().lower())

    covered_keys: set[str] = set()
    used_ids = {n["id"] for n in nodes}
    for n in nodes:
        title_k = _norm(n.get("title") or "")
        if title_k:
            covered_keys.add(title_k)
        mf = n.get("metadata_filter") or {}
        for k in ("subsection", "heading", "section", "chapter"):
            val = _norm(str(mf.get(k) or ""))
            if val:
                covered_keys.add(val)

    next_idx = len(nodes) + 1
    for entry in matching_toc:
        label, category, meta_filter = _toc_concept_info(entry, course_title)
        if not label:
            continue
        label_l = _norm(label)
        if label_l in covered_keys:
            continue

        covered_keys.add(label_l)
        node_id = f"{resolved_slug}_node_{next_idx}"
        while node_id in used_ids:
            next_idx += 1
            node_id = f"{resolved_slug}_node_{next_idx}"
        used_ids.add(node_id)

        resources = []
        if entry.get("source_url"):
            resources.append({"title": entry.get("document_title") or label, "source_url": entry["source_url"]})

        yt_query = f"{course_title} {label} tutorial"
        nodes.append({
            "id": node_id,
            "title": label[:100],
            "category": category[:60],
            "level": next_idx,
            "description": f"Cover {label} from your {course_title} course materials.",
            "metadata_filter": meta_filter,
            "youtube_videos": [{
                "title": f"{label} — YouTube Tutorials",
                "video_id": "",
                "url": _youtube_search_url(yt_query),
                "channel": "YouTube Search",
                "duration": "Search",
            }],
            "external_links": [],
            "resources": resources,
        })
        next_idx += 1

    return nodes


async def generate_roadmap(
    course_title: str,
    roadmap_id: str | None = None,
    course_id: int | None = None,
    course_slug: str | None = None,
    level: str = "Beginner to Intermediate",
    status: str = "published",
    use_chroma_toc: bool = True,
    fetch_youtube: bool = True,
) -> dict[str, Any]:
    """Generate a structured learning roadmap from course-scoped ChromaDB TOC metadata + Groq."""
    resolved_slug = _slugify(course_slug or course_title)
    resolved_id = roadmap_id or f"course_{resolved_slug}_v1"

    matching_toc: list[dict[str, str]] = []
    if use_chroma_toc:
        matching_toc = _extract_chroma_toc(course_slug=resolved_slug)
        if not matching_toc:
            all_toc = _extract_chroma_toc()
            matching_toc = [
                e for e in all_toc
                if course_title.lower() in (e.get("course_name", "") + " " + e.get("document_title", "") + " " + e.get("chapter", "")).lower()
            ]

    toc_lines = [
        (
            f"- Doc: {e['document_title']} | Chapter: {e['chapter']} "
            f"| Section: {e['section']} | Subsection: {e.get('subsection', '')} | Heading: {e['heading']}"
        )
        for e in matching_toc
    ]
    toc_summary = (
        "\n".join(toc_lines)
        if toc_lines
        else (
            "No uploaded course TOC found; design a comprehensive, complete curriculum covering "
            "all core concepts from fundamentals, data/building blocks, intermediate patterns, "
            "applied workflows, testing/debugging, to advanced mastery."
        )
    )

    generated_doc: dict[str, Any] | None = None
    if isinstance(_ROADMAP_GEN_TEMPLATE, str) and _ROADMAP_GEN_TEMPLATE.strip():
        try:
            prompt = _ROADMAP_GEN_TEMPLATE.format_map(
                defaultdict(str, {"course_title": course_title, "toc_summary": toc_summary, "level": level})
            )
            client = get_groq_client()
            completion = await client.chat.completions.create(
                messages=[{"role": "user", "content": prompt}],
                model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
                temperature=0.2,
                timeout=25.0,
                stream=False,
            )
            raw_json = (completion.choices[0].message.content or "").strip() if completion.choices else ""
            raw_json = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_json, flags=re.IGNORECASE | re.DOTALL).strip()
            parsed = json.loads(raw_json)
            if isinstance(parsed, dict) and isinstance(parsed.get("nodes"), list) and parsed["nodes"]:
                nodes = []
                url_by_chapter = {e["chapter"]: e["source_url"] for e in matching_toc if e.get("chapter") and e.get("source_url")}
                for idx, n in enumerate(parsed["nodes"], start=1):
                    chapter = str(n.get("chapter") or "").strip()
                    section = str(n.get("section") or "").strip()
                    subsection = str(n.get("subsection") or "").strip()
                    heading = str(n.get("heading") or "").strip()
                    meta_filter = {}
                    if subsection:
                        meta_filter["subsection"] = subsection
                    elif heading:
                        meta_filter["heading"] = heading
                    elif section:
                        meta_filter["section"] = section
                    elif chapter:
                        meta_filter["chapter"] = chapter

                    yt_query = str(n.get("youtube_search_query") or f"{course_title} {n.get('title', '')} tutorial").strip()
                    yt_videos = []
                    if fetch_youtube:
                        yt_hit = await asyncio.to_thread(_fetch_youtube_video, yt_query)
                        if yt_hit:
                            yt_videos.append(yt_hit)
                    if not yt_videos:
                        yt_videos.append({
                            "title": f"{n.get('title', course_title)} — YouTube Tutorials",
                            "video_id": "",
                            "url": _youtube_search_url(yt_query),
                            "channel": "YouTube Search",
                            "duration": "Search",
                        })

                    resources = []
                    if chapter and chapter in url_by_chapter:
                        resources.append({"title": chapter, "source_url": url_by_chapter[chapter]})

                    nodes.append({
                        "id": str(n.get("id") or f"{resolved_slug}_node_{idx}"),
                        "title": str(n.get("title") or f"Module {idx}"),
                        "category": str(n.get("category") or "Module"),
                        "level": int(n.get("level") or idx),
                        "description": str(n.get("description") or ""),
                        "metadata_filter": meta_filter,
                        "youtube_videos": yt_videos,
                        "external_links": [],
                        "resources": resources,
                    })

                nodes = _backfill_missing_toc_nodes(nodes, matching_toc, course_title, resolved_slug)
                edges = _validate_dag_edges(nodes, parsed.get("edges") or [])
                generated_doc = {
                    "roadmap_id": resolved_id,
                    "course_id": course_id,
                    "course_slug": resolved_slug,
                    "title": course_title,
                    "version": 1,
                    "status": status,
                    "course_details": {
                        "overview": str(parsed.get("overview") or f"Learning path for {course_title}."),
                        "level": str(parsed.get("level") or level),
                        "estimated_hours": int(parsed.get("estimated_hours") or max(8, len(nodes) * 3)),
                        "tags": list(parsed.get("tags") or [course_title]),
                    },
                    "source_type": "auto_extracted" if matching_toc else "ai_generated",
                    "nodes": nodes,
                    "edges": edges,
                    "created_at": _utc_now_iso(),
                }
        except Exception as exc:
            logger.warning(f"LLM roadmap generation failed for '{course_title}', using fallback: {exc}")

    if generated_doc is None:
        generated_doc = _build_fallback_roadmap(
            course_title=course_title,
            roadmap_id=resolved_id,
            course_slug=resolved_slug,
            level=level,
            status=status,
            toc_entries=matching_toc,
        )
        generated_doc["course_id"] = course_id

    return _store.save_roadmap(generated_doc)


async def generate_all_roadmaps(
    only_missing: bool = True,
    fetch_youtube: bool = True,
    status: str = "published",
) -> dict[str, Any]:
    """Batch-generate roadmaps for all courses discovered in course_catalog and ChromaDB."""
    catalog = sync_course_catalog()
    existing = _store.list_roadmaps(include_nodes=False, published_only=False)
    existing_slugs = {rm.get("course_slug") or _slugify(rm.get("title", "")) for rm in existing}

    generated: list[dict[str, str]] = []
    skipped: list[str] = []

    for item in catalog:
        slug = item.get("course_slug") or _slugify(item.get("course_name", ""))
        title = item.get("course_name") or slug.replace("_", " ").title()
        if only_missing and slug in existing_slugs:
            skipped.append(title)
            continue
        rm = await generate_roadmap(
            course_title=title,
            course_slug=slug,
            status=status,
            use_chroma_toc=True,
            fetch_youtube=fetch_youtube,
        )
        existing_slugs.add(slug)
        generated.append({"roadmap_id": rm["roadmap_id"], "title": rm["title"], "course_slug": slug})

    return {
        "generated_count": len(generated),
        "skipped_count": len(skipped),
        "generated": generated,
        "skipped": skipped,
    }


def update_roadmap_status(roadmap_id: str, status: str) -> dict[str, Any] | None:
    """Publish or revert a roadmap between draft and published."""
    roadmap = _store.get_roadmap(roadmap_id)
    if roadmap is None:
        return None
    roadmap["status"] = status
    roadmap["updated_at"] = _utc_now_iso()
    return _store.save_roadmap(roadmap)


def login_user(user_id: str, name: str | None = None) -> dict[str, Any]:
    """Check user profile and indicate whether onboarding course questions are required."""
    clean_uid = user_id.strip()
    profile = _store.get_user_profile(clean_uid)
    if profile and name and not profile.get("name"):
        profile["name"] = name.strip()
        profile["updated_at"] = _utc_now_iso()
        _store.upsert_user_profile(profile)

    require_onboarding = not (profile and profile.get("active_roadmap_id"))
    return {
        "user_id": clean_uid,
        "name": (profile or {}).get("name") or (name or clean_uid),
        "require_onboarding": require_onboarding,
        "profile": profile,
        "suggestions": get_course_suggestions(),
    }


async def complete_onboarding(
    user_id: str,
    selected_course: str,
    skill_level: str = "beginner",
    learning_goal: str = "",
    name: str | None = None,
) -> dict[str, Any]:
    """Persist onboarding course choice and ensure an active roadmap exists for that course."""
    clean_uid = user_id.strip()
    clean_course = selected_course.strip()

    roadmap = _find_matching_roadmap(clean_course)
    if roadmap is None:
        roadmap = await generate_roadmap(
            course_title=clean_course,
            level=skill_level.capitalize(),
            status="published",
            use_chroma_toc=True,
            fetch_youtube=True,
        )

    existing = _store.get_user_profile(clean_uid) or {}
    enrolled = list(dict.fromkeys([*(existing.get("enrolled_roadmaps") or []), roadmap["roadmap_id"]]))
    now = _utc_now_iso()
    profile = {
        "user_id": clean_uid,
        "name": (name or existing.get("name") or clean_uid).strip(),
        "selected_course": roadmap["title"],
        "active_roadmap_id": roadmap["roadmap_id"],
        "active_course_slug": roadmap.get("course_slug") or _slugify(roadmap["title"]),
        "skill_level": skill_level,
        "learning_goal": learning_goal.strip(),
        "enrolled_roadmaps": enrolled,
        "created_at": existing.get("created_at") or now,
        "updated_at": now,
    }
    _store.upsert_user_profile(profile)

    merged_roadmap = get_merged_roadmap(roadmap["roadmap_id"], user_id=clean_uid)
    return {"profile": profile, "roadmap": merged_roadmap}


def _match_topic_badge(node_title: str, weak_topics: list[str], strong_topics: list[str]) -> str | None:
    title_l = (node_title or "").lower()
    if not title_l:
        return None
    title_words = {w for w in re.findall(r"[a-z0-9]+", title_l) if len(w) > 2}

    for wt in weak_topics:
        wt_l = str(wt).strip().lower()
        if not wt_l:
            continue
        wt_words = {w for w in re.findall(r"[a-z0-9]+", wt_l) if len(w) > 2}
        if wt_l in title_l or title_l in wt_l or (title_words & wt_words):
            return "needs_review"

    for st in strong_topics:
        st_l = str(st).strip().lower()
        if not st_l:
            continue
        st_words = {w for w in re.findall(r"[a-z0-9]+", st_l) if len(w) > 2}
        if st_l in title_l or title_l in st_l or (title_words & st_words):
            return "mastered"

    return None


def get_merged_roadmap(roadmap_id: str, user_id: str | None = None) -> dict[str, Any] | None:
    """Return roadmap graph merged with student progress and assessment weak/strong topic badges."""
    roadmap = _store.get_roadmap(roadmap_id)
    if roadmap is None:
        return None

    progress = _store.get_progress(user_id, roadmap_id) if user_id else {"node_states": {}}
    node_states = progress.get("node_states") or {}
    assessment = get_latest_student_assessment(user_id) if user_id else None
    weak_topics = [str(t) for t in (assessment.get("weak_topics") or [])] if assessment else []
    strong_topics = [str(t) for t in (assessment.get("strong_topics") or [])] if assessment else []

    enriched_nodes = []
    completed_count = 0
    for node in roadmap.get("nodes") or []:
        nid = node["id"]
        state_entry = node_states.get(nid) or {}
        status = state_entry.get("status") or "pending"
        if status == "completed":
            completed_count += 1
        badge = _match_topic_badge(node.get("title", ""), weak_topics, strong_topics)
        enriched_nodes.append({
            **node,
            "status": status,
            "assessment_badge": badge,
            "updated_at": state_entry.get("updated_at"),
        })

    total_nodes = len(enriched_nodes)
    progress_percent = round((completed_count / total_nodes) * 100) if total_nodes else 0

    return {
        **roadmap,
        "nodes": enriched_nodes,
        "summary": {
            "total_nodes": total_nodes,
            "completed_count": completed_count,
            "progress_percent": progress_percent,
            "weak_topics": weak_topics,
            "strong_topics": strong_topics,
        },
    }


def update_progress(roadmap_id: str, user_id: str, node_id: str, status: str) -> dict[str, Any] | None:
    """Persist node status and return updated merged roadmap summary."""
    roadmap = _store.get_roadmap(roadmap_id)
    if roadmap is None:
        return None
    valid_ids = {n["id"] for n in roadmap.get("nodes") or []}
    if node_id not in valid_ids:
        raise ValueError(f"Node '{node_id}' does not exist in roadmap '{roadmap_id}'.")
    _store.update_node_progress(user_id=user_id, roadmap_id=roadmap_id, node_id=node_id, status=status)
    return get_merged_roadmap(roadmap_id, user_id=user_id)


def get_node_detail(roadmap_id: str, node_id: str, user_id: str | None = None) -> dict[str, Any] | None:
    """Return node details, YouTube videos, external links, and course-scoped RAG resources."""
    merged = get_merged_roadmap(roadmap_id, user_id=user_id)
    if merged is None:
        return None

    target_node = next((n for n in merged["nodes"] if n["id"] == node_id), None)
    if target_node is None:
        return None

    rag_resources: list[dict[str, Any]] = list(target_node.get("resources") or [])
    grounded_snippets: list[str] = []
    seen_urls = {r.get("source_url") for r in rag_resources if r.get("source_url")}
    course_slug = merged.get("course_slug") or _slugify(merged.get("title", ""))

    try:
        collection = _get_chroma_collection_lightweight()
        has_course_chunks = False
        if collection.count() > 0:
            if course_slug:
                course_probe = collection.get(where={"course_slug": course_slug}, limit=1, include=[])
                has_course_chunks = bool(course_probe and course_probe.get("ids"))
            else:
                has_course_chunks = True
        if has_course_chunks:
            retriever = get_retriever()
            query = f"{merged['title']} {target_node['title']} {target_node.get('description', '')}".strip()
            combined_filter: dict[str, Any] = dict(target_node.get("metadata_filter") or {})
            if course_slug:
                combined_filter["course_slug"] = course_slug

            hits = retriever.hybrid_search(query=query, top_k=4, filters=combined_filter or None)
            if not hits and course_slug:
                hits = retriever.hybrid_search(query=query, top_k=4, filters={"course_slug": course_slug})
            if not hits:
                hits = retriever.hybrid_search(query=query, top_k=4, filters=None)

            for hit in hits:
                snippet = (hit.get("content") or "").strip()
                if snippet:
                    grounded_snippets.append(snippet[:320] + ("..." if len(snippet) > 320 else ""))
                src_url = hit.get("source_url") or ""
                if src_url and src_url not in seen_urls:
                    seen_urls.add(src_url)
                    rag_resources.append({
                        "title": hit.get("heading") or hit.get("chapter") or hit.get("title") or "Course Material",
                        "source_url": src_url,
                        "chapter": hit.get("chapter") or "",
                    })
    except Exception as exc:
        logger.warning(f"Node RAG lookup skipped for '{node_id}': {exc}")

    return {
        "roadmap_id": roadmap_id,
        "course_title": merged["title"],
        "course_slug": course_slug,
        "node": target_node,
        "grounded_summary": grounded_snippets[0] if grounded_snippets else target_node.get("description", ""),
        "grounded_excerpts": grounded_snippets,
        "resources": rag_resources,
        "youtube_videos": target_node.get("youtube_videos") or [],
        "external_links": target_node.get("external_links") or [],
    }
