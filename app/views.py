import asyncio
import logging
import os
import re
from collections import defaultdict

import yaml
from dotenv import load_dotenv
from groq import AsyncGroq

from .retriever import HybridRetrieval

load_dotenv()

logger = logging.getLogger(__name__)

PROMPT_PATH = os.path.join(os.path.dirname(__file__), "../prompts.yaml")
with open(PROMPT_PATH, "r", encoding="utf-8") as f:
    prompts = yaml.safe_load(f)

lms_config = prompts.get("chatbot_lms", {}).get("LMS", {})
prompt_template = lms_config.get("prompt_template", "")

_retriever: HybridRetrieval | None = None
_groq_client: AsyncGroq | None = None


def get_retriever() -> HybridRetrieval:
    global _retriever
    if _retriever is None:
        _retriever = HybridRetrieval()
    return _retriever


def get_groq_client() -> AsyncGroq:
    global _groq_client
    if _groq_client is None:
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            raise ValueError("GROQ_API_KEY environment variable is not set")
        _groq_client = AsyncGroq(api_key=api_key)
    return _groq_client


def _parse_model_config(raw_config: object) -> tuple[float, int, float]:
    """Extract (temperature, max_tokens, top_p) from YAML model_config."""
    default_temp, default_max_tokens, default_top_p = 0.3, 4500, 0.5
    if not isinstance(raw_config, (list, tuple)) or len(raw_config) < 3:
        return default_temp, default_max_tokens, default_top_p
    try:
        return float(raw_config[0]), int(raw_config[1]), float(raw_config[2])
    except (TypeError, ValueError):
        return default_temp, default_max_tokens, default_top_p


def _extract_used_sources(text: str, source_map: dict[str, dict]) -> list[dict]:
    """Match cited [Source-N] tags or URLs mentioned in the generated response."""
    used_sources: list[dict] = []
    seen_urls: set[str] = set()

    for num in dict.fromkeys(re.findall(r"\bSource-(\d+)\b", text)):
        tag = f"[Source-{num}]"
        meta = source_map.get(tag)
        if not meta:
            continue
        url = meta.get("source_url", "")
        if url and url not in seen_urls:
            seen_urls.add(url)
            used_sources.append(meta)

    url_to_meta = {meta["source_url"]: meta for meta in source_map.values() if meta.get("source_url")}
    for raw_url in re.findall(r"https?://[^\s\]|,)]+", text):
        clean_url = raw_url.rstrip(".,;:")
        meta = url_to_meta.get(clean_url) or url_to_meta.get(raw_url)
        if meta and meta["source_url"] not in seen_urls:
            seen_urls.add(meta["source_url"])
            used_sources.append(meta)

    return used_sources


def _clean_answer_text(text: str) -> str:
    """Remove source citation tags, trailing Sources lines, bracketed URLs, and --:[...] headings from answer text."""
    cleaned = re.sub(
        r"(?im)^\s*(?:used\s+)?sources?\s*:\s*(?:(?:\[[^\]]*\bSource-\d+\b[^\]]*\]|\bSource-\d+\b|https?://\S+|none)[,\s|;]*)+$",
        "",
        text,
    )
    cleaned = re.sub(r"[ \t]*\[[^\]]*\bSource-\d+\b[^\]]*\](?=[.,;:!?]?(?:\s|$))", "", cleaned)
    cleaned = re.sub(r"(?m)^\s*\[https?://[^\]]+\]\s*$", "", cleaned)
    cleaned = re.sub(r"(?m)^\s*--:\[[^\]]*\]\s*$", "", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


async def generate_rag_response(
    query: str,
    platform: str = "web",
    language: str = "English",
    lms_name: str | None = None,
) -> dict:
    """Execute hybrid search, format retrieved context using the LMS RAG prompt, generate an LLM response, and return relevant sources."""
    try:
        logger.info(f"Running hybrid search for query: {query}")

        active_retriever = get_retriever()
        hybrid_search = getattr(active_retriever, "hybrid_search", None)

        if not callable(hybrid_search):
            raise AttributeError("Retriever does not have hybrid_search method")

        if asyncio.iscoroutinefunction(hybrid_search):
            search_results = await hybrid_search(query=query)
        else:
            search_results = await asyncio.to_thread(hybrid_search, query=query)

        empty_msg = "The exact information you are looking for is not available at the moment."

        if not search_results:
            return {"answer": empty_msg, "sources": []}

        context: list[str] = []
        source_map: dict[str, dict] = {}

        for idx, hit in enumerate(search_results, start=1):
            source_data = hit.get("source") if isinstance(hit.get("source"), dict) else {}
            source_url = str(hit.get("source_url") or source_data.get("source_url") or "").strip()
            title = str(hit.get("title") or source_data.get("title") or source_data.get("document_name") or source_data.get("source") or f"Document-{idx}").strip()
            chapter = str(hit.get("chapter") or source_data.get("chapter") or "").strip()
            heading = str(hit.get("heading") or source_data.get("heading") or source_data.get("section") or "").strip()
            text_content = str(hit.get("content") or hit.get("text") or "").strip()

            if not text_content:
                continue

            tag = f"[Source-{idx}]"

            if source_url:
                source_map[tag] = {
                    "id": tag,
                    "source_url": source_url,
                    "title": title,
                    "chapter": chapter,
                    "heading": heading,
                }

            meta_line = " | ".join(part for part in (title, chapter, heading) if part)
            context.append(f"{tag} ({meta_line})\n{text_content}" if meta_line else f"{tag}\n{text_content}")

        if not context:
            return {"answer": empty_msg, "sources": []}

        formatted_context = "\n\n---\n\n".join(context)

        if not isinstance(prompt_template, str) or not prompt_template.strip():
            raise ValueError("Expected non-empty string for chatbot_lms.LMS.prompt_template")

        raw_client = str(lms_config.get("client") or "").strip()
        resolved_lms_name = lms_name or os.getenv("LMS_NAME") or ("" if "{lms_name}" in raw_client else raw_client) or "LMS"

        template_vars = defaultdict(
            str,
            {
                "context": formatted_context,
                "user_prompt": query,
                "lms_name": resolved_lms_name,
                "Platform": platform,
                "language": language,
            },
        )
        final_prompt = prompt_template.format_map(template_vars)

        logger.info("RAG prompt formatted successfully")

        temperature, max_tokens, top_p = _parse_model_config(lms_config.get("model_config"))
        client = get_groq_client()

        chat_completion = await client.chat.completions.create(
            messages=[{"role": "user", "content": final_prompt}],
            model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
            temperature=temperature,
            max_tokens=max_tokens,
            top_p=top_p,
            timeout=30.0,
            stream=False,
        )

        if not chat_completion.choices:
            raise ValueError("Empty response")

        full_generated_text = (chat_completion.choices[0].message.content or "").strip()

        if not full_generated_text:
            raise ValueError("Empty response")

        used_sources = _extract_used_sources(full_generated_text, source_map)
        clean_answer = _clean_answer_text(full_generated_text) or full_generated_text

        return {"answer": clean_answer, "sources": used_sources}

    except Exception as e:
        logger.exception(f"Error in generate_rag_response: {str(e)}")
        raise