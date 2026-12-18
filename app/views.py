import asyncio
import logging
import os
import re
from collections import defaultdict

import yaml
from dotenv import load_dotenv
from groq import AsyncGroq

from . import constant as CONSTANT
from . import mongodb_conn

load_dotenv()

logger = logging.getLogger(__name__)

PROMPT_PATH = os.path.join(os.path.dirname(__file__), "../prompts.yaml")
with open(PROMPT_PATH, "r", encoding="utf-8") as f:
    prompts = yaml.safe_load(f)

lms_config = prompts.get("chatbot_lms", {}).get("LMS", {})
prompt_template = lms_config.get("prompt_template", "")
title_prompt_template = prompts.get("chatbot_prompts", {}).get("title_prompt", "")
guardrail_prompt_template = prompts.get("chatbot_prompts", {}).get("guardrail_prompt", "")
tutor_mode_instructions = prompts.get("chatbot_prompts", {}).get("tutor_mode_instructions", {}) or {}


_retriever = None
_groq_client: AsyncGroq | None = None


def get_retriever():
    global _retriever
    if _retriever is None:
        from .retriever import HybridRetrieval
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


def _build_user_id_candidates(user_id: str | int | None) -> list[str | int]:
    """Return string and integer representations of user_id for flexible MongoDB matching."""
    if user_id is None or isinstance(user_id, bool):
        return []
    if isinstance(user_id, int):
        return [user_id, str(user_id)]
    raw = str(user_id).strip()
    if not raw:
        return []
    candidates: list[str | int] = [raw]
    if raw.isdigit():
        candidates.append(int(raw))
    return candidates


def get_latest_student_assessment(user_id: str | int | None) -> dict | None:
    """Fetch the most recent assessment record for a student from gateway_rag.assessments."""
    candidate_ids = _build_user_id_candidates(user_id)
    if not candidate_ids:
        return None
    collection = mongodb_conn(
        collection_name=CONSTANT.ASSESSMENTS_COLLECTION,
        db_name=CONSTANT.MONGO_DB_NAME,
    )
    if collection is None:
        return None
    try:
        doc = collection.find_one(
            {"$or": [{"userId": {"$in": candidate_ids}}, {"user_id": {"$in": candidate_ids}}]},
            {
                "userId": 1,
                "user_id": 1,
                "studentName": 1,
                "userName": 1,
                "user_name": 1,
                "courseName": 1,
                "course_name": 1,
                "title": 1,
                "weakTopics": 1,
                "weak_topics": 1,
                "strongTopics": 1,
                "strong_topics": 1,
            },
            sort=[("submittedAt", -1), ("datetime", -1), ("createdAt", -1), ("_id", -1)],
        )
        if not doc:
            return None
        resolved_uid = doc.get("userId") if doc.get("userId") is not None else doc.get("user_id")
        weak = doc.get("weakTopics") if doc.get("weakTopics") is not None else doc.get("weak_topics")
        strong = doc.get("strongTopics") if doc.get("strongTopics") is not None else doc.get("strong_topics")
        return {
            "user_id": resolved_uid,
            "user_name": str(doc.get("studentName") or doc.get("userName") or doc.get("user_name") or "").strip(),
            "course_name": str(doc.get("courseName") or doc.get("course_name") or "").strip(),
            "title": str(doc.get("title") or "").strip(),
            "weak_topics": weak if weak is not None else [],
            "strong_topics": strong if strong is not None else [],
        }
    except Exception as exc:
        logger.warning(f"MongoDB assessment lookup skipped: {exc}")
        return None


def _format_topics(value: object) -> str:
    """Format topic list or string into a readable comma-separated summary."""
    if isinstance(value, (list, tuple)):
        items = [str(item).strip() for item in value if str(item).strip()]
        return ", ".join(items) if items else "None"
    text = str(value or "").strip()
    return text or "None"


def _format_assessment_context(assessment: dict | None) -> str:
    """Format latest assessment details into a text block appended to the user query."""
    if not assessment:
        return ""
    return (
        "Student Assessment Context:\n"
        f"User ID: {assessment.get('user_id', '')}\n"
        f"User Name: {assessment.get('user_name', '')}\n"
        f"Course Name: {assessment.get('course_name', '')}\n"
        f"Title: {assessment.get('title', '')}\n"
        f"Weak Topics: {_format_topics(assessment.get('weak_topics'))}\n"
        f"Strong Topics: {_format_topics(assessment.get('strong_topics'))}"
    )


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


def _extract_completion_usage(obj: object) -> tuple[int, int]:
    """Extract (prompt_tokens, completion_tokens) from Groq completion or stream chunk."""
    usage = getattr(obj, "usage", None)
    if usage is None:
        x_groq = getattr(obj, "x_groq", None)
        usage = getattr(x_groq, "usage", None) if x_groq is not None else None
    if usage is None:
        return 0, 0
    return int(getattr(usage, "prompt_tokens", 0) or 0), int(getattr(usage, "completion_tokens", 0) or 0)


def _pending_citation_holdback(text: str) -> int:
    """Return trailing char count to buffer so partial `Sources:` or `[Source-N]` markers do not flash mid-stream."""
    last_nl = text.rfind("\n")
    tail = text[last_nl + 1:]
    stripped = tail.lstrip().lower()
    if stripped:
        for prefix in ("sources:", "used sources:", "source:"):
            if stripped.startswith(prefix) or prefix.startswith(stripped):
                return len(text) - (last_nl + 1)
    bracket_idx = tail.rfind("[")
    if bracket_idx != -1:
        after_bracket = tail[bracket_idx:].lower()
        if after_bracket.startswith("[source") or "[source-".startswith(after_bracket):
            return len(tail) - bracket_idx
    return 0


def _build_curated_node_fallback_hits(roadmap_id: str | None, node_id: str | None) -> tuple[list[dict], dict | None]:
    """Return synthetic grounded hit and metadata filter from a roadmap node when ChromaDB has no matching chunks."""
    if not roadmap_id or not node_id:
        return [], None
    try:
        from .roadmap_service import _store

        roadmap = _store.get_roadmap(roadmap_id)
        if not roadmap:
            return [], None
        node = next((n for n in (roadmap.get("nodes") or []) if n.get("id") == node_id), None)
        if not node:
            return [], None
        node_filter = node.get("metadata_filter") or None
        ext_links = node.get("external_links") or []
        yt_videos = node.get("youtube_videos") or []
        first_url = ""
        if ext_links:
            first_url = ext_links[0].get("url", "")
        elif yt_videos:
            first_url = yt_videos[0].get("url", "")

        summary_lines = [
            f"Course: {roadmap.get('title', '')}",
            f"Topic: {node.get('title', '')} ({node.get('category', '')})",
            f"Overview: {node.get('description', '')}",
        ]
        if yt_videos:
            summary_lines.append("Recommended Videos: " + "; ".join(v.get("title", "") for v in yt_videos if v.get("title")))
        if ext_links:
            summary_lines.append("Reference Links: " + "; ".join(f"{l.get('title', '')}" for l in ext_links if l.get("title")))

        hit = {
            "title": roadmap.get("title", "Course Curriculum"),
            "chapter": node.get("category", ""),
            "heading": node.get("title", ""),
            "content": "\n".join(summary_lines),
            "source_url": first_url,
        }
        return [hit], node_filter
    except Exception as exc:
        logger.warning(f"Curated node fallback lookup skipped: {exc}")
        return [], None


async def _prepare_rag_prompt(
    query: str,
    language: str = "English",
    lms_name: str | None = None,
    user_id: str | int | None = None,
    roadmap_id: str | None = None,
    node_id: str | None = None,
    tutor_mode: str = "qa",
    filters: dict | None = None,
) -> dict:
    """Run guardrails, hybrid retrieval, and prompt formatting; return either an early_result or prompt state."""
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

        guard_task = check_guardrails(query=query, lms_name=resolved_lms_name)
        assessment_task = (
            asyncio.to_thread(get_latest_student_assessment, user_id)
            if _build_user_id_candidates(user_id)
            else asyncio.sleep(0, result=None)
        )
        guard, assessment = await asyncio.gather(guard_task, assessment_task)
        guard_in = guard["input_tokens"]
        guard_out = guard["output_tokens"]
        detected_lang = guard["language"] or language
        requested_lang = guard["requested_language"] or "None"
        guard_reply = guard["response"].strip()
        resolved_course_id = assessment.get("course_id") if assessment else None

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
        student_context = _format_assessment_context(assessment)
        curated_hits, node_filter = _build_curated_node_fallback_hits(roadmap_id, node_id)
        active_filters = dict(filters or node_filter or {})
        if course_slug and "course_slug" not in active_filters:
            active_filters["course_slug"] = course_slug

        tutor_instruction = ""
        if tutor_mode and tutor_mode != "qa":
            tutor_instruction = str(tutor_mode_instructions.get(tutor_mode) or "").strip()

        query_parts = [effective_prompt]
        if tutor_instruction:
            query_parts.append(f"Tutor Mode ({tutor_mode}): {tutor_instruction}")
        if student_context:
            query_parts.append(student_context)
        combined_query = "\n\n".join(query_parts)
        target_language = requested_lang if requested_lang.lower() != "none" else detected_lang

        logger.info(f"Running hybrid search for query: {combined_query}")

        active_retriever = get_retriever()
        hybrid_search = getattr(active_retriever, "hybrid_search", None)

        if not callable(hybrid_search):
            raise AttributeError("Retriever does not have hybrid_search method")

        async def _run_search(search_filters: dict | None):
            if asyncio.iscoroutinefunction(hybrid_search):
                return await hybrid_search(query=combined_query, filters=search_filters)
            return await asyncio.to_thread(hybrid_search, query=combined_query, filters=search_filters)

        search_results = await _run_search(active_filters or None)
        if not search_results and course_slug and len(active_filters) > 1:
            logger.info("Node+course filtered search empty; retrying course-wide search.")
            search_results = await _run_search({"course_slug": course_slug})
        if not search_results and active_filters:
            logger.info("Filtered hybrid search returned no results; falling back to unfiltered search.")
            search_results = await _run_search(None)
        if not search_results and curated_hits:
            search_results = curated_hits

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
                "user_prompt": combined_query,
                "lms_name": resolved_lms_name,
                "language": target_language,
            },
        )
        final_prompt = prompt_template.format_map(template_vars)
        logger.info(final_prompt)

        logger.info("RAG prompt formatted successfully")

        temperature, _, top_p = _parse_model_config(lms_config.get("model_config"))
        return {
            "final_prompt": final_prompt,
            "source_map": source_map,
            "guard_in": guard_in,
            "guard_out": guard_out,
            "target_language": target_language,
            "temperature": temperature,
            "top_p": top_p,
            "course_id": resolved_course_id,
        }

    except Exception as e:
        logger.exception(f"Error in _prepare_rag_prompt: {str(e)}")
        raise


async def generate_rag_response(
    query: str,
    language: str = "English",
    lms_name: str | None = None,
    user_id: str | int | None = None,
    roadmap_id: str | None = None,
    node_id: str | None = None,
    course_slug: str | None = None,
    tutor_mode: str = "qa",
    filters: dict | None = None,
) -> dict:
    """Validate input with guardrails, run hybrid retrieval, generate LLM answer, and return sources and token usage."""
    try:
        prepared = await _prepare_rag_prompt(
            query=query,
            language=language,
            lms_name=lms_name,
            user_id=user_id,
            roadmap_id=roadmap_id,
            node_id=node_id,
            course_slug=course_slug,
            tutor_mode=tutor_mode,
            filters=filters,
        )
        if "answer" in prepared:
            return prepared

        client = get_groq_client()
        chat_completion = await client.chat.completions.create(
            messages=[{"role": "user", "content": prepared["final_prompt"]}],
            model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
            temperature=prepared["temperature"],
            top_p=prepared["top_p"],
            timeout=30.0,
            stream=False,
        )

        if not chat_completion.choices:
            raise ValueError("Empty response")

        full_generated_text = (chat_completion.choices[0].message.content or "").strip()
        if not full_generated_text:
            raise ValueError("Empty response")

        used_sources = _extract_used_sources(full_generated_text, prepared["source_map"])
        clean_answer = _clean_answer_text(full_generated_text) or full_generated_text
        rag_in, rag_out = _extract_completion_usage(chat_completion)

        return {
            "answer": clean_answer,
            "sources": used_sources,
            "input_tokens": prepared["guard_in"] + rag_in,
            "output_tokens": prepared["guard_out"] + rag_out,
            "language": prepared["target_language"],
            "guardrail_triggered": False,
            "course_id": prepared.get("course_id"),
        }

    except Exception as e:
        logger.exception(f"Error in generate_rag_response: {str(e)}")
        raise


async def stream_rag_response(
    query: str,
    language: str = "English",
    lms_name: str | None = None,
    user_id: str | int | None = None,
    roadmap_id: str | None = None,
    node_id: str | None = None,
    course_slug: str | None = None,
    tutor_mode: str = "qa",
    filters: dict | None = None,
):
    """Stream RAG tokens incrementally as events while suppressing trailing citation markers until finalization."""
    try:
        yield {"type": "status", "message": "Checking guardrails & searching knowledge base..."}
        prepared = await _prepare_rag_prompt(
            query=query,
            language=language,
            lms_name=lms_name,
            user_id=user_id,
            roadmap_id=roadmap_id,
            node_id=node_id,
            course_slug=course_slug,
            tutor_mode=tutor_mode,
            filters=filters,
        )
        if "answer" in prepared:
            if prepared.get("answer"):
                yield {"type": "token", "delta": prepared["answer"]}
            yield {"type": "complete", "result": prepared}
            return

        yield {"type": "status", "message": "Generating response..."}
        client = get_groq_client()
        stream = await client.chat.completions.create(
            messages=[{"role": "user", "content": prepared["final_prompt"]}],
            model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
            temperature=prepared["temperature"],
            top_p=prepared["top_p"],
            timeout=60.0,
            stream=True,
        )

        full_generated_text = ""
        emitted_len = 0
        rag_in = 0
        rag_out = 0

        async for chunk in stream:
            c_in, c_out = _extract_completion_usage(chunk)
            if c_in:
                rag_in = c_in
            if c_out:
                rag_out = c_out

            choices = getattr(chunk, "choices", None) or []
            if not choices:
                continue
            delta_obj = getattr(choices[0], "delta", None)
            delta = getattr(delta_obj, "content", None) if delta_obj is not None else None
            if not delta:
                continue

            full_generated_text += delta
            holdback = _pending_citation_holdback(full_generated_text)
            safe_end = max(emitted_len, len(full_generated_text) - holdback)
            if safe_end > emitted_len:
                yield {"type": "token", "delta": full_generated_text[emitted_len:safe_end]}
                emitted_len = safe_end

        full_stripped = full_generated_text.strip()
        if not full_stripped:
            raise ValueError("Empty response")

        used_sources = _extract_used_sources(full_stripped, prepared["source_map"])
        clean_answer = _clean_answer_text(full_stripped) or full_stripped

        yield {
            "type": "complete",
            "result": {
                "answer": clean_answer,
                "sources": used_sources,
                "input_tokens": prepared["guard_in"] + rag_in,
                "output_tokens": prepared["guard_out"] + rag_out,
                "language": prepared["target_language"],
                "guardrail_triggered": False,
                "course_id": prepared.get("course_id"),
            },
        }

    except Exception as e:
        logger.exception(f"Error in stream_rag_response: {str(e)}")
        raise