import asyncio
from datetime import datetime, timezone
import logging
import os
import uuid
import chromadb
from botocore.exceptions import NoCredentialsError
from fastapi import FastAPI, File, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import HttpUrl
from app import constant as CONSTANT
from app import data_access as S3_FILE
from app import mongodb_conn
from app.models import ChatRequest, ChatResponse
from app.scripts import pdf_scrape as PDF_SCRAPE
from app.scripts import web_scrape as WEB_SCRAPE
from app.views import (
    generate_history_title,
    generate_rag_response,
    is_new_session,
    save_chat_history,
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

@app.get("/", status_code=status.HTTP_200_OK)
async def home():
    return {
        "message": "Welcome to LMS RAG for Students API",
        "status": "Running"
    }

@app.post("/upload-file", status_code=status.HTTP_201_CREATED)
async def upload_file(file: UploadFile = File(...)):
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
      s3_file_key = f"{S3_FILE.S3_DIRECTORY}{file.filename}"
      client = S3_FILE.s3_client
      client.upload_fileobj(file.file, S3_FILE.BUCKET_NAME, s3_file_key)
      logger.info("File uploaded successfully to S3: %s", S3_FILE.BUCKET_NAME)
      return {
          "status": "success",
          "message": "File uploaded successfully to S3",
          "filename": file.filename,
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

@app.post("/extract-file", status_code=status.HTTP_201_CREATED)
async def extract_file():
  try:
    if not S3_FILE.BUCKET_NAME:
      raise HTTPException(
          status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
          detail="S3 bucket name is not configured.",
      )
    bucket_name = S3_FILE.BUCKET_NAME  
    s3_directory = S3_FILE.S3_DIRECTORY.strip("/")
    s3_folder_path = f"s3://{bucket_name}/{s3_directory}/"
    logger.info("Getting s3 path for the files")
    extractor = PDF_SCRAPE.PDFExtractor(s3_folder_path)
    logger.info("Extracting files in s3")
    collection = extractor.store_to_chroma()
    if collection is None:
      raise HTTPException(
          status_code=status.HTTP_404_NOT_FOUND,
          detail="No extractable files or content found in S3 path.",
      )
    logger.info("PDFExtractor completed successfully.")
    return {
        "status": "success",
        "message": "Data extracted and stored to Chroma successfully.",
    }
  except HTTPException:
    raise
  except Exception as e:
    logger.exception("Extraction failed")
    raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

# @app.post("/upload-website")
# async def upload_website_scrape(url:HttpUrl):
#     crawler = WEB_SCRAPE.WebScrapping(source_url=str(url))
#     scraped_data = crawler.scrape_webpages()
#     crawler.chunk_and_store_embeddings(scraped_data)
#     logger.info("The Uploaded URL is extracted and stored to the DB.")
#     return {"status": "success", "url": str(url)}
   

@app.post("/chat", response_model=ChatResponse, status_code=status.HTTP_200_OK)
async def chat_endpoint(request: ChatRequest):
    """Receive user query, run RAG pipeline, log conversation turn, and return structured response."""
    logger.info("Chat API START: %s", datetime.now(timezone.utc).isoformat())

    payload = request.model_dump()
    cleaned_query = " ".join(request.query.split())
    response_id = str(uuid.uuid4())
    session_id = request.session_id or str(uuid.uuid4())
    request_id = request.request_id or str(uuid.uuid4())

    status_code = CONSTANT.SUCCESS_CODE
    response_message = ""
    response_sources: list[dict] = []
    input_tokens = 0
    output_tokens = 0
    history_title = ""
    title_in_tokens = 0
    title_out_tokens = 0
    resolved_language = request.language
    guardrail_triggered = False

    try:
        rag_result = await generate_rag_response(
            query=cleaned_query,
            language=request.language,
            lms_name=request.lms_name,
        )
        response_message = rag_result.get("answer") or CONSTANT.ERROR_MESSAGE
        response_sources = rag_result.get("sources") or []
        input_tokens = int(rag_result.get("input_tokens") or 0)
        output_tokens = int(rag_result.get("output_tokens") or 0)
        resolved_language = rag_result.get("language") or request.language
        guardrail_triggered = bool(rag_result.get("guardrail_triggered"))
    except Exception as e:
        logger.exception("Failed to generate chat response for query '%s': %s", cleaned_query, e)
        err_text = str(e)
        if any(tok in err_text for tok in ("ThrottlingException", "ServiceUnavailableException", "Too many connections", "rate_limit", "429", "Timeout")):
            status_code = CONSTANT.THROTTLE_ERROR_CODE
            response_message = CONSTANT.THROTTLE_ERROR_MESSAGE
        else:
            status_code = CONSTANT.ERROR_CODE
            response_message = CONSTANT.ERROR_MESSAGE
        response_sources = []

    collection = mongodb_conn()
    new_session = True if not request.session_id else await asyncio.to_thread(is_new_session, collection, session_id)
    if new_session and status_code == CONSTANT.SUCCESS_CODE and not guardrail_triggered:
        history_title, title_in_tokens, title_out_tokens = await generate_history_title(
            cleaned_query or CONSTANT.EMPTY_PROMPT,
            resolved_language,
        )

    total_input_tokens = input_tokens + title_in_tokens
    total_output_tokens = output_tokens + title_out_tokens
    now = datetime.now(timezone.utc)

    update_data = {
        "userId": request.user_id,
        "sessionId": session_id,
        "requestId": request_id,
        "responseSourceUrl": response_sources,
        "responseDetails": [{
            "payload": payload,
            "requestPrompt": request.query,
            "modelName": os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
            "embeddingModelName": "all-MiniLM-L6-v2",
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
    }

    await asyncio.to_thread(save_chat_history, collection, update_data)
    logger.info("Chat API END: %s", datetime.now(timezone.utc).isoformat())

    return JSONResponse(
        status_code=status_code,
        content={
            "status_code": status_code,
            "data": {
                "content": response_message,
                "source_file": response_sources,
                "response_id": response_id,
                "history_title": history_title or None,
                "input_tokens": total_input_tokens,
                "output_tokens": total_output_tokens,
            },
        },
    )

@app.delete("/delete-collection", status_code=status.HTTP_200_OK)
def delete_chroma_collection():
    try:
        client = chromadb.CloudClient(api_key=os.getenv("CHROMA_API_KEY"),tenant=os.getenv("TENANT"),database=os.getenv("DATABASE"))
        collection_name = CONSTANT.CHROMA_COLLECTIONS
        try:
            collection = client.get_collection(name=collection_name)
        except Exception as exc:
            if "not found" in str(exc).lower() or "does not exist" in str(exc).lower():
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Collection '{collection_name}' not found.",
                )
            raise
        existing_ids = collection.get()["ids"]
        if existing_ids:
            collection.delete(ids=existing_ids)
        return {"status": "success", "message": f"Collection '{collection_name}' deleted."}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

