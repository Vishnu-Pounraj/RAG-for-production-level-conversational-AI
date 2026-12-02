import asyncio
import logging
import os
import re
from collections import defaultdict

import yaml
from dotenv import load_dotenv
from groq import AsyncGroq

from . import constant as CONSTANT
from .retriever import HybridRetrieval

load_dotenv()

logger = logging.getLogger(__name__)

PROMPT_PATH = os.path.join(os.path.dirname(__file__), "../prompts.yaml")
with open(PROMPT_PATH, "r", encoding="utf-8") as f:
    prompts = yaml.safe_load(f)

lms_config = prompts.get("chatbot_lms", {}).get("LMS", {})
prompt_template = lms_config.get("prompt_template", "")
title_prompt_template = prompts.get("chatbot_prompts", {}).get("title_prompt", "")
guardrail_prompt_template = prompts.get("chatbot_prompts", {}).get("guardrail_prompt", "")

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
    default_temp, default_max_tokens, default_top_p = 0.3, 10000, 0.5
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


def _clean_title_text(raw_title: str) -> str:
    """Normalize title output formatted as `--: [Title]` into plain text."""
    cleaned = raw_title.strip()
    match = re.search(r"--:\s*\[([^\]]+)\]", cleaned)
    if match:
        return match.group(1).strip()
    cleaned = re.sub(r"^--:\s*", "", cleaned).strip()
    if cleaned.startswith("[") and cleaned.endswith("]"):
        cleaned = cleaned[1:-1].strip()
    return cleaned


async def generate_history_title(query: str, language: str = "English") -> tuple[str, int, int]:
    """Generate a concise 3-5 word conversation title using prompts.yaml title_prompt."""
    if not query.strip() or not isinstance(title_prompt_template, str) or not title_prompt_template.strip():
        return "", 0, 0
    try:
        formatted_prompt = title_prompt_template.format_map(
            defaultdict(str, {"user_prompt": query, "language": language})
        )
        client = get_groq_client()
        completion = await client.chat.completions.create(
            messages=[{"role": "user", "content": formatted_prompt}],
            model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
            temperature=0.2,
            # max_tokens=10000,
            timeout=15.0,
            stream=False,
        )
        raw_title = (completion.choices[0].message.content or "").strip() if completion.choices else ""
        usage = getattr(completion, "usage", None)
        in_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
        out_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
        return _clean_title_text(raw_title), in_tokens, out_tokens
    except Exception as exc:
        logger.warning(f"History title generation failed: {exc}")
        return "", 0, 0


def is_new_session(collection, session_id: str | None) -> bool:
    """Return True if no prior chat record exists in MongoDB for session_id."""
    if collection is None or not session_id:
        return True
    try:
        return collection.find_one({"sessionId": session_id}, {"_id": 1}) is None
    except Exception as exc:
        logger.warning(f"MongoDB session lookup skipped: {exc}")
        return True


def save_chat_history(collection, record: dict) -> bool:
    """Persist a structured chat turn document into MongoDB."""
    if collection is None:
        return False
    try:
        collection.insert_one(record)
        return True
    except Exception as exc:
        logger.warning(f"MongoDB chat history insert skipped: {exc}")
        return False


_GUARDRAIL_FIELD_MAP = {
    "response": "response",
    "language": "language",
    "requested language": "requested_language",
    "file generation": "file_generation",
    "translated content": "translated_content",
    "intent": "intent",
    "is assessment": "is_assessment",
    "file type": "file_type",
    "detail request": "detail_request",
}


def _parse_guardrail_output(raw_text: str) -> dict[str, str]:
    """Parse structured key: value lines returned by guardrail_prompt."""
    parsed: dict[str, str] = {v: "" for v in _GUARDRAIL_FIELD_MAP.values()}
    current_key: str | None = None
    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        matched_key = None
        if ":" in line:
            prefix, rest = line.split(":", 1)
            norm_prefix = re.sub(r"^[*\-\s]+|[*\s]+$", "", prefix).lower()
            if norm_prefix in _GUARDRAIL_FIELD_MAP:
                matched_key = _GUARDRAIL_FIELD_MAP[norm_prefix]
                parsed[matched_key] = rest.strip()
                current_key = matched_key
                continue
        if current_key is not None:
            parsed[current_key] = f"{parsed[current_key]} {line}".strip() if parsed[current_key] else line
    return parsed


async def check_guardrails(query: str, lms_name: str = "LMS") -> dict:
    """Validate user input, detect language, translate, and extract intent using prompts.yaml guardrail_prompt."""
    if not isinstance(guardrail_prompt_template, str) or not guardrail_prompt_template.strip():
        return {
            "response": "None",
            "language": "English",
            "requested_language": "None",
            "translated_content": query,
            "intent": "",
            "file_generation": "False",
            "is_assessment": "False",
            "file_type": "None",
            "detail_request": "False",
            "input_tokens": 0,
            "output_tokens": 0,
        }

    formatted_prompt = guardrail_prompt_template.format_map(
        defaultdict(
            str,
            {
                "user_input": query,
                "lms_name": lms_name,
                "supported_languages": CONSTANT.SUPPORTED_LANGUAGES_TEXT,
            },
        )
    )
    client = get_groq_client()
    completion = await client.chat.completions.create(
        messages=[{"role": "user", "content": formatted_prompt}],
        model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
        temperature=0.1,
        # max_tokens=10000,
        timeout=30.0,
        stream=False,
    )
    raw_text = (completion.choices[0].message.content or "").strip() if completion.choices else ""
    if not raw_text:
        logger.warning("Guardrail LLM returned empty content (finish_reason=%s)", getattr(completion.choices[0], "finish_reason", None) if completion.choices else None)
    usage = getattr(completion, "usage", None)
    in_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
    out_tokens = int(getattr(usage, "completion_tokens", 0) or 0)

    fields = _parse_guardrail_output(raw_text)
    return {
        "response": fields["response"] or "None",
        "language": fields["language"] or "English",
        "requested_language": fields["requested_language"] or "None",
        "translated_content": fields["translated_content"] or query,
        "intent": fields["intent"],
        "file_generation": fields["file_generation"] or "False",
        "is_assessment": fields["is_assessment"] or "False",
        "file_type": fields["file_type"] or "None",
        "detail_request": fields["detail_request"] or "False",
        "input_tokens": in_tokens,
        "output_tokens": out_tokens,
    }


async def generate_rag_response(
    query: str,
    language: str = "English",
    lms_name: str | None = None,
) -> dict:
    """Validate input with guardrails, run hybrid retrieval, generate LLM answer, and return sources and token usage."""
    try:
        raw_client = str(lms_config.get("client") or "").strip()
        resolved_lms_name = lms_name or os.getenv("LMS_NAME") or ("" if "{lms_name}" in raw_client else raw_client) or "LMS"

        if not query or not query.strip():
            return {
                "answer": CONSTANT.GIBBERISH_BLOCK_MESSAGE,
                "sources": [],
                "input_tokens": 0,
                "output_tokens": 0,
                "language": language,
                "guardrail_triggered": True,
            }

        if len(query) > CONSTANT.MAX_QUERY_CHARS:
            return {
                "answer": CONSTANT.TOKEN_LIMIT_MESSAGE,
                "sources": [],
                "input_tokens": 0,
                "output_tokens": 0,
                "language": language,
                "guardrail_triggered": True,
            }

        guard = await check_guardrails(query=query, lms_name=resolved_lms_name)
        guard_in = guard["input_tokens"]
        guard_out = guard["output_tokens"]
        detected_lang = guard["language"] or language
        requested_lang = guard["requested_language"] or "None"
        guard_reply = guard["response"].strip()

        if detected_lang.strip().lower() in CONSTANT.UNIDENTIFIED_LANGUAGES:
            return {
                "answer": CONSTANT.GIBBERISH_BLOCK_MESSAGE,
                "sources": [],
                "input_tokens": guard_in,
                "output_tokens": guard_out,
                "language": detected_lang,
                "guardrail_triggered": True,
            }

        if guard_reply.lower() != "none":
            if (
                detected_lang.strip().lower() in CONSTANT.ALLOWED_LANGUAGES
                or requested_lang.strip().lower() in CONSTANT.ALLOWED_LANGUAGES
            ):
                answer_text = guard_reply
            else:
                blocked_lang = requested_lang if requested_lang.lower() != "none" else detected_lang
                answer_text = f"{CONSTANT.BLOCKED_LANGUAGE_MESSAGE} {blocked_lang}."
            return {
                "answer": answer_text,
                "sources": [],
                "input_tokens": guard_in,
                "output_tokens": guard_out,
                "language": detected_lang,
                "guardrail_triggered": True,
            }

        if (
            requested_lang.strip().lower() != "none"
            and requested_lang.strip().lower() not in CONSTANT.ALLOWED_LANGUAGES
        ) or detected_lang.strip().lower() not in CONSTANT.ALLOWED_LANGUAGES:
            blocked_lang = requested_lang if requested_lang.lower() != "none" else detected_lang
            return {
                "answer": f"{CONSTANT.BLOCKED_LANGUAGE_MESSAGE} {blocked_lang}.",
                "sources": [],
                "input_tokens": guard_in,
                "output_tokens": guard_out,
                "language": detected_lang,
                "guardrail_triggered": True,
            }

        effective_prompt = guard["translated_content"] or query
        target_language = requested_lang if requested_lang.lower() != "none" else detected_lang

        logger.info(f"Running hybrid search for query: {effective_prompt}")

        active_retriever = get_retriever()
        hybrid_search = getattr(active_retriever, "hybrid_search", None)

        if not callable(hybrid_search):
            raise AttributeError("Retriever does not have hybrid_search method")

        if asyncio.iscoroutinefunction(hybrid_search):
            search_results = await hybrid_search(query=effective_prompt)
        else:
            search_results = await asyncio.to_thread(hybrid_search, query=effective_prompt)

        empty_msg = "The exact information you are looking for is not available at the moment."

        if not search_results:
            return {
                "answer": empty_msg,
                "sources": [],
                "input_tokens": guard_in,
                "output_tokens": guard_out,
                "language": target_language,
                "guardrail_triggered": False,
            }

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
            return {
                "answer": empty_msg,
                "sources": [],
                "input_tokens": guard_in,
                "output_tokens": guard_out,
                "language": target_language,
                "guardrail_triggered": False,
            }

        formatted_context = "\n\n---\n\n".join(context)
        logger.info(formatted_context)

        if not isinstance(prompt_template, str) or not prompt_template.strip():
            raise ValueError("Expected non-empty string for chatbot_lms.LMS.prompt_template")

        template_vars = defaultdict(
            str,
            {
                "context": formatted_context,
                "user_prompt": effective_prompt,
                "lms_name": resolved_lms_name,
                "language": target_language,
            },
        )
        final_prompt = prompt_template.format_map(template_vars)
        logger.info(final_prompt)

        logger.info("RAG prompt formatted successfully")

        temperature, max_tokens, top_p = _parse_model_config(lms_config.get("model_config"))
        client = get_groq_client()

        chat_completion = await client.chat.completions.create(
            messages=[{"role": "user", "content": final_prompt}],
            model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
            temperature=temperature,
            # max_tokens=max_tokens,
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
        usage = getattr(chat_completion, "usage", None)
        input_tokens = guard_in + int(getattr(usage, "prompt_tokens", 0) or 0)
        output_tokens = guard_out + int(getattr(usage, "completion_tokens", 0) or 0)

        return {
            "answer": clean_answer,
            "sources": used_sources,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "language": target_language,
            "guardrail_triggered": False,
        }

    except Exception as e:
        logger.exception(f"Error in generate_rag_response: {str(e)}")
        raise