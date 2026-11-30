import logging
import os

from dotenv import load_dotenv
from pymongo import MongoClient

from . import constant as CONSTANT

load_dotenv()

logger = logging.getLogger(__name__)

_mongo_client: MongoClient | None = None


def mongodb_conn():
    """Return the MongoDB collection for chat history using lazy client initialization."""
    global _mongo_client
    try:
        if _mongo_client is None:
            mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
            _mongo_client = MongoClient(mongo_uri, serverSelectionTimeoutMS=2000)
        db_name = os.getenv("MONGO_DB", "StudentDB")
        collection_name = os.getenv("MONGO_COLLECTION", CONSTANT.CHAT_HISTORY_COLLECTION)
        student_db = _mongo_client[db_name]
        return student_db.get_collection(collection_name)
    except Exception as exc:
        logger.warning(f"MongoDB connection unavailable: {exc}")
        return None
