import asyncio
import glob
import hmac
import json
import logging
import os
import re
import threading
import urllib.parse
import urllib.request
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

import yaml

try:
    import networkx as nx
except ImportError:
    nx = None

from . import constant as CONSTANT
from . import data_access as S3_DATA
from . import get_vector_client, mongodb_conn
from .auth import hash_passcode, verify_passcode
from .views import get_groq_client, get_latest_student_assessment, get_retriever

logger = logging.getLogger(__name__)

_STORE_LOCK = threading.Lock()
_PROMPT_PATH = os.path.join(os.path.dirname(__file__), "../prompts.yaml")
with open(_PROMPT_PATH, "r", encoding="utf-8") as _pf:
    _PROMPTS = yaml.safe_load(_pf) or {}
_ROADMAP_GEN_TEMPLATE = _PROMPTS.get("chatbot_prompts", {}).get("roadmap_generator_prompt", "")
_DIAGNOSTIC_ASSESSMENT_TEMPLATE = _PROMPTS.get("chatbot_prompts", {}).get("diagnostic_assessment_prompt", "")


def _normalize_skill_level(level: str | None) -> str:
    raw = (level or "beginner").strip().lower()
    if raw in {"zero", "novice", "0"}:
        return "zero"
    if raw == "advanced":
        return "professional"
    if raw in {"beginner", "intermediate", "professional"}:
        return raw
    return "beginner"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")
    return slug or "custom_course"


def _youtube_search_url(query: str) -> str:
    return f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(query)}"


def _extract_youtube_video_id(url: str) -> str:
    """Extract a YouTube 11-character video ID from standard watch, short, or embed URLs."""
    raw = (url or "").strip()
    if not raw:
        return ""
    try:
        parsed = urllib.parse.urlparse(raw)
        host = (parsed.hostname or "").lower()
        if host.endswith("youtu.be"):
            vid = parsed.path.strip("/").split("/")[0]
            return vid if re.fullmatch(r"[A-Za-z0-9_-]{11}", vid) else ""
        if "youtube.com" in host or "youtube-nocookie.com" in host:
            qs = urllib.parse.parse_qs(parsed.query)
            if "v" in qs and qs["v"]:
                vid = qs["v"][0].strip()
                if re.fullmatch(r"[A-Za-z0-9_-]{11}", vid):
                    return vid
            parts = [p for p in parsed.path.split("/") if p]
            if len(parts) >= 2 and parts[0] in {"embed", "shorts", "live", "v"}:
                vid = parts[1]
                return vid if re.fullmatch(r"[A-Za-z0-9_-]{11}", vid) else ""
    except Exception:
        return ""
    return ""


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
                return {
                    "user_profiles": {},
                    "roadmaps": {},
                    "roadmap_progress": {},
                    "course_catalog": {},
                    "assessments": {},
                    "assessment_sessions": {},
                    "deleted_roadmaps": [],
                    "deleted_courses": [],
                }
            try:
                with open(self.local_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    data.setdefault("user_profiles", {})
                    data.setdefault("roadmaps", {})
                    data.setdefault("roadmap_progress", {})
                    data.setdefault("course_catalog", {})
                    data.setdefault("assessments", {})
                    data.setdefault("assessment_sessions", {})
                    data.setdefault("deleted_roadmaps", [])
                    data.setdefault("deleted_courses", [])
                    return data
            except Exception as exc:
                logger.warning(f"Failed reading local store {self.local_path}: {exc}")
            return {
                "user_profiles": {},
                "roadmaps": {},
                "roadmap_progress": {},
                "course_catalog": {},
                "assessments": {},
                "assessment_sessions": {},
                "deleted_roadmaps": [],
                "deleted_courses": [],
            }

    def _write_local(self, data: dict[str, Any]) -> None:
        with _STORE_LOCK:
            os.makedirs(os.path.dirname(self.local_path) or ".", exist_ok=True)
            with open(self.local_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)

    def _mongo_col(self, collection_name: str):
        return mongodb_conn(collection_name=collection_name, db_name=CONSTANT.MONGO_DB_NAME)

    def get_tombstones(self) -> tuple[set[str], set[str]]:
        local = self._read_local()
        rms = set(local.get("deleted_roadmaps") or [])
        courses = set(local.get("deleted_courses") or [])
        col = self._mongo_col(CONSTANT.ADMIN_STATE_COLLECTION)
        if col is not None:
            try:
                doc = col.find_one({"_id": "tombstones"}) or {}
                m_rms = set(doc.get("deleted_roadmaps") or [])
                m_courses = set(doc.get("deleted_courses") or [])
                if m_rms - rms or m_courses - courses:
                    rms.update(m_rms)
                    courses.update(m_courses)
                    local["deleted_roadmaps"] = sorted(rms)
                    local["deleted_courses"] = sorted(courses)
                    self._write_local(local)
            except Exception as exc:
                logger.info(f"MongoDB get_tombstones skipped: {exc}")
        return rms, courses

    def _sync_tombstones_to_mongo(self, deleted_roadmaps: list[str], deleted_courses: list[str]) -> None:
        col = self._mongo_col(CONSTANT.ADMIN_STATE_COLLECTION)
        if col is not None:
            try:
                col.update_one(
                    {"_id": "tombstones"},
                    {"$set": {
                        "deleted_roadmaps": deleted_roadmaps,
                        "deleted_courses": deleted_courses,
                    }},
                    upsert=True,
                )
            except Exception as exc:
                logger.info(f"MongoDB sync_tombstones skipped: {exc}")

    def _ensure_seeded(self) -> None:
        seeds = _load_seed_roadmaps_from_dir()
        if not seeds:
            return
        deleted_rms, deleted_courses = self.get_tombstones()
        local = self._read_local()
        changed = False
        active_seeds = []
        for rm in seeds:
            rm_id = rm["roadmap_id"]
            c_slug = rm.get("course_slug") or _slugify(rm.get("title", ""))
            if rm_id in deleted_rms or c_slug in deleted_courses:
                continue
            active_seeds.append(rm)
            if rm_id not in local["roadmaps"]:
                local["roadmaps"][rm_id] = rm
                changed = True
        if changed:
            self._write_local(local)

        col = self._mongo_col(CONSTANT.ROADMAPS_COLLECTION)
        if col is not None:
            try:
                for rm in active_seeds:
                    col.update_one(
                        {"roadmap_id": rm["roadmap_id"]},
                        {"$setOnInsert": rm},
                        upsert=True,
                    )
            except Exception as exc:
                logger.info(f"MongoDB roadmaps seed skipped (using local fallback): {exc}")

    def add_tombstones(self, roadmap_ids: list[str] | None = None, course_slugs: list[str] | None = None) -> None:
        local = self._read_local()
        rms = set(local.get("deleted_roadmaps") or [])
        courses = set(local.get("deleted_courses") or [])
        rms.update(r for r in (roadmap_ids or []) if r)
        courses.update(c for c in (course_slugs or []) if c)
        local["deleted_roadmaps"] = sorted(rms)
        local["deleted_courses"] = sorted(courses)
        self._write_local(local)
        self._sync_tombstones_to_mongo(local["deleted_roadmaps"], local["deleted_courses"])

    def clear_tombstones(self, roadmap_ids: list[str] | None = None, course_slugs: list[str] | None = None) -> None:
        local = self._read_local()
        rm_drop = set(roadmap_ids or [])
        c_drop = set(course_slugs or [])
        local["deleted_roadmaps"] = [r for r in (local.get("deleted_roadmaps") or []) if r not in rm_drop]
        local["deleted_courses"] = [c for c in (local.get("deleted_courses") or []) if c not in c_drop]
        self._write_local(local)
        self._sync_tombstones_to_mongo(local["deleted_roadmaps"], local["deleted_courses"])

    def delete_roadmap(self, roadmap_id: str) -> dict[str, Any] | None:
        local = self._read_local()
        removed = local["roadmaps"].pop(roadmap_id, None)
        suffix = f"::{roadmap_id}"
        for k in [k for k in list(local["roadmap_progress"].keys()) if k.endswith(suffix)]:
            local["roadmap_progress"].pop(k, None)
        tomb_rms = set(local.get("deleted_roadmaps") or [])
        tomb_rms.add(roadmap_id)
        local["deleted_roadmaps"] = sorted(tomb_rms)
        self._write_local(local)
        self._sync_tombstones_to_mongo(local["deleted_roadmaps"], local.get("deleted_courses") or [])

        rm_col = self._mongo_col(CONSTANT.ROADMAPS_COLLECTION)
        if rm_col is not None:
            try:
                if removed is None:
                    removed = rm_col.find_one({"roadmap_id": roadmap_id}, {"_id": 0})
                rm_col.delete_one({"roadmap_id": roadmap_id})
            except Exception as exc:
                logger.info(f"MongoDB delete_roadmap skipped: {exc}")

        prog_col = self._mongo_col(CONSTANT.ROADMAP_PROGRESS_COLLECTION)
        if prog_col is not None:
            try:
                prog_col.delete_many({"roadmap_id": roadmap_id})
            except Exception as exc:
                logger.info(f"MongoDB delete roadmap_progress skipped: {exc}")
        return removed

    def delete_course_catalog_entry(self, course_slug: str) -> bool:
        local = self._read_local()
        existed_local = local["course_catalog"].pop(course_slug, None) is not None
        tomb_courses = set(local.get("deleted_courses") or [])
        tomb_courses.add(course_slug)
        local["deleted_courses"] = sorted(tomb_courses)
        self._write_local(local)
        self._sync_tombstones_to_mongo(local.get("deleted_roadmaps") or [], local["deleted_courses"])

        existed_mongo = False
        col = self._mongo_col(CONSTANT.COURSE_CATALOG_COLLECTION)
        if col is not None:
            try:
                res = col.delete_one({"course_slug": course_slug})
                existed_mongo = bool(getattr(res, "deleted_count", 0))
            except Exception as exc:
                logger.info(f"MongoDB delete_course_catalog skipped: {exc}")
        return existed_local or existed_mongo

    def detach_course_from_profiles(self, course_slug: str, roadmap_ids: list[str]) -> int:
        rm_set = set(roadmap_ids or [])
        local = self._read_local()
        updated_uids: set[str] = set()
        prof_col = self._mongo_col(CONSTANT.USER_PROFILES_COLLECTION)

        def _apply_detach(prof: dict[str, Any]) -> bool:
            changed = False
            enrolled = [r for r in (prof.get("enrolled_roadmaps") or []) if r not in rm_set]
            if enrolled != (prof.get("enrolled_roadmaps") or []):
                prof["enrolled_roadmaps"] = enrolled
                changed = True
            if prof.get("active_roadmap_id") in rm_set or (course_slug and prof.get("active_course_slug") == course_slug):
                prof["active_roadmap_id"] = enrolled[0] if enrolled else None
                if not prof["active_roadmap_id"]:
                    prof["selected_course"] = None
                    prof["active_course_slug"] = None
                changed = True
            return changed

        for uid, prof in list(local["user_profiles"].items()):
            if _apply_detach(prof):
                updated_uids.add(uid)
                if prof_col is not None:
                    try:
                        prof_col.update_one({"user_id": uid}, {"$set": prof})
                    except Exception:
                        pass

        if prof_col is not None:
            try:
                or_clauses: list[dict[str, Any]] = []
                if rm_set:
                    or_clauses.append({"active_roadmap_id": {"$in": list(rm_set)}})
                    or_clauses.append({"enrolled_roadmaps": {"$in": list(rm_set)}})
                if course_slug:
                    or_clauses.append({"active_course_slug": course_slug})
                if or_clauses:
                    for doc in prof_col.find({"$or": or_clauses}, {"_id": 0}):
                        uid = doc.get("user_id")
                        if not uid or uid in updated_uids:
                            continue
                        if _apply_detach(doc):
                            updated_uids.add(uid)
                            prof_col.update_one({"user_id": uid}, {"$set": doc})
                            local["user_profiles"][uid] = doc
            except Exception as exc:
                logger.info(f"MongoDB detach_course_from_profiles skipped: {exc}")

        if updated_uids:
            self._write_local(local)
        return len(updated_uids)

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

    def update_node_progress(
        self,
        user_id: str,
        roadmap_id: str,
        node_id: str,
        status: str,
        subtopic_id: str | None = None,
        subtopic_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        progress = self.get_progress(user_id, roadmap_id)
        node_states = dict(progress.get("node_states") or {})
        existing = dict(node_states.get(node_id) or {})
        now = _utc_now_iso()
        known_sub_ids = list(subtopic_ids or [])
        if subtopic_id:
            prev_status = existing.get("status") or "pending"
            sub_states = dict(existing.get("subtopic_states") or {})
            for sid in known_sub_ids:
                if sid not in sub_states:
                    sub_states[sid] = "completed" if prev_status == "completed" else "pending"
            sub_states[subtopic_id] = status
            done_count = sum(1 for v in sub_states.values() if v == "completed")
            total_sub = len(known_sub_ids) or len(sub_states)
            if total_sub > 0 and done_count >= total_sub:
                parent_status = "completed"
            elif any(v in ("completed", "in_progress") for v in sub_states.values()):
                parent_status = "in_progress"
            else:
                parent_status = "pending"
            node_states[node_id] = {
                "status": parent_status,
                "subtopic_states": sub_states,
                "updated_at": now,
            }
        else:
            sub_states = dict(existing.get("subtopic_states") or {})
            if known_sub_ids and status in ("completed", "pending"):
                sub_states = {sid: status for sid in known_sub_ids}
            existing["status"] = status
            if sub_states:
                existing["subtopic_states"] = sub_states
            existing["updated_at"] = now
            node_states[node_id] = existing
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

    def save_pending_assessment(self, session_doc: dict[str, Any]) -> None:
        local = self._read_local()
        local["assessment_sessions"][session_doc["assessment_id"]] = session_doc
        self._write_local(local)

    def get_pending_assessment(self, assessment_id: str) -> dict[str, Any] | None:
        return self._read_local()["assessment_sessions"].get(assessment_id)

    def save_assessment_result(self, record: dict[str, Any]) -> dict[str, Any]:
        uid = str(record.get("user_id") or "").strip()
        c_slug = str(record.get("course_slug") or _slugify(record.get("course_name", ""))).strip()
        local = self._read_local()
        local["assessments"][f"{uid}::{c_slug}"] = record
        local["assessments"][f"{uid}::__latest__"] = record
        self._write_local(local)

        col = self._mongo_col(CONSTANT.ASSESSMENTS_COLLECTION)
        if col is not None:
            try:
                mongo_doc = dict(record)
                if uid.isdigit():
                    mongo_doc["userId"] = int(uid)
                col.insert_one(mongo_doc)
            except Exception as exc:
                logger.info(f"MongoDB assessment insert saved locally only: {exc}")
        return record

    def get_local_assessment(self, user_id: str, course_slug: str | None = None) -> dict[str, Any] | None:
        uid = str(user_id or "").strip()
        if not uid:
            return None
        assessments = self._read_local()["assessments"]
        if course_slug:
            scoped = assessments.get(f"{uid}::{course_slug}")
            if scoped:
                return scoped
        return assessments.get(f"{uid}::__latest__")


_store = _LearningStore()


def _get_vector_collection_lightweight():
    """Open shared Pinecone Cloud namespace handle without initializing heavy embedding/reranker models."""
    client = get_vector_client()
    return client.get_or_create_collection(name=CONSTANT.VECTOR_COLLECTION)


def _extract_vector_toc(course_slug: str | None = None) -> list[dict[str, str]]:
    """Read all unique hierarchical TOC entries from Pinecone Cloud metadata, optionally scoped to one course."""
    metadatas: list[Any] = []
    try:
        collection = _get_vector_collection_lightweight()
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
        logger.warning(f"Unable to read Pinecone TOC metadata: {exc}")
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
    """Persist extracted course summaries or derive them from Pinecone vector metadata."""
    if summaries:
        slugs = [s.get("course_slug") or _slugify(s.get("course_name", "")) for s in summaries if s.get("course_slug") or s.get("course_name")]
        _store.clear_tombstones(course_slugs=slugs)
        _store.upsert_course_catalog(summaries)
        return summaries

    grouped: dict[str, dict[str, Any]] = {}
    for entry in _extract_vector_toc():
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
    """Return available published courses from roadmaps, course_catalog, and Pinecone Cloud documents."""
    all_roadmaps = _store.list_roadmaps(include_nodes=False, published_only=False)
    roadmaps = [r for r in all_roadmaps if r.get("status", "published") == "published"]
    published_slugs = {rm.get("course_slug") or _slugify(rm.get("title", "")) for rm in roadmaps}
    draft_only_slugs = {
        (rm.get("course_slug") or _slugify(rm.get("title", "")))
        for rm in all_roadmaps
        if rm.get("status", "published") != "published"
    } - published_slugs
    _, deleted_courses = _store.get_tombstones()
    hidden_slugs = deleted_courses | draft_only_slugs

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
        if not c_name or c_slug in hidden_slugs or c_name.lower() in known_titles or c_slug in known_slugs:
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

    for entry in _extract_vector_toc():
        doc_title = entry.get("course_name") or entry.get("document_title")
        c_slug = entry.get("course_slug") or _slugify(doc_title)
        if not doc_title or c_slug in hidden_slugs or doc_title.lower() in known_titles or c_slug in known_slugs:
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
            "source_type": "pinecone_kb",
        })

    return suggestions


def _resolve_available_course(course_title: str) -> dict[str, Any] | None:
    """Resolve a submitted course name strictly against available courses in get_course_suggestions()."""
    target = (course_title or "").strip().lower()
    if not target:
        return None
    target_slug = _slugify(target)
    for item in get_course_suggestions():
        title = str(item.get("title") or "").strip()
        slug = str(item.get("course_slug") or "").strip()
        rm_id = str(item.get("roadmap_id") or "").strip()
        if (
            title.lower() == target
            or (slug and slug.lower() == target_slug)
            or (rm_id and rm_id.lower() == target)
        ):
            return item
    return None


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


def _normalize_node_subtopics(node_id: str, raw_subtopics: Any, description: str = "", title: str = "") -> list[dict[str, Any]]:
    """Normalize node subtopics into structured dictionaries with stable IDs and optional metadata filters."""
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    if isinstance(raw_subtopics, list):
        for raw in raw_subtopics:
            if isinstance(raw, dict):
                st_title = str(raw.get("title") or raw.get("name") or "").strip()
                st_id = str(raw.get("id") or "").strip()
                st_filter = raw.get("metadata_filter") if isinstance(raw.get("metadata_filter"), dict) else {}
            else:
                st_title = str(raw or "").strip()
                st_id = ""
                st_filter = {}
            if not st_title:
                continue
            key = st_title.lower()
            if key in seen:
                continue
            seen.add(key)
            idx = len(items) + 1
            items.append({
                "id": st_id or f"{node_id}__sub_{idx}",
                "title": st_title[:90],
                "metadata_filter": st_filter,
            })

    if not items and description:
        raw_clauses = re.split(r"[,;:/]|\band\b", re.sub(r"\.$", "", description))
        for clause in raw_clauses:
            clean = re.sub(r"^(install|run|define|understand|practice|structure|work with|apply|diagnose|master|use|load|filter|build|implement)\s+", "", clause.strip(), flags=re.IGNORECASE).strip()
            if len(clean) >= 4 and len(clean.split()) <= 6:
                key = clean.lower()
                if key not in seen:
                    seen.add(key)
                    idx = len(items) + 1
                    items.append({
                        "id": f"{node_id}__sub_{idx}",
                        "title": clean[0].upper() + clean[1:],
                        "metadata_filter": {},
                    })
            if len(items) >= 4:
                break

    if not items and title:
        items = [
            {"id": f"{node_id}__sub_1", "title": f"{title} Core Concepts", "metadata_filter": {}},
            {"id": f"{node_id}__sub_2", "title": f"{title} Practice & Examples", "metadata_filter": {}},
        ]
    return items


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
                "subtopics": _normalize_node_subtopics(node_id, [], f"Study {label} core concepts, practical syntax, and applications", label[:100]),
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
            nid = f"{course_slug}_node_{idx}"
            nodes.append({
                "id": nid,
                "title": f"{course_title}: {title}" if idx == 1 else title,
                "category": cat,
                "level": idx,
                "description": desc,
                "subtopics": _normalize_node_subtopics(nid, [], desc, title),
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
    """Ensure every distinct TOC concept from Pinecone Cloud is represented as a node so nothing is omitted from progress."""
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
        cat_l = _norm(category)
        parent_node = next(
            (
                n for n in nodes
                if cat_l and (
                    _norm(n.get("category") or "") == cat_l
                    or _norm(n.get("title") or "") == cat_l
                )
            ),
            None,
        )
        if parent_node is not None:
            existing_subs = list(parent_node.get("subtopics") or [])
            sub_titles_l = {_norm(s.get("title") if isinstance(s, dict) else str(s)) for s in existing_subs}
            if label_l not in sub_titles_l:
                existing_subs.append({
                    "id": f"{parent_node['id']}__sub_{len(existing_subs) + 1}",
                    "title": label[:90],
                    "metadata_filter": meta_filter,
                })
                parent_node["subtopics"] = existing_subs
            continue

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
            "subtopics": _normalize_node_subtopics(node_id, [{"title": label[:90], "metadata_filter": meta_filter}], "", label[:90]),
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
    assessment_summary: str = "No prior diagnostic assessment recorded.",
) -> dict[str, Any]:
    """Generate a structured learning roadmap from course-scoped Pinecone TOC metadata + Groq."""
    resolved_slug = _slugify(course_slug or course_title)
    resolved_id = roadmap_id or f"course_{resolved_slug}_v1"
    _store.clear_tombstones(roadmap_ids=[resolved_id], course_slugs=[resolved_slug])

    matching_toc: list[dict[str, str]] = []
    if use_chroma_toc:
        matching_toc = _extract_vector_toc(course_slug=resolved_slug)
        if not matching_toc:
            all_toc = _extract_vector_toc()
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
                defaultdict(
                    str,
                    {
                        "course_title": course_title,
                        "toc_summary": toc_summary,
                        "level": level,
                        "assessment_summary": assessment_summary,
                    },
                )
            )
            client = get_groq_client()
            completion = await client.chat.completions.create(
                messages=[{"role": "user", "content": prompt}],
                model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
                temperature=0.2,
                max_tokens=3600,
                response_format={"type": "json_object"},
                timeout=25.0,
                stream=False,
            )
            raw_json = (completion.choices[0].message.content or "").strip() if completion.choices else ""
            parsed = _extract_json_object(raw_json)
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

                    nid = str(n.get("id") or f"{resolved_slug}_node_{idx}")
                    ntitle = str(n.get("title") or f"Module {idx}")
                    ndesc = str(n.get("description") or "")
                    nodes.append({
                        "id": nid,
                        "title": ntitle,
                        "category": str(n.get("category") or "Module"),
                        "level": int(n.get("level") or idx),
                        "description": ndesc,
                        "subtopics": _normalize_node_subtopics(nid, n.get("subtopics"), ndesc, ntitle),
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
    """Batch-generate roadmaps for all courses discovered in course_catalog and Pinecone Cloud."""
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


def list_admin_courses() -> list[dict[str, Any]]:
    """List all courses and roadmaps (published, draft, catalog, and Pinecone KB) for Admin management."""
    _, deleted_courses = _store.get_tombstones()
    catalog_docs_by_slug: dict[str, list[str]] = {}
    catalog_by_slug: dict[str, dict[str, Any]] = {}
    for cat in _store.list_course_catalog():
        c_name = cat.get("course_name") or ""
        slug = cat.get("course_slug") or _slugify(c_name)
        if not slug or slug in deleted_courses:
            continue
        catalog_by_slug[slug] = cat
        catalog_docs_by_slug[slug] = list(cat.get("documents") or [])

    items: dict[str, dict[str, Any]] = {}
    roadmap_slugs: set[str] = set()

    for rm in _store.list_roadmaps(include_nodes=True, published_only=False):
        title = rm.get("title") or rm["roadmap_id"]
        slug = rm.get("course_slug") or _slugify(title)
        details = rm.get("course_details") or {}
        roadmap_slugs.add(slug)
        items[f"rm::{rm['roadmap_id']}"] = {
            "course_slug": slug,
            "course_name": title,
            "roadmap_id": rm["roadmap_id"],
            "status": rm.get("status", "published"),
            "level": details.get("level") or "Beginner to Intermediate",
            "node_count": len(rm.get("nodes") or []),
            "source_type": rm.get("source_type", "curated"),
            "has_roadmap": True,
            "documents": list(catalog_docs_by_slug.get(slug) or []),
            "updated_at": rm.get("updated_at") or rm.get("created_at") or "",
        }

    for slug, cat in catalog_by_slug.items():
        if slug in roadmap_slugs:
            continue
        c_name = cat.get("course_name") or ""
        items[f"cat::{slug}"] = {
            "course_slug": slug,
            "course_name": c_name or slug.replace("_", " ").title(),
            "roadmap_id": None,
            "status": "kb_only",
            "level": "Course Material",
            "node_count": 0,
            "source_type": "course_catalog",
            "has_roadmap": False,
            "documents": list(cat.get("documents") or []),
            "updated_at": cat.get("updated_at") or "",
        }

    for entry in _extract_vector_toc():
        doc_title = entry.get("course_name") or entry.get("document_title") or ""
        slug = entry.get("course_slug") or _slugify(doc_title)
        if not slug or slug in deleted_courses or slug in roadmap_slugs or f"cat::{slug}" in items or f"kb::{slug}" in items:
            continue
        items[f"kb::{slug}"] = {
            "course_slug": slug,
            "course_name": doc_title or slug.replace("_", " ").title(),
            "roadmap_id": None,
            "status": "kb_only",
            "level": "Course Material",
            "node_count": 0,
            "source_type": "pinecone_kb",
            "has_roadmap": False,
            "documents": [entry.get("document_title")] if entry.get("document_title") else [],
            "updated_at": "",
        }

    return sorted(items.values(), key=lambda x: (x.get("course_name") or "").lower())


def delete_roadmap_only(roadmap_id: str) -> dict[str, Any] | None:
    """Remove only the roadmap graph (preserving course_catalog & Pinecone vectors)."""
    removed = _store.delete_roadmap(roadmap_id)
    if removed is None:
        return None
    c_slug = removed.get("course_slug") or _slugify(removed.get("title", ""))
    _store.detach_course_from_profiles("", [roadmap_id])
    return {
        "roadmap_id": roadmap_id,
        "course_slug": c_slug,
        "title": removed.get("title", roadmap_id),
    }


def delete_course_completely(
    course_slug: str,
    delete_vectors: bool = True,
    delete_s3: bool = False,
) -> dict[str, Any]:
    """Cascade-remove a course from roadmaps, seeds, course_catalog, profiles, Pinecone, and optionally S3."""
    clean_slug = _slugify(course_slug)
    if not clean_slug:
        raise ValueError("Invalid course slug.")

    matching_roadmaps = [
        rm for rm in _store.list_roadmaps(include_nodes=False, published_only=False)
        if (rm.get("course_slug") or _slugify(rm.get("title", ""))) == clean_slug or rm["roadmap_id"] == course_slug
    ]
    catalog_entries = {
        (cat.get("course_slug") or _slugify(cat.get("course_name", ""))): cat
        for cat in _store.list_course_catalog()
    }
    catalog_entry = catalog_entries.get(clean_slug)
    catalog_docs = list((catalog_entry or {}).get("documents") or [])

    col = None
    probe_has_vectors = False
    if delete_vectors:
        try:
            col = _get_vector_collection_lightweight()
            probe = col.get(where={"course_slug": clean_slug}, limit=1, include=[])
            probe_has_vectors = bool(probe and probe.get("ids"))
        except Exception as vec_exc:
            logger.warning(f"Pinecone vector probe skipped for '{clean_slug}': {vec_exc}")

    kb_present = probe_has_vectors
    if not matching_roadmaps and catalog_entry is None and not kb_present:
        for entry in _extract_vector_toc(course_slug=clean_slug):
            entry_slug = entry.get("course_slug") or _slugify(entry.get("course_name") or entry.get("document_title") or "")
            if entry_slug == clean_slug:
                kb_present = True
                break

    if not matching_roadmaps and catalog_entry is None and not kb_present:
        raise KeyError(f"Course '{course_slug}' not found.")

    removed_roadmaps: list[str] = []
    for rm in matching_roadmaps:
        _store.delete_roadmap(rm["roadmap_id"])
        removed_roadmaps.append(rm["roadmap_id"])

    catalog_removed = _store.delete_course_catalog_entry(clean_slug)
    _store.add_tombstones(roadmap_ids=removed_roadmaps, course_slugs=[clean_slug])
    profiles_updated = _store.detach_course_from_profiles(clean_slug, removed_roadmaps)

    vectors_deleted = False
    if delete_vectors and col is not None and probe_has_vectors:
        try:
            col.delete(where={"course_slug": clean_slug})
            vectors_deleted = True
            try:
                get_retriever().refresh_index()
            except Exception as ref_exc:
                logger.warning(f"BM25 refresh after course deletion skipped: {ref_exc}")
        except Exception as vec_exc:
            logger.warning(f"Pinecone vector cleanup skipped for '{clean_slug}': {vec_exc}")

    s3_deleted_count = 0
    if delete_s3 and S3_DATA.BUCKET_NAME:
        base_dir = S3_DATA.S3_DIRECTORY.rstrip("/")
        prefix = f"{base_dir}/{clean_slug}/"
        deleted_keys: set[str] = set()
        try:
            paginator = S3_DATA.s3_client.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=S3_DATA.BUCKET_NAME, Prefix=prefix):
                keys = [{"Key": obj["Key"]} for obj in (page.get("Contents") or [])]
                if keys:
                    S3_DATA.s3_client.delete_objects(Bucket=S3_DATA.BUCKET_NAME, Delete={"Objects": keys})
                    for k in keys:
                        deleted_keys.add(k["Key"])
            # Also remove catalog-recorded filenames uploaded without explicit course_name
            orphan_keys = []
            for doc_name in catalog_docs:
                clean_doc = str(doc_name).lstrip("/")
                if not clean_doc:
                    continue
                candidate = clean_doc if clean_doc.startswith(f"{base_dir}/") else f"{base_dir}/{clean_doc}"
                if candidate not in deleted_keys:
                    orphan_keys.append({"Key": candidate})
            if orphan_keys:
                S3_DATA.s3_client.delete_objects(Bucket=S3_DATA.BUCKET_NAME, Delete={"Objects": orphan_keys})
                for k in orphan_keys:
                    deleted_keys.add(k["Key"])
            s3_deleted_count = len(deleted_keys)
        except Exception as s3_exc:
            logger.warning(f"S3 cleanup failed for '{clean_slug}': {s3_exc}")

    return {
        "course_slug": clean_slug,
        "removed_roadmaps": removed_roadmaps,
        "catalog_removed": catalog_removed,
        "profiles_detached": profiles_updated,
        "vectors_deleted": vectors_deleted,
        "s3_deleted_count": s3_deleted_count,
    }


def update_admin_roadmap(roadmap_id: str, payload: dict[str, Any]) -> dict[str, Any] | None:
    """Update roadmap metadata (title, level, status) and node attributes."""
    roadmap = _store.get_roadmap(roadmap_id)
    if roadmap is None:
        return None

    details = dict(roadmap.get("course_details") or {})
    if payload.get("title"):
        new_title = str(payload["title"]).strip()
        roadmap["title"] = new_title
        details["title"] = new_title
    if payload.get("level") is not None:
        details["level"] = str(payload["level"]).strip() or details.get("level", "Beginner to Intermediate")
    roadmap["course_details"] = details

    if payload.get("status") in {"draft", "published"}:
        roadmap["status"] = payload["status"]

    patches = {p["id"]: p for p in (payload.get("nodes") or []) if p.get("id")}
    if patches:
        updated_nodes = []
        for node in roadmap.get("nodes") or []:
            patch = patches.get(node.get("id"))
            if patch:
                if patch.get("title"):
                    node["title"] = str(patch["title"]).strip()
                if patch.get("category") is not None:
                    node["category"] = str(patch["category"]).strip() or node.get("category", "Module")
                if patch.get("description") is not None:
                    node["description"] = str(patch["description"]).strip()
                if patch.get("youtube_url") is not None:
                    yt_url = str(patch["youtube_url"]).strip()
                    if yt_url:
                        parsed_vid = _extract_youtube_video_id(yt_url)
                        vids = list(node.get("youtube_videos") or [])
                        if vids:
                            vids[0] = {**vids[0], "url": yt_url, "video_id": parsed_vid}
                        else:
                            vids = [{
                                "title": f"{node.get('title', 'Lesson')} Tutorial",
                                "video_id": parsed_vid,
                                "url": yt_url,
                                "channel": "YouTube",
                            }]
                        node["youtube_videos"] = vids
                    else:
                        node["youtube_videos"] = []
            updated_nodes.append(node)
        roadmap["nodes"] = updated_nodes

    roadmap["updated_at"] = _utc_now_iso()
    return _store.save_roadmap(roadmap)


def _get_admin_user_ids() -> set[str]:
    raw = os.getenv("ADMIN_USER_IDS", "admin")
    return {item.strip().lower() for item in raw.split(",") if item.strip()}


def is_admin_user(user_id: str | None = None, admin_key: str | None = None) -> bool:
    """Verify whether the caller has admin privileges via ADMIN_USER_IDS and optional ADMIN_PASSCODE."""
    clean_uid = (user_id or "").strip().lower()
    expected_passcode = os.getenv("ADMIN_PASSCODE", "").strip()
    admin_ids = _get_admin_user_ids()

    if expected_passcode:
        if not admin_key or not hmac.compare_digest(admin_key.strip(), expected_passcode):
            return False
        return (not admin_ids) or (clean_uid in admin_ids)

    return bool(clean_uid) and clean_uid in admin_ids


def _sanitize_profile_for_client(profile: dict[str, Any] | None) -> dict[str, Any] | None:
    if not profile:
        return None
    sanitized = dict(profile)
    sanitized.pop("passcode_hash", None)
    return sanitized


def get_authenticated_session(
    user_id: str,
    role: str = "student",
    name: str | None = None,
) -> dict[str, Any]:
    """Return authoritative profile, onboarding requirement, and suggestions for a JWT-authenticated user."""
    clean_uid = user_id.strip()
    is_admin = role == "admin"
    resolved_role = "admin" if is_admin else "student"
    profile = _store.get_user_profile(clean_uid)
    require_onboarding = not (profile and profile.get("active_roadmap_id"))
    return {
        "user_id": clean_uid,
        "name": (profile or {}).get("name") or (name or clean_uid),
        "role": resolved_role,
        "is_admin": is_admin,
        "require_onboarding": require_onboarding,
        "profile": _sanitize_profile_for_client(profile),
        "suggestions": get_course_suggestions(),
    }


def login_user(
    user_id: str,
    name: str | None = None,
    role: str = "student",
    admin_key: str | None = None,
    password: str | None = None,
) -> dict[str, Any]:
    """Verify student passcode/PIN or admin credentials and return onboarding state."""
    clean_uid = user_id.strip()
    supplied_secret = (password if password is not None else admin_key) or ""
    supplied_secret = supplied_secret.strip()

    if role == "admin":
        admin_ok = is_admin_user(user_id=clean_uid, admin_key=supplied_secret or None)
        if not admin_ok:
            raise PermissionError("Invalid admin user ID or passcode.")
    else:
        admin_ok = False

    resolved_role = "admin" if admin_ok else "student"
    profile = _store.get_user_profile(clean_uid)

    if resolved_role == "student":
        stored_hash = str((profile or {}).get("passcode_hash") or "").strip()
        if stored_hash:
            if not supplied_secret or not verify_passcode(supplied_secret, stored_hash):
                raise PermissionError("Invalid Student ID or Password / PIN.")
        elif supplied_secret:
            # Bind passcode on first student sign-in or legacy profile upgrade
            if len(supplied_secret) < 4:
                raise PermissionError("Password / PIN must be at least 4 characters.")
            new_hash = hash_passcode(supplied_secret)
            if profile is None:
                profile = {
                    "user_id": clean_uid,
                    "name": (name or "").strip() or clean_uid,
                    "role": "student",
                    "passcode_hash": new_hash,
                    "enrolled_roadmaps": [],
                    "created_at": _utc_now_iso(),
                    "updated_at": _utc_now_iso(),
                }
            else:
                profile["passcode_hash"] = new_hash
                if name and not profile.get("name"):
                    profile["name"] = name.strip()
                profile["updated_at"] = _utc_now_iso()
            _store.upsert_user_profile(profile)

    if profile:
        changed = False
        if name and not profile.get("name"):
            profile["name"] = name.strip()
            changed = True
        if profile.get("role") != resolved_role:
            profile["role"] = resolved_role
            changed = True
        if changed:
            profile["updated_at"] = _utc_now_iso()
            _store.upsert_user_profile(profile)

    require_onboarding = not (profile and profile.get("active_roadmap_id"))
    return {
        "user_id": clean_uid,
        "name": (profile or {}).get("name") or (name or clean_uid),
        "role": resolved_role,
        "is_admin": admin_ok,
        "require_onboarding": require_onboarding,
        "profile": _sanitize_profile_for_client(profile),
        "suggestions": get_course_suggestions(),
    }


def _build_fallback_assessment_questions(
    course_title: str,
    skill_level: str,
    topics: list[str],
) -> list[dict[str, Any]]:
    """Deterministic 5-question diagnostic fallback when Groq is unavailable."""
    clean_topics = [t for t in topics if t][:5]
    default_topics = [
        f"{course_title} Core Foundations",
        f"{course_title} Data & Syntax",
        f"{course_title} Applied Workflows",
        f"{course_title} Debugging & Testing",
        f"{course_title} Best Practices",
    ]
    while len(clean_topics) < 5:
        clean_topics.append(default_topics[len(clean_topics)])

    level_focus = {
        "zero": ("first-principles terminology and setup", "learning core purpose and step-by-step setup", "skipping foundational concepts"),
        "beginner": ("foundational concept", "starting syntax and setup", "guessing without checking"),
        "intermediate": ("practical workflow", "modular, maintainable implementation", "hardcoding brittle steps"),
        "professional": ("scalable architecture", "profiling bottlenecks and edge-case handling", "ignoring concurrency or memory limits"),
    }.get(skill_level, ("core concept", "structured practice", "skipping verification"))

    questions: list[dict[str, Any]] = []
    for idx, topic in enumerate(clean_topics[:5], start=1):
        correct_opt = f"Applying {level_focus[1]} tailored to {topic}"
        distractors = [
            f"Avoiding {topic} completely during implementation",
            f"Relying on {level_focus[2]} for {topic}",
            f"Treating {topic} as unrelated to {course_title}",
        ]
        correct_idx = idx % 4
        options = list(distractors)
        options.insert(correct_idx, correct_opt)
        questions.append({
            "id": f"q{idx}",
            "topic": topic[:60],
            "difficulty": skill_level,
            "question": f"At a {skill_level} level in {course_title}, which practice best supports {topic}?",
            "options": options,
            "correct_index": correct_idx,
            "explanation": f"Effective mastery of {topic} relies on {level_focus[1]}.",
        })
    return questions


def _collect_course_topics_and_toc(course_title: str) -> tuple[list[str], str]:
    """Collect concept names and formatted TOC context from existing roadmap or Pinecone Cloud."""
    resolved_slug = _slugify(course_title)
    existing_rm = _find_matching_roadmap(course_title)
    topics: list[str] = []
    toc_lines: list[str] = []

    if existing_rm and existing_rm.get("nodes"):
        for node in existing_rm["nodes"]:
            title = str(node.get("title") or "").strip()
            desc = str(node.get("description") or "").strip()
            if title:
                topics.append(title)
                toc_lines.append(f"- Topic: {title} ({node.get('category', 'Module')}): {desc}")

    matching_toc = _extract_vector_toc(course_slug=resolved_slug)
    if not matching_toc:
        all_toc = _extract_vector_toc()
        matching_toc = [
            e for e in all_toc
            if course_title.lower() in (e.get("course_name", "") + " " + e.get("document_title", "") + " " + e.get("chapter", "")).lower()
        ]
    for e in matching_toc[:30]:
        label, category, _ = _toc_concept_info(e, course_title)
        if label and label not in topics:
            topics.append(label)
        toc_lines.append(
            f"- Doc: {e['document_title']} | Chapter: {e['chapter']} | Section: {e['section']} | Heading: {e['heading']}"
        )

    toc_summary = "\n".join(toc_lines[:35]) if toc_lines else f"Course Title: {course_title} (standard syllabus concepts)."
    return topics, toc_summary


async def generate_diagnostic_assessment(
    user_id: str,
    course_title: str,
    skill_level: str = "beginner",
    learning_goal: str = "",
) -> dict[str, Any]:
    """Generate a 5-question level-calibrated diagnostic assessment for an available course and persist answer key."""
    clean_uid = user_id.strip()
    raw_course = course_title.strip()
    matched_course = _resolve_available_course(raw_course)
    if matched_course is None:
        raise ValueError(f"Course '{raw_course}' is not available. Please select an available course.")
    clean_course = str(matched_course.get("title") or raw_course).strip()
    norm_level = _normalize_skill_level(skill_level)
    topics, toc_summary = _collect_course_topics_and_toc(clean_course)

    questions: list[dict[str, Any]] = []
    if isinstance(_DIAGNOSTIC_ASSESSMENT_TEMPLATE, str) and _DIAGNOSTIC_ASSESSMENT_TEMPLATE.strip():
        try:
            prompt = _DIAGNOSTIC_ASSESSMENT_TEMPLATE.format_map(
                defaultdict(
                    str,
                    {
                        "course_title": clean_course,
                        "skill_level": norm_level,
                        "toc_summary": toc_summary,
                    },
                )
            )
            client = get_groq_client()
            completion = await client.chat.completions.create(
                messages=[{"role": "user", "content": prompt}],
                model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
                temperature=0.3,
                max_tokens=3200,
                response_format={"type": "json_object"},
                timeout=25.0,
                stream=False,
            )
            raw_json = (completion.choices[0].message.content or "").strip() if completion.choices else ""
            parsed = _extract_json_object(raw_json)
            raw_qs = parsed.get("questions") if isinstance(parsed, dict) else None
            if isinstance(raw_qs, list):
                for idx, q in enumerate(raw_qs[:5], start=1):
                    if not isinstance(q, dict):
                        continue
                    opts = [str(o).strip() for o in (q.get("options") or []) if str(o).strip()]
                    prompt_txt = str(q.get("question") or "").strip()
                    if len(opts) < 4 or not prompt_txt:
                        continue
                    c_idx = int(q.get("correct_index") or 0)
                    if c_idx < 0 or c_idx >= 4:
                        c_idx = 0
                    questions.append({
                        "id": f"q{idx}",
                        "topic": str(q.get("topic") or (topics[idx - 1] if idx - 1 < len(topics) else clean_course)).strip(),
                        "difficulty": norm_level,
                        "question": prompt_txt,
                        "options": opts[:4],
                        "correct_index": c_idx,
                        "explanation": str(q.get("explanation") or "").strip(),
                    })
        except Exception as exc:
            logger.warning(f"LLM diagnostic assessment generation failed for '{clean_course}', using fallback: {exc}")

    if len(questions) < 5:
        fallback_qs = _build_fallback_assessment_questions(clean_course, norm_level, topics)
        existing_ids = {q["id"] for q in questions}
        for fq in fallback_qs:
            if len(questions) >= 5:
                break
            next_id = f"q{len(questions) + 1}"
            if next_id not in existing_ids:
                fq["id"] = next_id
                questions.append(fq)
                existing_ids.add(next_id)

    assessment_id = f"assess_{uuid.uuid4().hex[:12]}"
    session_doc = {
        "assessment_id": assessment_id,
        "user_id": clean_uid,
        "course_title": clean_course,
        "course_slug": _slugify(clean_course),
        "skill_level": norm_level,
        "learning_goal": learning_goal.strip(),
        "questions": questions[:5],
        "created_at": _utc_now_iso(),
    }
    _store.save_pending_assessment(session_doc)

    public_questions = [
        {
            "id": q["id"],
            "topic": q["topic"],
            "difficulty": q["difficulty"],
            "question": q["question"],
            "options": q["options"],
        }
        for q in session_doc["questions"]
    ]
    return {
        "assessment_id": assessment_id,
        "course_title": clean_course,
        "skill_level": norm_level,
        "total_questions": len(public_questions),
        "questions": public_questions,
    }


async def submit_diagnostic_assessment(
    user_id: str,
    assessment_id: str,
    course_title: str,
    skill_level: str,
    answers: dict[str, int],
    learning_goal: str = "",
    name: str | None = None,
) -> dict[str, Any]:
    """Grade the 5-question diagnostic assessment, persist score + course details, and build personalized roadmap."""
    clean_uid = user_id.strip()
    raw_course = course_title.strip()
    matched_course = _resolve_available_course(raw_course)
    if matched_course is None:
        raise ValueError(f"Course '{raw_course}' is not available. Please select an available course.")
    clean_course = str(matched_course.get("title") or raw_course).strip()
    norm_level = _normalize_skill_level(skill_level)
    pending = _store.get_pending_assessment(assessment_id)
    if pending is None:
        raise ValueError(f"Assessment session '{assessment_id}' was not found or expired.")

    questions = pending.get("questions") or []
    score = 0
    weak_topics: list[str] = []
    strong_topics: list[str] = []
    question_results: list[dict[str, Any]] = []

    for q in questions:
        qid = q["id"]
        selected_raw = answers.get(qid)
        selected_idx = int(selected_raw) if selected_raw is not None else -1
        correct_idx = int(q.get("correct_index", 0))
        is_correct = selected_idx == correct_idx
        topic = str(q.get("topic") or clean_course).strip()

        if is_correct:
            score += 1
            if topic not in strong_topics:
                strong_topics.append(topic)
        else:
            if topic not in weak_topics:
                weak_topics.append(topic)

        question_results.append({
            "id": qid,
            "topic": topic,
            "question": q["question"],
            "selected_index": selected_idx,
            "correct_index": correct_idx,
            "is_correct": is_correct,
            "explanation": q.get("explanation") or "",
        })

    total_questions = len(questions) or 5
    score_percent = round((score / total_questions) * 100)

    level_ladder = ["zero", "beginner", "intermediate", "professional"]
    lvl_idx = level_ladder.index(norm_level) if norm_level in level_ladder else 1
    if score_percent >= 80 and lvl_idx < len(level_ladder) - 1:
        evaluated_level = level_ladder[lvl_idx + 1]
    elif score_percent < 40 and lvl_idx > 0:
        evaluated_level = level_ladder[lvl_idx - 1]
    else:
        evaluated_level = norm_level

    existing_profile = _store.get_user_profile(clean_uid) or {}
    resolved_name = (name or existing_profile.get("name") or clean_uid).strip()
    existing_rm = _find_matching_roadmap(clean_course)
    resolved_course_name = existing_rm["title"] if existing_rm else clean_course
    resolved_slug = (existing_rm.get("course_slug") if existing_rm else None) or _slugify(resolved_course_name)
    now = _utc_now_iso()

    assessment_record = {
        "assessment_id": assessment_id,
        "user_id": clean_uid,
        "studentName": resolved_name,
        "courseName": resolved_course_name,
        "courseSlug": resolved_slug,
        "course_name": resolved_course_name,
        "course_slug": resolved_slug,
        "title": f"{resolved_course_name} Diagnostic Assessment",
        "declared_level": norm_level,
        "evaluated_level": evaluated_level,
        "learning_goal": learning_goal.strip(),
        "score": score,
        "total_questions": total_questions,
        "score_percent": score_percent,
        "weakTopics": weak_topics,
        "strongTopics": strong_topics,
        "weak_topics": weak_topics,
        "strong_topics": strong_topics,
        "question_results": question_results,
        "submittedAt": now,
    }
    _store.save_assessment_result(assessment_record)

    assessment_summary = (
        f"Declared Level: {norm_level}; Evaluated Level: {evaluated_level}; "
        f"Diagnostic Score: {score}/{total_questions} ({score_percent}%); "
        f"Weak Topics: {', '.join(weak_topics) or 'None'}; "
        f"Strong Topics: {', '.join(strong_topics) or 'None'}; "
        f"Learning Goal: {learning_goal.strip() or 'Master full course'}."
    )

    if existing_rm is None:
        roadmap = await generate_roadmap(
            course_title=resolved_course_name,
            course_slug=resolved_slug,
            level=f"{norm_level.capitalize()} (Assessed: {evaluated_level.capitalize()})",
            status="published",
            use_chroma_toc=True,
            fetch_youtube=True,
            assessment_summary=assessment_summary,
        )
    else:
        roadmap = existing_rm

    enrolled = list(dict.fromkeys([*(existing_profile.get("enrolled_roadmaps") or []), roadmap["roadmap_id"]]))
    profile = {
        "user_id": clean_uid,
        "name": resolved_name,
        "role": existing_profile.get("role") or "student",
        **({"passcode_hash": existing_profile["passcode_hash"]} if existing_profile.get("passcode_hash") else {}),
        "selected_course": roadmap["title"],
        "active_roadmap_id": roadmap["roadmap_id"],
        "active_course_slug": roadmap.get("course_slug") or resolved_slug,
        "skill_level": norm_level,
        "evaluated_level": evaluated_level,
        "latest_assessment_score": score,
        "latest_assessment_total": total_questions,
        "latest_assessment_percent": score_percent,
        "learning_goal": learning_goal.strip(),
        "enrolled_roadmaps": enrolled,
        "created_at": existing_profile.get("created_at") or now,
        "updated_at": now,
    }
    _store.upsert_user_profile(profile)

    merged_roadmap = get_merged_roadmap(roadmap["roadmap_id"], user_id=clean_uid)
    return {
        "assessment": assessment_record,
        "profile": _sanitize_profile_for_client(profile),
        "roadmap": merged_roadmap,
    }


async def complete_onboarding(
    user_id: str,
    selected_course: str,
    skill_level: str = "beginner",
    learning_goal: str = "",
    name: str | None = None,
) -> dict[str, Any]:
    """Persist onboarding course choice for an available course and ensure an active roadmap exists."""
    clean_uid = user_id.strip()
    raw_course = selected_course.strip()
    matched_course = _resolve_available_course(raw_course)
    if matched_course is None:
        raise ValueError(f"Course '{raw_course}' is not available. Please select an available course.")
    clean_course = str(matched_course.get("title") or raw_course).strip()
    norm_level = _normalize_skill_level(skill_level)

    roadmap = _find_matching_roadmap(clean_course)
    if roadmap is None:
        roadmap = await generate_roadmap(
            course_title=clean_course,
            level=norm_level.capitalize(),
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
        "role": existing.get("role") or "student",
        **({"passcode_hash": existing["passcode_hash"]} if existing.get("passcode_hash") else {}),
        "selected_course": roadmap["title"],
        "active_roadmap_id": roadmap["roadmap_id"],
        "active_course_slug": roadmap.get("course_slug") or _slugify(roadmap["title"]),
        "skill_level": norm_level,
        "learning_goal": learning_goal.strip(),
        "enrolled_roadmaps": enrolled,
        "created_at": existing.get("created_at") or now,
        "updated_at": now,
    }
    _store.upsert_user_profile(profile)

    merged_roadmap = get_merged_roadmap(roadmap["roadmap_id"], user_id=clean_uid)
    return {"profile": _sanitize_profile_for_client(profile), "roadmap": merged_roadmap}


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object from LLM output, stripping markdown fences or surrounding prose."""
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", (raw_text or "").strip(), flags=re.IGNORECASE | re.DOTALL).strip()
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass
    match = re.search(r"\{[\s\S]*\}", cleaned)
    if match:
        parsed = json.loads(match.group(0))
        if isinstance(parsed, dict):
            return parsed
    raise ValueError("No valid JSON object found in LLM output.")


def _match_topic_badge(
    node_title: str,
    weak_topics: list[str],
    strong_topics: list[str],
    course_title: str = "",
) -> str | None:
    title_l = re.sub(r"\s+", " ", (node_title or "").strip().lower())
    if not title_l:
        return None

    # 1. Exact / phrase match takes precedence so strong topics aren't overridden by a generic word
    for wt in weak_topics:
        wt_l = re.sub(r"\s+", " ", str(wt).strip().lower())
        if wt_l and (wt_l == title_l or wt_l in title_l or title_l in wt_l):
            return "needs_review"
    for st in strong_topics:
        st_l = re.sub(r"\s+", " ", str(st).strip().lower())
        if st_l and (st_l == title_l or st_l in title_l or title_l in st_l):
            return "mastered"

    # 2. Domain-token overlap ignoring generic/course-title words
    stop_words = {
        "the", "and", "for", "with", "into", "from", "core", "basics", "basic",
        "fundamentals", "fundamental", "introduction", "intro", "overview", "setup",
        "course", "module", "chapter", "best", "practices", "practice", "development",
        "programming", "analysis", "data", "science", "backend", "frontend", "advanced",
        "intermediate", "beginner", "professional", "getting", "started",
    }
    if course_title:
        stop_words.update(w for w in re.findall(r"[a-z0-9]+", course_title.lower()) if len(w) > 2)

    title_words = {w for w in re.findall(r"[a-z0-9]+", title_l) if len(w) > 2 and w not in stop_words}
    if not title_words:
        return None

    for wt in weak_topics:
        wt_words = {w for w in re.findall(r"[a-z0-9]+", str(wt).lower()) if len(w) > 2 and w not in stop_words}
        overlap = title_words & wt_words
        if len(overlap) >= 2 or (len(overlap) == 1 and (len(title_words) == 1 or len(wt_words) == 1)):
            return "needs_review"

    for st in strong_topics:
        st_words = {w for w in re.findall(r"[a-z0-9]+", str(st).lower()) if len(w) > 2 and w not in stop_words}
        overlap = title_words & st_words
        if len(overlap) >= 2 or (len(overlap) == 1 and (len(title_words) == 1 or len(st_words) == 1)):
            return "mastered"

    return None


def get_merged_roadmap(roadmap_id: str, user_id: str | None = None) -> dict[str, Any] | None:
    """Return roadmap graph merged with student progress and assessment weak/strong topic badges."""
    roadmap = _store.get_roadmap(roadmap_id)
    if roadmap is None:
        return None

    course_slug = roadmap.get("course_slug") or _slugify(roadmap.get("title", ""))
    progress = _store.get_progress(user_id, roadmap_id) if user_id else {"node_states": {}}
    node_states = progress.get("node_states") or {}
    assessment = (
        get_latest_student_assessment(user_id, course_slug=course_slug, course_name=roadmap.get("title"))
        if user_id
        else None
    )
    if assessment is None and user_id:
        assessment = _store.get_local_assessment(user_id, course_slug=course_slug)

    weak_topics = [str(t) for t in (assessment.get("weak_topics") or [])] if assessment else []
    strong_topics = [str(t) for t in (assessment.get("strong_topics") or [])] if assessment else []

    enriched_nodes = []
    completed_count = 0
    total_subtopics = 0
    completed_subtopics = 0
    for node in roadmap.get("nodes") or []:
        nid = node["id"]
        state_entry = node_states.get(nid) or {}
        status = state_entry.get("status") or "pending"
        if status == "completed":
            completed_count += 1
        badge = _match_topic_badge(
            node.get("title", ""),
            weak_topics,
            strong_topics,
            course_title=roadmap.get("title", ""),
        )
        raw_subtopics = _normalize_node_subtopics(
            nid,
            node.get("subtopics"),
            node.get("description", ""),
            node.get("title", ""),
        )
        saved_sub_states = dict(state_entry.get("subtopic_states") or {})
        enriched_subs = []
        for sub in raw_subtopics:
            sid = sub["id"]
            sub_status = saved_sub_states.get(sid) or ("completed" if status == "completed" else "pending")
            if sub_status == "completed":
                completed_subtopics += 1
            total_subtopics += 1
            sub_badge = _match_topic_badge(
                sub["title"],
                weak_topics,
                strong_topics,
                course_title=roadmap.get("title", ""),
            )
            enriched_subs.append({
                **sub,
                "status": sub_status,
                "assessment_badge": sub_badge,
            })

        enriched_nodes.append({
            **node,
            "subtopics": enriched_subs,
            "status": status,
            "assessment_badge": badge,
            "updated_at": state_entry.get("updated_at"),
        })

    total_nodes = len(enriched_nodes)
    progress_percent = (
        round((completed_subtopics / total_subtopics) * 100)
        if total_subtopics
        else (round((completed_count / total_nodes) * 100) if total_nodes else 0)
    )

    assessment_info = None
    if assessment:
        assessment_info = {
            "score": assessment.get("score"),
            "total_questions": assessment.get("total_questions"),
            "score_percent": assessment.get("score_percent"),
            "declared_level": assessment.get("declared_level"),
            "evaluated_level": assessment.get("evaluated_level"),
        }

    return {
        **roadmap,
        "course_slug": course_slug,
        "nodes": enriched_nodes,
        "summary": {
            "total_nodes": total_nodes,
            "completed_count": completed_count,
            "total_subtopics": total_subtopics,
            "completed_subtopics": completed_subtopics,
            "progress_percent": progress_percent,
            "weak_topics": weak_topics,
            "strong_topics": strong_topics,
            "assessment": assessment_info,
        },
    }


def update_progress(
    roadmap_id: str,
    user_id: str,
    node_id: str,
    status: str,
    subtopic_id: str | None = None,
) -> dict[str, Any] | None:
    """Persist node or subtopic status and return updated merged roadmap summary."""
    roadmap = _store.get_roadmap(roadmap_id)
    if roadmap is None:
        return None
    target_node = next((n for n in (roadmap.get("nodes") or []) if n["id"] == node_id), None)
    if target_node is None:
        raise ValueError(f"Node '{node_id}' does not exist in roadmap '{roadmap_id}'.")
    norm_subs = _normalize_node_subtopics(
        node_id,
        target_node.get("subtopics"),
        target_node.get("description", ""),
        target_node.get("title", ""),
    )
    sub_ids = [s["id"] for s in norm_subs]
    if subtopic_id and subtopic_id not in sub_ids:
        raise ValueError(f"Subtopic '{subtopic_id}' does not exist on node '{node_id}'.")
    _store.update_node_progress(
        user_id=user_id,
        roadmap_id=roadmap_id,
        node_id=node_id,
        status=status,
        subtopic_id=subtopic_id,
        subtopic_ids=sub_ids,
    )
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
        collection = _get_vector_collection_lightweight()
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
