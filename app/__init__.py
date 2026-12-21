import logging
import os
import time

import chromadb
from chromadb.config import Settings as ChromaSettings
from dotenv import load_dotenv
from pymongo import MongoClient

from . import constant as CONSTANT

load_dotenv()

logger = logging.getLogger(__name__)

_mongo_client: MongoClient | None = None
_mongo_unavailable_until: float = 0.0
_mongo_indexes_initialized: bool = False
_MONGO_RETRY_COOLDOWN_SEC = 60.0
_chroma_client = None


def _ensure_mongo_indexes(db) -> None:
    """Create unique and lookup indexes for LMS collections once per process."""
    global _mongo_indexes_initialized
    if _mongo_indexes_initialized:
        return
    try:
        db[CONSTANT.ROADMAPS_COLLECTION].create_index("roadmap_id", unique=True)
        db[CONSTANT.ROADMAPS_COLLECTION].create_index([("status", 1), ("course_slug", 1)])
        db[CONSTANT.USER_PROFILES_COLLECTION].create_index("user_id", unique=True)
        db[CONSTANT.ROADMAP_PROGRESS_COLLECTION].create_index(
            [("user_id", 1), ("roadmap_id", 1)], unique=True
        )
        db[CONSTANT.COURSE_CATALOG_COLLECTION].create_index("course_slug", unique=True)
        db[CONSTANT.ASSESSMENTS_COLLECTION].create_index(
            [("userId", 1), ("courseId", 1), ("submittedAt", -1)]
        )
        _mongo_indexes_initialized = True
    except Exception as exc:
        logger.warning(f"MongoDB index setup skipped: {exc}")


def mongodb_conn(collection_name: str | None = None, db_name: str | None = None):
    """Return a MongoDB collection using lazy initialization and fast-fail cooldown when offline."""
    global _mongo_client, _mongo_unavailable_until
    if time.monotonic() < _mongo_unavailable_until:
        return None
    try:
        if _mongo_client is None:
            mongo_uri = os.getenv("MONGO_URI", "mongodb://admin:Admin%401234@localhost:27017/?authSource=admin")
            timeout_ms = int(os.getenv("MONGO_TIMEOUT_MS", "500"))
            _mongo_client = MongoClient(mongo_uri, serverSelectionTimeoutMS=timeout_ms)
            _mongo_client.admin.command("ping")
        resolved_db = db_name or os.getenv("MONGO_DB", CONSTANT.MONGO_DB_NAME)
        resolved_collection = collection_name or os.getenv("MONGO_COLLECTION", CONSTANT.CHAT_HISTORY_COLLECTION)
        student_db = _mongo_client[resolved_db]
        if resolved_db == CONSTANT.MONGO_DB_NAME:
            _ensure_mongo_indexes(student_db)
        return student_db.get_collection(resolved_collection)
    except Exception as exc:
        logger.warning(f"MongoDB connection unavailable (cooling down {_MONGO_RETRY_COOLDOWN_SEC:.0f}s): {exc}")
        _mongo_client = None
        _mongo_unavailable_until = time.monotonic() + _MONGO_RETRY_COOLDOWN_SEC
        return None


def get_chroma_client(persist_directory: str = CONSTANT.CHROMA_DIRS):
    """Return cached ChromaDB client (Cloud when USE_CHROMA_CLOUD=true with credentials, else local persistent)."""
    global _chroma_client
    if _chroma_client is not None:
        return _chroma_client
    use_cloud = os.getenv("USE_CHROMA_CLOUD", "").strip().lower() in {"1", "true", "yes"}
    api_key = os.getenv("CHROMA_API_KEY", "").strip()
    tenant = os.getenv("TENANT", "").strip()
    database = os.getenv("DATABASE", "").strip()
    settings = ChromaSettings(anonymized_telemetry=False)
    if use_cloud and api_key and tenant and database:
        _chroma_client = chromadb.CloudClient(api_key=api_key, tenant=tenant, database=database, settings=settings)
    else:
        _chroma_client = chromadb.PersistentClient(path=persist_directory, settings=settings)
    return _chroma_client
