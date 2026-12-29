import asyncio
import json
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
contextualize_query_template = prompts.get("chatbot_prompts", {}).get("contextualize_query_prompt", "")
follow_up_questions_template = prompts.get("chatbot_prompts", {}).get("follow_up_questions_prompt", "")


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
        _groq_client = AsyncGroq(api_key=api_key, max_retries=2)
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


def get_latest_student_assessment(
    user_id: str | int | None,
    course_slug: str | None = None,
    course_name: str | None = None,
) -> dict | None:
    """Fetch the most recent assessment record for a student from MongoDB or local fallback store."""
    candidate_ids = _build_user_id_candidates(user_id)
    if not candidate_ids:
        return None
    collection = mongodb_conn(
        collection_name=CONSTANT.ASSESSMENTS_COLLECTION,
        db_name=CONSTANT.MONGO_DB_NAME,
    )
    if collection is not None:
        try:
            query_filter: dict = {"$or": [{"userId": {"$in": candidate_ids}}, {"user_id": {"$in": candidate_ids}}]}
            if course_slug or course_name:
                course_clauses = []
                if course_slug:
                    course_clauses.extend([{"courseSlug": course_slug}, {"course_slug": course_slug}])
                if course_name:
                    course_clauses.extend([{"courseName": course_name}, {"course_name": course_name}])
                scoped_filter = {"$and": [query_filter, {"$or": course_clauses}]}
                doc = collection.find_one(
                    scoped_filter,
                    sort=[("submittedAt", -1), ("datetime", -1), ("createdAt", -1), ("_id", -1)],
                )
            else:
                doc = None

            if doc is None and (course_slug or course_name):
                try:
                    from .roadmap_service import _store

                    local_scoped = _store.get_local_assessment(str(user_id), course_slug=course_slug)
                    if local_scoped and local_scoped.get("course_slug") == course_slug:
                        return {
                            "user_id": local_scoped.get("user_id"),
                            "user_name": str(local_scoped.get("studentName") or "").strip(),
                            "course_name": str(local_scoped.get("course_name") or local_scoped.get("courseName") or "").strip(),
                            "course_slug": str(local_scoped.get("course_slug") or local_scoped.get("courseSlug") or "").strip(),
                            "title": str(local_scoped.get("title") or "").strip(),
                            "declared_level": local_scoped.get("declared_level") or "",
                            "evaluated_level": local_scoped.get("evaluated_level") or "",
                            "learning_goal": str(local_scoped.get("learning_goal") or "").strip(),
                            "score": local_scoped.get("score"),
                            "total_questions": local_scoped.get("total_questions"),
                            "score_percent": local_scoped.get("score_percent"),
                            "weak_topics": local_scoped.get("weak_topics") or [],
                            "strong_topics": local_scoped.get("strong_topics") or [],
                            "question_results": local_scoped.get("question_results") or [],
                        }
                except Exception:
                    pass

            if doc is None:
                doc = collection.find_one(
                    query_filter,
                    sort=[("submittedAt", -1), ("datetime", -1), ("createdAt", -1), ("_id", -1)],
                )
            if doc:
                resolved_uid = doc.get("userId") if doc.get("userId") is not None else doc.get("user_id")
                weak = doc.get("weakTopics") if doc.get("weakTopics") is not None else doc.get("weak_topics")
                strong = doc.get("strongTopics") if doc.get("strongTopics") is not None else doc.get("strong_topics")
                return {
                    "user_id": resolved_uid,
                    "user_name": str(doc.get("studentName") or doc.get("userName") or doc.get("user_name") or "").strip(),
                    "course_name": str(doc.get("courseName") or doc.get("course_name") or "").strip(),
                    "course_slug": str(doc.get("courseSlug") or doc.get("course_slug") or "").strip(),
                    "title": str(doc.get("title") or "").strip(),
                    "declared_level": doc.get("declared_level") or doc.get("declaredLevel") or "",
                    "evaluated_level": doc.get("evaluated_level") or doc.get("evaluatedLevel") or "",
                    "learning_goal": str(doc.get("learning_goal") or doc.get("learningGoal") or "").strip(),
                    "score": doc.get("score"),
                    "total_questions": doc.get("total_questions") or doc.get("totalQuestions"),
                    "score_percent": doc.get("score_percent") or doc.get("scorePercent"),
                    "weak_topics": weak if weak is not None else [],
                    "strong_topics": strong if strong is not None else [],
                    "question_results": doc.get("question_results") or doc.get("questionResults") or [],
                }
        except Exception as exc:
            logger.warning(f"MongoDB assessment lookup skipped: {exc}")

    try:
        from .roadmap_service import _store

        local_doc = _store.get_local_assessment(str(user_id), course_slug=course_slug)
        if local_doc:
            return {
                "user_id": local_doc.get("user_id"),
                "user_name": str(local_doc.get("studentName") or "").strip(),
                "course_name": str(local_doc.get("course_name") or local_doc.get("courseName") or "").strip(),
                "course_slug": str(local_doc.get("course_slug") or local_doc.get("courseSlug") or "").strip(),
                "title": str(local_doc.get("title") or "").strip(),
                "declared_level": local_doc.get("declared_level") or "",
                "evaluated_level": local_doc.get("evaluated_level") or "",
                "learning_goal": str(local_doc.get("learning_goal") or "").strip(),
                "score": local_doc.get("score"),
                "total_questions": local_doc.get("total_questions"),
                "score_percent": local_doc.get("score_percent"),
                "weak_topics": local_doc.get("weak_topics") or [],
                "strong_topics": local_doc.get("strong_topics") or [],
                "question_results": local_doc.get("question_results") or [],
            }
    except Exception as exc:
        logger.warning(f"Local assessment lookup skipped: {exc}")

    return None


def _format_topics(value: object) -> str:
    """Format topic list or string into a readable comma-separated summary."""
    if isinstance(value, (list, tuple)):
        items = [str(item).strip() for item in value if str(item).strip()]
        return ", ".join(items) if items else "None"
    text = str(value or "").strip()
    return text or "None"


def _format_assessment_context(assessment: dict | None) -> str:
    """Format latest 5Q assessment details and missed concepts into a compact tutoring context block."""
    if not assessment:
        return ""
    score_line = ""
    if assessment.get("score") is not None and assessment.get("total_questions"):
        score_line = (
            f"5Q Diagnostic Score: {assessment.get('score')}/{assessment.get('total_questions')} "
            f"({assessment.get('score_percent', 0)}%)\n"
        )
    level_line = ""
    if assessment.get("declared_level") or assessment.get("evaluated_level"):
        level_line = (
            f"Knowledge Level: {assessment.get('declared_level', '')} "
            f"(Assessed: {assessment.get('evaluated_level', '')})\n"
        )
    goal_line = f"Learning Goal: {assessment.get('learning_goal')}\n" if assessment.get("learning_goal") else ""
    missed_lines: list[str] = []
    for qr in (assessment.get("question_results") or []):
        if isinstance(qr, dict) and qr.get("is_correct") is False:
            topic = str(qr.get("topic") or "Concept").strip()
            q_txt = str(qr.get("question") or "").strip()[:110]
            expl = str(qr.get("explanation") or "").strip()[:140]
            detail = f"- {topic}: missed \"{q_txt}\""
            if expl:
                detail += f" (Key point: {expl})"
            missed_lines.append(detail)
    missed_block = ""
    if missed_lines:
        missed_block = "\nMissed 5Q Concepts:\n" + "\n".join(missed_lines[:4])
    return (
        "Student Assessment Context:\n"
        f"User ID: {assessment.get('user_id', '')}\n"
        f"User Name: {assessment.get('user_name', '')}\n"
        f"Course Name: {assessment.get('course_name', '')}\n"
        f"Title: {assessment.get('title', '')}\n"
        f"{level_line}"
        f"{score_line}"
        f"{goal_line}"
        f"Weak Topics: {_format_topics(assessment.get('weak_topics'))}\n"
        f"Strong Topics: {_format_topics(assessment.get('strong_topics'))}"
        f"{missed_block}"
    )


def _build_adaptive_coaching_guide(assessment: dict | None, query: str = "", active_topic: str = "") -> str:
    """Choose a concise friendly coaching style calibrated to the student's 5Q assessment result."""
    if not assessment:
        return (
            "Be warm, approachable, and concise. Give a clear direct takeaway first, "
            "followed by a few crisp bullet points or a brief example."
        )
    evaluated = str(assessment.get("evaluated_level") or assessment.get("declared_level") or "beginner").lower()
    score_pct = float(assessment.get("score_percent") or 0)
    weak_topics = [str(w).strip() for w in (assessment.get("weak_topics") or []) if str(w).strip()]
    probe = f"{query} {active_topic}".lower()
    touches_weak = any(
        w.lower() in probe or any(tok in probe for tok in w.lower().split() if len(tok) > 3)
        for w in weak_topics
    )
    if touches_weak or evaluated in ("zero", "beginner") or score_pct < 60:
        focus = f" (especially bridging gaps in: {', '.join(weak_topics[:2])})" if weak_topics else ""
        extra_gentle = "Avoid technical jargon completely unless defined in one simple phrase. " if evaluated == "zero" else ""
        return (
            f"The learner scored {int(score_pct)}% (assessed: {evaluated}){focus}. "
            f"{extra_gentle}Keep explanations warm, encouraging, and intuitive: start with a plain-English takeaway, "
            "and clarify any misconception gently in short steps."
        )
    if evaluated == "professional" or score_pct >= 80:
        return (
            f"The learner scored {int(score_pct)}% (assessed: {evaluated}). "
            "Skip basic definitions; keep the tone friendly and peer-like, and focus concisely on applied "
            "patterns, code details, and real-world edge cases."
        )
    return (
        f"The learner scored {int(score_pct)}% (assessed: {evaluated}). "
        "Keep the explanation friendly, concise, and structured with one clear takeaway plus practical detail."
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


def _format_chat_history_text(chat_history: list[dict] | None, max_turns: int = 6) -> str:
    """Format recent user/assistant turns into compact text for query chaining."""
    if not chat_history:
        return ""
    lines: list[str] = []
    for turn in chat_history[-max_turns:]:
        role = str(turn.get("role") or "user").strip().capitalize()
        content = str(turn.get("content") or "").strip()
        if content:
            lines.append(f"{role}: {content[:500]}")
    return "\n".join(lines)


def _resolve_active_topic_label(roadmap_id: str | None, node_id: str | None, subtopic: str | None = None) -> str:
    if not roadmap_id:
        return subtopic.strip() if subtopic else ""
    try:
        from .roadmap_service import _store

        rm = _store.get_roadmap(roadmap_id)
        if not rm:
            return subtopic.strip() if subtopic else ""
        course_t = str(rm.get("title") or "").strip()
        if node_id:
            node = next((n for n in (rm.get("nodes") or []) if n.get("id") == node_id), None)
            if node:
                base = f"{course_t} — {node.get('title', '')}".strip(" —")
                return f"{base} ({subtopic.strip()})" if subtopic and subtopic.strip() else base
        return course_t
    except Exception:
        return subtopic.strip() if subtopic else ""


async def _contextualize_query_with_history(
    query: str,
    chat_history: list[dict] | None,
    active_topic: str = "",
) -> str:
    """Chain Step 1: rewrite referential follow-up queries using recent chat history into a standalone search query."""
    history_text = _format_chat_history_text(chat_history, max_turns=6)
    if not history_text or not isinstance(contextualize_query_template, str) or not contextualize_query_template.strip():
        return query
    is_referential = len(query.split()) <= 6 or bool(
        re.search(r"\b(it|its|that|this|these|those|they|them|above|previous|more|again|example|why|how)\b", query, re.I)
    )
    if not is_referential:
        return query
    try:
        prompt = contextualize_query_template.format_map(
            defaultdict(
                str,
                {
                    "active_topic": active_topic or "General LMS Course",
                    "chat_history": history_text,
                    "query": query,
                },
            )
        )
        client = get_groq_client()
        completion = await client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
            temperature=0.0,
            max_tokens=800,
            timeout=12.0,
            stream=False,
        )
        rewritten = (completion.choices[0].message.content or "").strip() if completion.choices else ""
        rewritten = rewritten.strip('"\'\n ')
        if rewritten and len(rewritten) >= 2:
            return rewritten
    except Exception as exc:
        logger.warning(f"Query contextualization skipped: {exc}")
    return query


async def _generate_suggested_questions(
    query: str,
    answer_text: str,
    active_topic: str = "",
    assessment_summary: str = "",
    chat_history: list[dict] | None = None,
    language: str = "English",
) -> list[str]:
    """Chain Step 3: suggest 3 related follow-up questions anchored to what the student just asked and their 5Q gaps."""
    topic_label = active_topic or "this topic"
    clean_q = re.sub(r"\s+", " ", (query or "").strip()).rstrip("?.!")
    short_q = clean_q[:46] + ("…" if len(clean_q) > 46 else "") if clean_q else topic_label
    fallback = [
        f"Show a short example of {short_q}",
        f"What common mistakes happen with {short_q}?",
        f"Give me a 1-question check on {topic_label}",
    ]
    if not isinstance(follow_up_questions_template, str) or not follow_up_questions_template.strip():
        return fallback
    try:
        prompt = follow_up_questions_template.format_map(
            defaultdict(
                str,
                {
                    "assessment_summary": assessment_summary or "Student profile not provided.",
                    "active_topic": topic_label,
                    "language": language or "English",
                    "chat_history": _format_chat_history_text(chat_history, max_turns=4) or "No prior messages.",
                    "query": query,
                    "answer_summary": (answer_text or "")[:650],
                },
            )
        )
        client = get_groq_client()
        completion = await client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
            temperature=0.4,
            max_tokens=2200,
            timeout=15.0,
            stream=False,
        )
        raw_json = (completion.choices[0].message.content or "").strip() if completion.choices else ""
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_json, flags=re.IGNORECASE | re.DOTALL).strip()
        try:
            parsed = json.loads(cleaned)
        except Exception:
            m = re.search(r"\{[\s\S]*\}", cleaned)
            parsed = json.loads(m.group(0)) if m else {}
        items = parsed.get("suggested_questions") if isinstance(parsed, dict) else None
        if isinstance(items, list):
            cleaned = [str(q).strip() for q in items if str(q).strip()][:3]
            if cleaned:
                return cleaned
    except Exception as exc:
        logger.warning(f"Follow-up question suggestion skipped: {exc}")
    return fallback


async def _prepare_rag_prompt(
    query: str,
    language: str = "English",
    lms_name: str | None = None,
    user_id: str | int | None = None,
    roadmap_id: str | None = None,
    node_id: str | None = None,
    subtopic: str | None = None,
    course_slug: str | None = None,
    tutor_mode: str = "qa",
    filters: dict | None = None,
    chat_history: list[dict] | None = None,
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
            asyncio.to_thread(get_latest_student_assessment, user_id, course_slug)
            if _build_user_id_candidates(user_id)
            else asyncio.sleep(0, result=None)
        )
        guard, assessment = await asyncio.gather(guard_task, assessment_task)
        guard_in = guard["input_tokens"]
        guard_out = guard["output_tokens"]
        def _normalize_lang(val: str | None) -> str:
            cleaned = re.sub(r"[^a-zA-Z\s-]", "", str(val or "")).strip()
            if not cleaned or cleaned.lower() in {"none", "auto"}:
                return ""
            return CONSTANT.SUPPORTED_LANGUAGE_MAP.get(cleaned.lower(), cleaned)

        detected_lang = _normalize_lang(guard["language"]) or "English"
        requested_lang = _normalize_lang(guard["requested_language"])
        explicit_ui_lang = _normalize_lang(language)
        guard_reply = guard["response"].strip()
        resolved_course_id = assessment.get("course_id") if assessment else None

        if str(guard["language"] or "").strip().lower() in CONSTANT.UNIDENTIFIED_LANGUAGES:
            return {
                "answer": CONSTANT.GIBBERISH_BLOCK_MESSAGE,
                "sources": [],
                "input_tokens": guard_in,
                "output_tokens": guard_out,
                "language": detected_lang,
                "guardrail_triggered": True,
            }

        resolved_target = requested_lang or explicit_ui_lang or detected_lang
        if guard_reply.lower() != "none":
            if resolved_target.lower() in CONSTANT.ALLOWED_LANGUAGES:
                answer_text = guard_reply
            else:
                answer_text = f"{CONSTANT.BLOCKED_LANGUAGE_MESSAGE} {resolved_target}."
            return {
                "answer": answer_text,
                "sources": [],
                "input_tokens": guard_in,
                "output_tokens": guard_out,
                "language": resolved_target,
                "guardrail_triggered": True,
            }

        if resolved_target.lower() not in CONSTANT.ALLOWED_LANGUAGES:
            return {
                "answer": f"{CONSTANT.BLOCKED_LANGUAGE_MESSAGE} {resolved_target}.",
                "sources": [],
                "input_tokens": guard_in,
                "output_tokens": guard_out,
                "language": resolved_target,
                "guardrail_triggered": True,
            }

        effective_prompt = guard["translated_content"] or query
        active_topic = _resolve_active_topic_label(roadmap_id, node_id, subtopic=subtopic)
        contextualized_query = await _contextualize_query_with_history(
            effective_prompt,
            chat_history=chat_history,
            active_topic=active_topic,
        )
        student_context = _format_assessment_context(assessment)
        coaching_guide = _build_adaptive_coaching_guide(assessment, query=effective_prompt, active_topic=active_topic)
        detail_requested = str(guard.get("detail_request") or "False").strip().lower() == "true"
        history_block = _format_chat_history_text(chat_history, max_turns=4)
        curated_hits, node_filter = _build_curated_node_fallback_hits(roadmap_id, node_id)
        active_filters = dict(filters or node_filter or {})
        if course_slug and "course_slug" not in active_filters:
            active_filters["course_slug"] = course_slug

        tutor_instruction = ""
        if tutor_mode and tutor_mode != "qa":
            tutor_instruction = str(tutor_mode_instructions.get(tutor_mode) or "").strip()

        query_parts = [contextualized_query]
        if history_block:
            query_parts.append(f"Recent Conversation Chain:\n{history_block}")
        if tutor_instruction:
            query_parts.append(f"Tutor Mode ({tutor_mode}): {tutor_instruction}")
        if student_context:
            query_parts.append(student_context)
        combined_query = "\n\n".join(query_parts)
        retrieval_query = contextualized_query
        target_language = resolved_target

        logger.info(f"Running hybrid search for query: {retrieval_query}")

        active_retriever = get_retriever()
        hybrid_search = getattr(active_retriever, "hybrid_search", None)

        if not callable(hybrid_search):
            raise AttributeError("Retriever does not have hybrid_search method")

        async def _run_search(search_filters: dict | None):
            if asyncio.iscoroutinefunction(hybrid_search):
                return await hybrid_search(query=retrieval_query, filters=search_filters)
            return await asyncio.to_thread(hybrid_search, query=retrieval_query, filters=search_filters)

        search_results = await _run_search(active_filters or None)
        if not search_results and course_slug and len(active_filters) > 1:
            logger.info("Node+course filtered search empty; retrying course-wide search.")
            search_results = await _run_search({"course_slug": course_slug})
        if not search_results and curated_hits:
            search_results = curated_hits
        if not search_results and active_filters:
            logger.info("Filtered hybrid search returned no results; falling back to unfiltered search.")
            search_results = await _run_search(None)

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
                "detail_requested": "True" if detail_requested else "False",
                "coaching_guide": coaching_guide,
                "active_topic": active_topic or "Active Course",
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
            "active_topic": active_topic,
            "assessment_summary": student_context,
            "contextualized_query": contextualized_query,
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
    subtopic: str | None = None,
    course_slug: str | None = None,
    tutor_mode: str = "qa",
    filters: dict | None = None,
    chat_history: list[dict] | None = None,
) -> dict:
    """Validate input with guardrails, run conversational RAG chain, generate LLM answer, and suggest follow-up questions."""
    try:
        prepared = await _prepare_rag_prompt(
            query=query,
            language=language,
            lms_name=lms_name,
            user_id=user_id,
            roadmap_id=roadmap_id,
            node_id=node_id,
            subtopic=subtopic,
            course_slug=course_slug,
            tutor_mode=tutor_mode,
            filters=filters,
            chat_history=chat_history,
        )
        if "answer" in prepared:
            prepared.setdefault("suggested_questions", [])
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
        suggested_questions = await _generate_suggested_questions(
            query=prepared.get("contextualized_query") or query,
            answer_text=clean_answer,
            active_topic=prepared.get("active_topic", ""),
            assessment_summary=prepared.get("assessment_summary", ""),
            chat_history=chat_history,
            language=prepared.get("target_language") or language,
        )

        return {
            "answer": clean_answer,
            "sources": used_sources,
            "suggested_questions": suggested_questions,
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
    subtopic: str | None = None,
    course_slug: str | None = None,
    tutor_mode: str = "qa",
    filters: dict | None = None,
    chat_history: list[dict] | None = None,
):
    """Stream RAG tokens incrementally as events, run follow-up question chain, and emit final payload."""
    try:
        yield {"type": "status", "message": "Checking guardrails & searching knowledge base..."}
        prepared = await _prepare_rag_prompt(
            query=query,
            language=language,
            lms_name=lms_name,
            user_id=user_id,
            roadmap_id=roadmap_id,
            node_id=node_id,
            subtopic=subtopic,
            course_slug=course_slug,
            tutor_mode=tutor_mode,
            filters=filters,
            chat_history=chat_history,
        )
        if "answer" in prepared:
            prepared.setdefault("suggested_questions", [])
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
        suggested_questions = await _generate_suggested_questions(
            query=prepared.get("contextualized_query") or query,
            answer_text=clean_answer,
            active_topic=prepared.get("active_topic", ""),
            assessment_summary=prepared.get("assessment_summary", ""),
            chat_history=chat_history,
            language=prepared.get("target_language") or language,
        )

        yield {
            "type": "complete",
            "result": {
                "answer": clean_answer,
                "sources": used_sources,
                "suggested_questions": suggested_questions,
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