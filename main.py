import asyncio
from datetime import datetime, timezone
import json
import logging
import os
import re
import uuid
from botocore.exceptions import NoCredentialsError
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import HttpUrl
from app import constant as CONSTANT
from app import data_access as S3_FILE
from app import get_vector_client, mongodb_conn
from app import roadmap_service as ROADMAP
from app import voice_service as VOICE
from app.auth import create_access_token, decode_access_token
from app.models import (
    AssessmentGenerateRequest,
    AssessmentSubmitRequest,
    BatchRoadmapGenerateRequest,
    ChatRequest,
    ChatResponse,
    LoginRequest,
    NodeProgressUpdate,
    OnboardingRequest,
    RoadmapAdminUpdateRequest,
    RoadmapGenerateRequest,
    RoadmapStatusUpdate,
    VoiceSpeakRequest,
)
from app.scripts import pdf_scrape as PDF_SCRAPE
try:
    from app.scripts import web_scrape as WEB_SCRAPE
except Exception as _web_scrape_exc:
    logging.getLogger(__name__).warning("Optional web_scrape disabled: %s", _web_scrape_exc)
    WEB_SCRAPE = None
from app.views import (
    generate_history_title,
    generate_rag_response,
    get_retriever,
    is_new_session,
    save_chat_history,
    stream_rag_response,
)

app = FastAPI(title="LMS RAG for Students")

logger = logging.getLogger(__name__)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], 
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "frontend")
if os.path.isdir(FRONTEND_DIR):
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

@app.get("/", status_code=status.HTTP_200_OK)
async def home():
    return {
        "message": "Welcome to LMS RAG for Students API",
        "status": "Running"
    }

@app.get("/ui", include_in_schema=False)
@app.get("/admin", include_in_schema=False)
async def serve_frontend():
    index_path = os.path.join(FRONTEND_DIR, "index.html")
    if not os.path.isfile(index_path):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Frontend not found.")
    return FileResponse(index_path)

def _extract_bearer_token(authorization: str | None) -> str:
    raw = (authorization or "").strip()
    if raw.lower().startswith("bearer "):
        return raw[7:].strip()
    return ""


def _require_auth(authorization: str | None = Header(default=None)) -> dict:
    """Validate HS256 JWT Bearer token for student and admin endpoints."""
    token = _extract_bearer_token(authorization)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return decode_access_token(token)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        )


def _require_admin(authorization: str | None = Header(default=None)) -> str:
    """Restrict Knowledge Base and roadmap administration endpoints to admin JWT callers."""
    payload = _require_auth(authorization=authorization)
    if payload.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required for Knowledge Base operations.",
        )
    return str(payload.get("sub") or "admin")


@app.post("/upload-file", status_code=status.HTTP_201_CREATED, dependencies=[Depends(_require_admin)])
async def upload_file(
    file: UploadFile = File(...),
    course_name: str | None = Form(default=None),
):
  try:
    if not file or not file.filename:
      raise HTTPException(
          status_code=status.HTTP_400_BAD_REQUEST,
          detail="Filename is required.",
      )
    filename = file.filename.lower().strip('")\' ')
    if filename.endswith(CONSTANT.VALID_FILES):
      if not S3_FILE.BUCKET_NAME:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="S3 bucket name is not configured.",
        )
      base_dir = S3_FILE.S3_DIRECTORY.rstrip("/") + "/"
      course_slug = re.sub(r"[^a-z0-9]+", "_", (course_name or "").lower()).strip("_") if course_name else ""
      s3_file_key = f"{base_dir}{course_slug}/{file.filename}" if course_slug else f"{base_dir}{file.filename}"
      client = S3_FILE.s3_client
      client.upload_fileobj(file.file, S3_FILE.BUCKET_NAME, s3_file_key)
      logger.info("File uploaded successfully to S3: %s (%s)", S3_FILE.BUCKET_NAME, s3_file_key)
      return {
          "status": "success",
          "message": "File uploaded successfully to S3",
          "filename": file.filename,
          "course_slug": course_slug or None,
          "s3_key": s3_file_key,
      }
    logger.error("Failed to upload file: Invalid file type -> %s", file.filename)
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"Invalid file type: {file.filename}. Allowed types: {', '.join(CONSTANT.VALID_FILES)}",
    )
  except HTTPException:
    raise
  except NoCredentialsError:
    logger.exception("AWS credentials not found or invalid.")
    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="AWS credentials not found or invalid.",
    )
  except Exception as e:
    logger.exception("file upload failed")
    raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@app.post("/extract-file", status_code=status.HTTP_201_CREATED, dependencies=[Depends(_require_admin)])
async def extract_file(
    course_name: str | None = Query(default=None),
    auto_generate_roadmaps: bool = Query(default=False),
):
  try:
    if not S3_FILE.BUCKET_NAME:
      raise HTTPException(
          status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
          detail="S3 bucket name is not configured.",
      )
    bucket_name = S3_FILE.BUCKET_NAME
    s3_directory = S3_FILE.S3_DIRECTORY.strip("/")
    course_slug = re.sub(r"[^a-z0-9]+", "_", (course_name or "").lower()).strip("_") if course_name else ""
    s3_folder_path = (
        f"s3://{bucket_name}/{s3_directory}/{course_slug}/"
        if course_slug
        else f"s3://{bucket_name}/{s3_directory}/"
    )
    logger.info("Getting s3 path for the files: %s", s3_folder_path)
    extractor = PDF_SCRAPE.PDFExtractor(s3_folder_path, course_name=course_name)
    logger.info("Extracting files in s3")
    collection = extractor.store_to_pinecone()
    if collection is None:
      raise HTTPException(
          status_code=status.HTTP_404_NOT_FOUND,
          detail="No extractable files or content found in S3 path.",
      )
    catalog_entries = await asyncio.to_thread(ROADMAP.sync_course_catalog, extractor.last_course_summaries)
    try:
      get_retriever().refresh_index()
    except Exception as refresh_exc:
      logger.warning("Failed to refresh in-memory BM25 index: %s", refresh_exc)

    generated_summary = None
    if auto_generate_roadmaps:
      generated_summary = await ROADMAP.generate_all_roadmaps(only_missing=True)

    logger.info("PDFExtractor completed successfully.")
    return {
        "status": "success",
        "message": "Data extracted and stored to Pinecone Cloud successfully.",
        "courses_indexed": catalog_entries,
        "roadmaps_generated": generated_summary,
    }
  except HTTPException:
    raise
  except Exception as e:
    logger.exception("Extraction failed")
    raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@app.post("/upload-website", status_code=status.HTTP_201_CREATED, dependencies=[Depends(_require_admin)])
async def upload_website_scrape(
    url: HttpUrl,
    course_name: str | None = Query(default=None),
    max_pages: int = Query(default=20, ge=1, le=50),
):
  """Crawl website documentation pages for a course, index into Pinecone Cloud, and register in course_catalog."""
  if WEB_SCRAPE is None:
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Website scraping module is disabled in this deployment.",
    )
  try:
    crawler = WEB_SCRAPE.WebScrapping(source_url=str(url), course_name=course_name, max_pages=max_pages)
    scraped_data = await asyncio.to_thread(crawler.scrape_webpages)
    if not scraped_data:
      raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No extractable content found at URL.")
    await asyncio.to_thread(crawler.chunk_and_store_embeddings, scraped_data)
    chapters = [doc.get("title", "") for doc in scraped_data if doc.get("title")]
    catalog_entry = [{
        "course_slug": crawler.course_slug,
        "course_name": crawler.course_name,
        "documents": [crawler.course_name],
        "chapters": list(dict.fromkeys(chapters)),
    }]
    await asyncio.to_thread(ROADMAP.sync_course_catalog, catalog_entry)
    try:
      get_retriever().refresh_index()
    except Exception as refresh_exc:
      logger.warning("Failed to refresh in-memory BM25 index: %s", refresh_exc)
    return {
        "status": "success",
        "url": str(url),
        "course_slug": crawler.course_slug,
        "pages_indexed": len(scraped_data),
    }
  except HTTPException:
    raise
  except Exception as e:
    logger.exception("Website scrape failed")
    raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
   

def _classify_chat_error(exc: Exception) -> tuple[int, str]:
    """Map runtime exceptions to HTTP status code and user-facing fallback message."""
    err_text = str(exc)
    if any(tok in err_text for tok in ("ThrottlingException", "ServiceUnavailableException", "Too many connections", "rate_limit", "429", "Timeout")):
        return CONSTANT.THROTTLE_ERROR_CODE, CONSTANT.THROTTLE_ERROR_MESSAGE
    return CONSTANT.ERROR_CODE, CONSTANT.ERROR_MESSAGE


def _coerce_int_id(value: str | int | None) -> int | None:
    """Convert numeric user/course identifier to int for MongoDB schema validation."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    raw = str(value).strip()
    return int(raw) if raw.isdigit() else None


async def _finalize_and_log_chat(
    request: ChatRequest,
    user_query: str,
    response_id: str,
    session_id: str,
    request_id: str,
    status_code: int,
    response_message: str,
    input_tokens: int,
    output_tokens: int,
    resolved_language: str,
    guardrail_triggered: bool,
    db_name: str | None = None,
    collection_name: str | None = None,
    course_id: int | None = None,
    started_at: datetime | None = None,
    sources: list[dict] | None = None,
    suggested_questions: list[str] | None = None,
) -> dict:
    """Generate history title on new sessions, persist audit record to MongoDB, and build response envelope."""
    history_title = ""
    title_in_tokens = 0
    title_out_tokens = 0

    collection = mongodb_conn(collection_name=collection_name, db_name=db_name)
    new_session = True if not request.session_id else await asyncio.to_thread(is_new_session, collection, session_id)
    if new_session and status_code == CONSTANT.SUCCESS_CODE and not guardrail_triggered:
        history_title, title_in_tokens, title_out_tokens = await generate_history_title(
            user_query or CONSTANT.EMPTY_PROMPT,
            resolved_language,
        )

    total_input_tokens = input_tokens + title_in_tokens
    total_output_tokens = output_tokens + title_out_tokens
    now = datetime.now(timezone.utc)
    user_turn_time = started_at or now
    coerced_user_id = _coerce_int_id(request.user_id)
    coerced_course_id = _coerce_int_id(course_id)

    update_data = {
        "courseId": coerced_course_id,
        "sessionId": session_id,
        "requestId": request_id,
        "messages": [
            {"role": "user", "content": request.query, "at": user_turn_time},
            {"role": "assistant", "content": response_message, "at": now},
        ],
        "responseDetails": [{
            "payload": request.model_dump(),
            "requestPrompt": request.query,
            "inputToken": total_input_tokens,
            "outputToken": total_output_tokens,
            "responseText": response_message,
            "createdAt": now,
            "updatedAt": now,
            "responseId": response_id,
            "guardrailTriggered": guardrail_triggered,
        }],
        "isDelete": False,
        "language": resolved_language,
        "historyTitle": history_title,
        "createdAt": now,
    }
    if coerced_user_id is not None:
        update_data["userId"] = coerced_user_id
        await asyncio.to_thread(save_chat_history, collection, update_data)
    else:
        logger.info(
            "Skipping MongoDB chat history insert for non-numeric user_id '%s' (schema requires int/long userId).",
            request.user_id,
        )
    logger.info("Chat API END: %s", datetime.now(timezone.utc).isoformat())

    return {
        "status_code": status_code,
        "data": {
            "content": response_message,
            "source_file": sources or [],
            "suggested_questions": suggested_questions or [],
            "response_id": response_id,
            "history_title": history_title or None,
            "input_tokens": total_input_tokens,
            "output_tokens": total_output_tokens,
        },
    }


@app.post("/chat", response_model=ChatResponse, status_code=status.HTTP_200_OK)
async def chat_endpoint(request: ChatRequest, auth_user: dict = Depends(_require_auth)):
    """Receive user query, run RAG pipeline, log conversation turn, and return structured response."""
    started_at = datetime.now(timezone.utc)
    request.user_id = auth_user["sub"]
    user_query = " ".join(request.query.split())
    response_id = str(uuid.uuid4())
    session_id = request.session_id or str(uuid.uuid4())
    request_id = request.request_id or str(uuid.uuid4())

    status_code = CONSTANT.SUCCESS_CODE
    response_message = ""
    input_tokens = 0
    output_tokens = 0
    resolved_language = request.language
    guardrail_triggered = False
    course_id = None
    sources = []
    suggested_questions = []

    try:
        history_payload = [t.model_dump() for t in request.chat_history] if request.chat_history else None
        rag_result = await generate_rag_response(
            query=user_query,
            language=request.language,
            lms_name=request.lms_name,
            user_id=request.user_id,
            roadmap_id=request.roadmap_id,
            node_id=request.node_id,
            subtopic=request.subtopic,
            course_slug=request.course_slug,
            tutor_mode=request.tutor_mode,
            filters=request.filters,
            chat_history=history_payload,
        )
        response_message = rag_result.get("answer") or CONSTANT.ERROR_MESSAGE
        input_tokens = int(rag_result.get("input_tokens") or 0)
        output_tokens = int(rag_result.get("output_tokens") or 0)
        resolved_language = rag_result.get("language") or request.language
        guardrail_triggered = bool(rag_result.get("guardrail_triggered"))
        course_id = rag_result.get("course_id")
        sources = rag_result.get("sources") or []
        suggested_questions = rag_result.get("suggested_questions") or []
    except Exception as e:
        logger.exception("Failed to generate chat response for query '%s': %s", user_query, e)
        status_code, response_message = _classify_chat_error(e)

    envelope = await _finalize_and_log_chat(
        request=request,
        user_query=user_query,
        response_id=response_id,
        session_id=session_id,
        request_id=request_id,
        status_code=status_code,
        response_message=response_message,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        resolved_language=resolved_language,
        guardrail_triggered=guardrail_triggered,
        db_name=CONSTANT.MONGO_DB_NAME,
        collection_name=CONSTANT.AI_CONVERSATIONS_COLLECTION,
        course_id=course_id,
        started_at=started_at,
        sources=sources,
        suggested_questions=suggested_questions,
    )
    return JSONResponse(status_code=status_code, content=envelope)


@app.post("/chat/stream")
async def chat_stream_endpoint(request: ChatRequest, auth_user: dict = Depends(_require_auth)):
    """Stream RAG answer token-by-token over Server-Sent Events and emit final metadata and sources."""
    started_at = datetime.now(timezone.utc)
    request.user_id = auth_user["sub"]
    user_query = " ".join(request.query.split())
    response_id = str(uuid.uuid4())
    session_id = request.session_id or str(uuid.uuid4())
    request_id = request.request_id or str(uuid.uuid4())

    async def event_generator():
        status_code = CONSTANT.SUCCESS_CODE
        response_message = ""
        input_tokens = 0
        output_tokens = 0
        resolved_language = request.language
        guardrail_triggered = False
        course_id = None
        sources = []
        suggested_questions = []

        yield f"data: {json.dumps({'type': 'meta', 'response_id': response_id, 'session_id': session_id})}\n\n"

        try:
            history_payload = [t.model_dump() for t in request.chat_history] if request.chat_history else None
            async for event in stream_rag_response(
                query=user_query,
                language=request.language,
                lms_name=request.lms_name,
                user_id=request.user_id,
                roadmap_id=request.roadmap_id,
                node_id=request.node_id,
                subtopic=request.subtopic,
                course_slug=request.course_slug,
                tutor_mode=request.tutor_mode,
                filters=request.filters,
                chat_history=history_payload,
            ):
                if event["type"] in ("status", "token"):
                    yield f"data: {json.dumps(event)}\n\n"
                elif event["type"] == "complete":
                    rag_result = event["result"]
                    response_message = rag_result.get("answer") or CONSTANT.ERROR_MESSAGE
                    input_tokens = int(rag_result.get("input_tokens") or 0)
                    output_tokens = int(rag_result.get("output_tokens") or 0)
                    resolved_language = rag_result.get("language") or request.language
                    guardrail_triggered = bool(rag_result.get("guardrail_triggered"))
                    course_id = rag_result.get("course_id")
                    sources = rag_result.get("sources") or []
                    suggested_questions = rag_result.get("suggested_questions") or []
        except Exception as e:
            logger.exception("Failed to stream chat response for query '%s': %s", user_query, e)
            status_code, response_message = _classify_chat_error(e)

        envelope = await _finalize_and_log_chat(
            request=request,
            user_query=user_query,
            response_id=response_id,
            session_id=session_id,
            request_id=request_id,
            status_code=status_code,
            response_message=response_message,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            resolved_language=resolved_language,
            guardrail_triggered=guardrail_triggered,
            db_name=CONSTANT.MONGO_DB_NAME,
            collection_name=CONSTANT.AI_CONVERSATIONS_COLLECTION,
            course_id=course_id,
            started_at=started_at,
            sources=sources,
            suggested_questions=suggested_questions,
        )
        event_type = "done" if status_code == CONSTANT.SUCCESS_CODE else "error"
        yield f"data: {json.dumps({'type': event_type, **envelope})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

@app.delete("/delete-collection", status_code=status.HTTP_200_OK, dependencies=[Depends(_require_admin)])
def delete_vector_collection():
    try:
        client = get_vector_client()
        collection_name = CONSTANT.VECTOR_COLLECTION
        try:
            client.delete_collection(name=collection_name)
        except Exception as exc:
            if "not found" in str(exc).lower() or "does not exist" in str(exc).lower():
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Collection '{collection_name}' not found.",
                )
            raise
        try:
            get_retriever().refresh_index()
        except Exception as refresh_exc:
            logger.warning("Failed to refresh retriever after collection deletion: %s", refresh_exc)
        return {"status": "success", "message": f"Collection '{collection_name}' deleted."}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@app.post("/auth/login", status_code=status.HTTP_200_OK)
async def auth_login(request: LoginRequest):
    """Authenticate student or admin user, issue an HS256 JWT, and return onboarding state."""
    try:
        session = await asyncio.to_thread(
            ROADMAP.login_user,
            request.user_id,
            request.name,
            request.role,
            request.admin_key,
            request.password,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))

    access_token, expires_in = create_access_token(
        user_id=session["user_id"],
        role=session["role"],
        name=session.get("name") or "",
    )
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": expires_in,
        **session,
    }


@app.get("/auth/me", status_code=status.HTTP_200_OK)
async def auth_me(auth_user: dict = Depends(_require_auth)):
    """Validate active JWT token and return backend-authoritative onboarding & profile state."""
    return await asyncio.to_thread(
        ROADMAP.get_authenticated_session,
        auth_user["sub"],
        auth_user.get("role", "student"),
        auth_user.get("name"),
    )


@app.get("/courses/suggestions", status_code=status.HTTP_200_OK)
async def course_suggestions(q: str = Query(default="", description="Optional course filter")):
    """Return available courses from stored roadmaps and Pinecone Cloud documents."""
    items = await asyncio.to_thread(ROADMAP.get_course_suggestions, q)
    return {"suggestions": items}


@app.post("/onboarding", status_code=status.HTTP_200_OK)
async def save_onboarding(request: OnboardingRequest, auth_user: dict = Depends(_require_auth)):
    """Store user learning preferences and return their active personalized roadmap."""
    try:
        return await ROADMAP.complete_onboarding(
            user_id=auth_user["sub"],
            selected_course=request.selected_course,
            skill_level=request.skill_level,
            learning_goal=request.learning_goal or "",
            name=request.name or auth_user.get("name"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@app.post("/assessment/generate", status_code=status.HTTP_200_OK)
async def generate_assessment_endpoint(request: AssessmentGenerateRequest, auth_user: dict = Depends(_require_auth)):
    """Generate a 5-question level-calibrated diagnostic assessment for an available course."""
    try:
        return await ROADMAP.generate_diagnostic_assessment(
            user_id=auth_user["sub"],
            course_title=request.course_title,
            skill_level=request.skill_level,
            learning_goal=request.learning_goal or "",
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@app.post("/assessment/submit", status_code=status.HTTP_200_OK)
async def submit_assessment_endpoint(request: AssessmentSubmitRequest, auth_user: dict = Depends(_require_auth)):
    """Grade diagnostic assessment, save score + course details, and build personalized roadmap."""
    try:
        return await ROADMAP.submit_diagnostic_assessment(
            user_id=auth_user["sub"],
            assessment_id=request.assessment_id,
            course_title=request.course_title,
            skill_level=request.skill_level,
            answers=request.answers,
            learning_goal=request.learning_goal or "",
            name=request.name or auth_user.get("name"),
        )
    except ValueError as exc:
        code = status.HTTP_400_BAD_REQUEST if "not available" in str(exc).lower() else status.HTTP_404_NOT_FOUND
        raise HTTPException(status_code=code, detail=str(exc))


@app.post("/roadmap/generate", status_code=status.HTTP_201_CREATED, dependencies=[Depends(_require_admin)])
async def generate_roadmap_endpoint(request: RoadmapGenerateRequest):
    """Generate and persist a roadmap graph from Pinecone Cloud TOC metadata or LLM curriculum."""
    use_toc = request.use_vector_toc if request.use_vector_toc is not None else request.use_chroma_toc
    roadmap = await ROADMAP.generate_roadmap(
        course_title=request.course_title,
        roadmap_id=request.roadmap_id,
        course_id=request.course_id,
        course_slug=request.course_slug,
        level=request.level,
        status=request.status,
        use_chroma_toc=use_toc,
        fetch_youtube=request.fetch_youtube,
    )
    return {"status": "success", "roadmap": roadmap}


@app.post("/roadmap/generate-all", status_code=status.HTTP_201_CREATED, dependencies=[Depends(_require_admin)])
async def generate_all_roadmaps_endpoint(request: BatchRoadmapGenerateRequest):
    """Batch-generate roadmaps for every course in course_catalog and Pinecone Cloud."""
    summary = await ROADMAP.generate_all_roadmaps(
        only_missing=request.only_missing,
        fetch_youtube=request.fetch_youtube,
        status=request.status,
    )
    return {"status": "success", **summary}


@app.patch("/roadmap/{roadmap_id}/status", status_code=status.HTTP_200_OK, dependencies=[Depends(_require_admin)])
async def update_roadmap_status_endpoint(roadmap_id: str, request: RoadmapStatusUpdate):
    """Publish or mark a roadmap as draft."""
    updated = await asyncio.to_thread(ROADMAP.update_roadmap_status, roadmap_id, request.status)
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Roadmap '{roadmap_id}' not found.")
    return {"status": "success", "roadmap": updated}


@app.get("/admin/courses", status_code=status.HTTP_200_OK, dependencies=[Depends(_require_admin)])
async def admin_list_courses_endpoint():
    """List all courses and roadmaps (published, draft, catalog, Pinecone KB) for Admin management."""
    courses = await asyncio.to_thread(ROADMAP.list_admin_courses)
    return {"status": "success", "courses": courses}


@app.delete("/admin/courses/{course_slug}", status_code=status.HTTP_200_OK, dependencies=[Depends(_require_admin)])
async def admin_delete_course_endpoint(
    course_slug: str,
    delete_vectors: bool = Query(default=True),
    delete_s3: bool = Query(default=False),
):
    """Cascade-delete a course from roadmaps, course_catalog, profiles, Pinecone Cloud, and optionally S3."""
    try:
        result = await asyncio.to_thread(
            ROADMAP.delete_course_completely,
            course_slug,
            delete_vectors,
            delete_s3,
        )
        return {"status": "success", **result}
    except KeyError as exc:
        msg = str(exc.args[0]) if exc.args else str(exc)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=msg)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@app.delete("/roadmap/{roadmap_id}", status_code=status.HTTP_200_OK, dependencies=[Depends(_require_admin)])
async def admin_delete_roadmap_endpoint(roadmap_id: str):
    """Delete a roadmap graph only while preserving course_catalog and Pinecone KB chunks."""
    removed = await asyncio.to_thread(ROADMAP.delete_roadmap_only, roadmap_id)
    if removed is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Roadmap '{roadmap_id}' not found.")
    return {"status": "success", **removed}


@app.patch("/admin/roadmaps/{roadmap_id}", status_code=status.HTTP_200_OK, dependencies=[Depends(_require_admin)])
async def admin_update_roadmap_endpoint(roadmap_id: str, request: RoadmapAdminUpdateRequest):
    """Update roadmap metadata or module node titles, descriptions, and YouTube links."""
    updated = await asyncio.to_thread(ROADMAP.update_admin_roadmap, roadmap_id, request.model_dump(exclude_none=True))
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Roadmap '{roadmap_id}' not found.")
    return {"status": "success", "roadmap": updated}


@app.get("/roadmap/{roadmap_id}", status_code=status.HTTP_200_OK)
async def get_roadmap_endpoint(
    roadmap_id: str,
    user_id: str | None = Query(default=None),
    auth_user: dict = Depends(_require_auth),
):
    """Return roadmap graph merged with authenticated student's progress and assessment weak/strong topics."""
    resolved_uid = auth_user["sub"] or user_id
    merged = await asyncio.to_thread(ROADMAP.get_merged_roadmap, roadmap_id, resolved_uid)
    if merged is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Roadmap '{roadmap_id}' not found.")
    return merged


@app.get("/roadmap/{roadmap_id}/node/{node_id}", status_code=status.HTTP_200_OK)
async def get_roadmap_node_endpoint(
    roadmap_id: str,
    node_id: str,
    user_id: str | None = Query(default=None),
    auth_user: dict = Depends(_require_auth),
):
    """Return node YouTube videos, external links, grounded summary, and S3 sources."""
    resolved_uid = auth_user["sub"] or user_id
    detail = await asyncio.to_thread(ROADMAP.get_node_detail, roadmap_id, node_id, resolved_uid)
    if detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Roadmap or node not found.")
    return detail


@app.patch("/roadmap/{roadmap_id}/progress", status_code=status.HTTP_200_OK)
async def update_roadmap_progress_endpoint(
    roadmap_id: str,
    request: NodeProgressUpdate,
    auth_user: dict = Depends(_require_auth),
):
    """Update authenticated student's node or subtopic completion status and return updated merged roadmap."""
    try:
        updated = await asyncio.to_thread(
            ROADMAP.update_progress,
            roadmap_id,
            auth_user["sub"],
            request.node_id,
            request.status,
            request.subtopic_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Roadmap '{roadmap_id}' not found.")
    return updated


@app.post("/voice/transcribe", status_code=status.HTTP_200_OK)
async def voice_transcribe_endpoint(
    file: UploadFile = File(...),
    language: str | None = Form(default=None),
    auth_user: dict = Depends(_require_auth),
):
    """Transcribe multilingual student voice input using Groq Whisper STT."""
    audio_bytes = await file.read()
    if not audio_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Audio recording is empty.")
    if len(audio_bytes) > VOICE.MAX_AUDIO_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Audio file exceeds 25 MB limit.")
    try:
        result = await VOICE.transcribe_audio(
            audio_bytes=audio_bytes,
            filename=file.filename or "voice.webm",
            language_hint=language,
        )
        return {"status": "success", **result}
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception as exc:
        logger.exception("Voice transcription failed")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@app.post("/voice/speak", status_code=status.HTTP_200_OK)
async def voice_speak_endpoint(
    request: VoiceSpeakRequest,
    auth_user: dict = Depends(_require_auth),
):
    """Synthesize multilingual neural speech MP3 audio for AI Tutor replies via edge-tts."""
    try:
        audio_bytes, canonical_lang, voice_name = await VOICE.synthesize_speech_bytes(
            text=request.text,
            language=request.language,
        )
        return Response(
            content=audio_bytes,
            media_type="audio/mpeg",
            headers={
                "X-Voice-Name": voice_name,
                "X-Voice-Language": canonical_lang,
                "Cache-Control": "no-store",
            },
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception as exc:
        logger.exception("Voice synthesis failed")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))

