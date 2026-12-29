import logging
import os

import chromadb
from chromadb.config import Settings as ChromaSettings

from . import constant as CONSTANT

logger = logging.getLogger(__name__)

_vector_client = None


def get_vector_client(persist_directory: str | None = None):
    """Return cached local persistent ChromaDB client."""
    global _vector_client
    if _vector_client is not None:
        return _vector_client

    target_dir = (persist_directory or os.getenv("CHROMA_DIRS") or CONSTANT.CHROMA_DIRS).strip()
    os.makedirs(target_dir, exist_ok=True)
    logger.info(f"Using local persistent ChromaDB at '{target_dir}'...")
    settings = ChromaSettings(anonymized_telemetry=False)
    _vector_client = chromadb.PersistentClient(path=target_dir, settings=settings)
    return _vector_client
