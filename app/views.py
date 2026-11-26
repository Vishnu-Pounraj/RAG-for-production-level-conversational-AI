import asyncio
import logging
import os
import re

import yaml
from dotenv import load_dotenv
from groq import AsyncGroq

from .retriever import HybridRetrieval

load_dotenv()

logger = logging.getLogger(__name__)

retriever = HybridRetrieval()
groq_client = AsyncGroq(api_key=os.getenv("GROQ_API_KEY"))

PROMPT_PATH = os.path.join(os.path.dirname(__file__), "../prompts.yaml")
with open(PROMPT_PATH, "r", encoding="utf-8") as f:
    prompts = yaml.safe_load(f)

prompt_template = prompts["rag_chat_prompt"]


async def generate_rag_response(query: str) -> dict:
    """Execute hybrid search, format context via prompt template, and return a non-streaming RAG response."""
    try:
        logger.info(f"Running hybrid search for query: {query}")

        if asyncio.iscoroutinefunction(getattr(retriever, "hybrid_search", None)):
            search_results = await retriever.hybrid_search(query=query)
        else:
            search_results = await asyncio.to_thread(retriever.hybrid_search, query=query)

        if not search_results:
            return {"answer": "I cannot find the answer in the provided documents.", "sources": []}

        context = []
        source_map = {}

        for idx, hit in enumerate(search_results, start=1):
            source_data = hit.get("source") if isinstance(hit.get("source"), dict) else {}
            source_url = (hit.get("source_url") or source_data.get("source_url") or "").strip()
            title = (hit.get("title") or source_data.get("title") or source_data.get("document_name") or source_data.get("source") or f"Document-{idx}").strip()
            chapter = (hit.get("chapter") or source_data.get("chapter") or "").strip()
            heading = (hit.get("heading") or source_data.get("heading") or source_data.get("section") or "").strip()
            text_content = (hit.get("content") or hit.get("text") or "").strip()

            if not text_content:
                continue

            tag = f"[Source-{idx}]"
            if source_url:
                source_map[tag] = {"id": tag, "source_url": source_url, "title": title, "chapter": chapter, "heading": heading}

            meta_line = " | ".join(part for part in (title, chapter, heading, source_url) if part)
            context.append(f"{tag} ({meta_line})\n{text_content}" if meta_line else f"{tag}\n{text_content}")

        if not context:
            return {"answer": "I cannot find the answer in the provided documents.", "sources": []}

        formatted_context = "\n\n---\n\n".join(context)
        final_prompt = prompt_template.format(context=formatted_context, query=query, user_prompt=query)

        chat_completion = await groq_client.chat.completions.create(messages=[{"role": "user", "content": final_prompt}], model="openai/gpt-oss-20b", temperature=0.1, stream=False)

        full_generated_text = (chat_completion.choices[0].message.content or "").strip() if chat_completion.choices else ""

        cited_tags = set(re.findall(r"\[Source-\d+\]", full_generated_text))
        used_sources = []
        seen_urls = set()
        target_tags = sorted(cited_tags) if cited_tags else list(source_map.keys())

        for tag in target_tags:
            if tag in source_map:
                meta = source_map[tag]
                url = meta["source_url"]
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    used_sources.append(meta)

        return {"answer": full_generated_text, "sources": used_sources}

    except Exception as e:
        logger.error(f"Error in generate_rag_response: {str(e)}")
        raise
