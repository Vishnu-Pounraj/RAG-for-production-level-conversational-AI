import logging
import os
import re
import time
import uuid
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from dotenv import load_dotenv
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from selenium import webdriver
from selenium.webdriver.chrome.options import Options

from app import constant as CONSTANT
from app import get_chroma_client

load_dotenv()

logger = logging.getLogger(__name__)


class WebScrapping:
    def __init__(self, source_url: str, delay: float = 1.5, course_name: str | None = None, max_pages: int = 25):
        self.source_url = source_url
        self.delay = delay
        self.max_pages = max(1, int(max_pages))
        self.course_name = (course_name or "").strip() or urlparse(source_url).netloc
        self.course_slug = re.sub(r"[^a-z0-9]+", "_", self.course_name.lower()).strip("_") or "web_course"

        parsed_source_url = urlparse(source_url)
        self.base_domain = parsed_source_url.netloc

        self.options = Options()
        self.options.add_argument("--headless=new")
        self.chrome_options = Options()
        self.chrome_options.add_argument("--headless")
        self.chrome_options.add_argument("--disable-gpu")
        self.chrome_options.add_argument("--no-sandbox")

    def _crawl_site_links(self):
        visited_urls = set()
        queue = [self.source_url]
        discovered_set = set()

        # driver = webdriver.Chrome(options=self.chrome_options)
        driver = webdriver.Edge(options=self.options)

        try:
            while queue and len(discovered_set) < self.max_pages:
                current_url = queue.pop(0)
                if current_url in visited_urls:
                    continue
                visited_urls.add(current_url)
                discovered_set.add(current_url)
                try:
                    driver.get(current_url)
                    time.sleep(self.delay)
                    
                    soup = BeautifulSoup(driver.page_source, 'html.parser')

                    for tag in soup.find_all('a', href=True):
                        raw_href = tag['href']
                        absolute_url = urljoin(current_url, raw_href)
                        parsed_link = urlparse(absolute_url)

                        if parsed_link.netloc == self.base_domain:
                            clean_url = absolute_url.split('#')[0]
                            if not clean_url.lower().endswith(('.png', '.jpg', '.jpeg', '.pdf', '.zip', '.css', '.js', '.ico', '.svg')):
                                if clean_url not in visited_urls and clean_url not in queue:
                                    queue.append(clean_url)

                except Exception as e:
                    logger.info(f"crawling link {current_url}: {e}")

        finally:
            driver.quit()
        return discovered_set

    def scrape_webpages(self):
        web_pages = self._crawl_site_links()

        scraped_data = []
        driver = webdriver.Chrome(options=self.chrome_options)

        try:
            for url in sorted(web_pages):
                try:
                    logger.info(f"Scraping page: {url}")
                    driver.get(url)
                    time.sleep(self.delay)
                    soup = BeautifulSoup(driver.page_source, "html.parser")
                    for tag in soup(CONSTANT.DECOMPOSE_TAGS):
                        tag.decompose()

                    title_elements = soup.find(CONSTANT.TITLE_TAGS)
                    title = title_elements.get_text(strip=True) if title_elements else "Untitled Page"

                    content_elements = soup.find_all(CONSTANT.MAIN_CONTENT)
                    page_text_chunks = []
                    for element in content_elements:
                        text = element.get_text(separator=" ", strip=True)
                        if text and len(text) > 20:
                            page_text_chunks.append(text)
                            
                    page_text = "\n".join(page_text_chunks)
                    if page_text:
                        scraped_data.append({
                            "title": title,
                            "page_text": page_text,
                            "source": url
                        })
                        logger.info(f"Extracted {len(page_text)} characters from {url}")
                    else:
                        logger.warning(f"No text found on page: {url}")
                        
                except Exception as e:
                    logger.warning(f"Failed to scrape {url}: {e}")
        finally:
            driver.quit()
        return scraped_data

    def chunk_and_store_embeddings(self, scraped_data: list, persist_directory=CONSTANT.CHROMA_DIRS, tenant=CONSTANT.CHROMA_TENANT, database=CONSTANT.CHROMA_DB):
        logger.info("Initializing Hugging Face embeddings and text chunker...")

        embeddings = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")

        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=6000,
            chunk_overlap=600,
            separators=["\n\n", "\n", " ", ""]
        )
        
        all_chunks = []
        all_metadatas = []
        all_ids = []  

        for doc in scraped_data:
            title = doc.get("title", "Untitled Page")
            page_text = doc.get("page_text", "")
            source = doc.get("source", "")

            if not page_text.strip():
                continue

            chunks = text_splitter.split_text(page_text)

            for i, chunk in enumerate(chunks):
                chunk_id = str(uuid.uuid4())
                all_chunks.append(chunk)
                all_ids.append(chunk_id)
                all_metadatas.append({
                    "title": title,
                    "document_title": self.course_name,
                    "course_name": self.course_name,
                    "course_slug": self.course_slug,
                    "chapter": title,
                    "heading": title,
                    "source_type": "web",
                    "source_url": source,
                    "chunk_index": i
                })

        if all_chunks:
            logger.info(f"Generating embeddings and storing {len(all_chunks)} chunks into ChromaDB...")

            chunk_embeddings = embeddings.embed_documents(all_chunks)

            client = get_chroma_client(persist_directory=persist_directory)
            collection_name = CONSTANT.CHROMA_COLLECTIONS
            collection = client.get_or_create_collection(name=collection_name)

            for src_url in sorted({m.get("source_url", "") for m in all_metadatas if m.get("source_url")}):
                try:
                    collection.delete(where={"source_url": src_url})
                except Exception:
                    pass

            collection.add(
                ids=all_ids,
                documents=all_chunks,
                embeddings=chunk_embeddings,
                metadatas=all_metadatas
            )
            logger.info("Successfully embedded and stored all chunks into ChromaDB!")
        else:
            logger.warning("No text chunks generated for ingestion.")


if __name__ == "__main__":
    crawler = WebScrapping()
    scraped_data = crawler.scrape_webpages()
    crawler.chunk_and_store_embeddings(scraped_data)
