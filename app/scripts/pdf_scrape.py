import io
import logging
import os
import re
import shutil
import subprocess
import tempfile
import uuid
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from typing import Any
from urllib.parse import urlparse

import docx
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph
from dotenv import load_dotenv
import numpy as np
from PIL import Image
import pymupdf as fitz
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
try:
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE
except ImportError:
    Presentation = None
    MSO_SHAPE_TYPE = None

from app import constant as CONSTANT
from app import data_access as S3_DATA
from app import get_vector_client
from app.embeddings import get_embeddings

try:
    import openpyxl
except ImportError:
    openpyxl = None

load_dotenv()

_DEFAULT_TESSERACT_PATH = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

logger = logging.getLogger(__name__)

_SUPPORTED_EXTENSIONS = (".pdf", ".docx", ".ppt", ".pptx", ".xlsx", ".txt")
_GENERIC_DOC_TITLES = {
    "untitled",
    "document",
    "microsoft word",
    "powerpoint presentation",
    "presentation",
    "slide 1",
}


class PDFExtractor:
    """Extracts TOC-structured content from PDF, DOCX, PPT/PPTX, XLSX, and TXT files for LMS RAG."""

    def __init__(self, directory_path: str, course_name: str | None = None):
        """Initialize with an S3 URI (`s3://bucket/prefix/`) or local folder/file path."""
        self.directory_path = directory_path
        self.course_name = (course_name or "").strip() or None
        self._s3_keys: dict[str, str] = {}
        self._tesseract_available: bool | None = None
        self.last_course_summaries: list[dict[str, Any]] = []

    def extract_all(self) -> list[dict[str, Any]]:
        """Extract structured TOC-based records from all supported files in `directory_path`."""
        all_extracted_data: list[dict[str, Any]] = []
        self._s3_keys = {}
        doc_counter = 0

        if self.directory_path.startswith("s3://"):
            s3_client = S3_DATA.s3_client
            parsed_url = urlparse(self.directory_path)
            bucket_name = parsed_url.netloc
            prefix = parsed_url.path.lstrip("/")

            try:
                paginator_token = None
                found_any = False

                while True:
                    list_kwargs: dict[str, Any] = {"Bucket": bucket_name, "Prefix": prefix}
                    if paginator_token:
                        list_kwargs["ContinuationToken"] = paginator_token

                    response = s3_client.list_objects_v2(**list_kwargs)
                    contents = response.get("Contents", [])
                    if contents:
                        found_any = True

                    for obj in contents:
                        file_key = obj["Key"]
                        if file_key == prefix or file_key.endswith("/"):
                            continue

                        file_name = os.path.basename(file_key)
                        if not file_name.lower().endswith(_SUPPORTED_EXTENSIONS):
                            logger.warning(f"Unsupported file format: {file_name}")
                            continue

                        doc_counter += 1
                        doc_id = f"doc_{doc_counter:03d}"
                        self._s3_keys[doc_id] = file_key

                        logger.info(f"Processing file from S3 ({doc_id}): {file_name}")
                        file_obj = s3_client.get_object(Bucket=bucket_name, Key=file_key)
                        file_bytes = io.BytesIO(file_obj["Body"].read())

                        records = self._extract_by_extension(file_bytes, file_name=file_name, doc_id=doc_id)
                        all_extracted_data.extend(records)

                    if not response.get("IsTruncated"):
                        break
                    paginator_token = response.get("NextContinuationToken")

                if not found_any:
                    logger.warning(f"No files found in S3 path: {self.directory_path}")

                return all_extracted_data

            except Exception as e:
                logger.error(f"Failed to process S3 directory: {e}")
                return all_extracted_data

        if os.path.isfile(self.directory_path):
            file_paths = [self.directory_path]
        elif os.path.isdir(self.directory_path):
            file_paths = sorted(
                os.path.join(root, fname)
                for root, _, files in os.walk(self.directory_path)
                for fname in files
            )
        else:
            logger.warning(f"Path does not exist or is unsupported: {self.directory_path}")
            return all_extracted_data

        for local_path in file_paths:
            file_name = os.path.basename(local_path)
            if not file_name.lower().endswith(_SUPPORTED_EXTENSIONS):
                logger.warning(f"Unsupported file format: {file_name}")
                continue

            doc_counter += 1
            doc_id = f"doc_{doc_counter:03d}"
            logger.info(f"Processing local file ({doc_id}): {file_name}")
            records = self._extract_by_extension(local_path, file_name=file_name, doc_id=doc_id)
            all_extracted_data.extend(records)

        return all_extracted_data

    def _extract_by_extension(self, file_source: str | io.BytesIO, file_name: str, doc_id: str) -> list[dict[str, Any]]:
        lower_name = file_name.lower()
        if lower_name.endswith(".pdf"):
            return self._extract_pdf(file_source, doc_id=doc_id, file_name=file_name)
        if lower_name.endswith(".docx"):
            return self._extract_docx(file_source, doc_id=doc_id, file_name=file_name)
        if lower_name.endswith((".ppt", ".pptx")):
            return self._extract_ppt(file_source, doc_id=doc_id, file_name=file_name)
        if lower_name.endswith(".xlsx"):
            return self._extract_xlsx(file_source, doc_id=doc_id, file_name=file_name)
        if lower_name.endswith(".txt"):
            return self._extract_txt(file_source, doc_id=doc_id, file_name=file_name)
        logger.warning(f"Unsupported file format: {file_name}")
        return []

    def _extract_txt(self, file_path: str | io.BytesIO, doc_id: str = "doc_001", file_name: str | None = None) -> list[dict[str, Any]]:
        """Extract heading/paragraph records from a plain `.txt` file."""
        stream = self._read_stream_bytes(file_path)
        display_name = os.path.basename(file_name or (file_path if isinstance(file_path, str) else "notes.txt"))
        text = stream.decode("utf-8", errors="ignore").strip()
        if not text:
            return []
        doc_title = self._resolve_doc_title(None, display_name)
        records: list[dict[str, Any]] = []
        current_heading = doc_title
        buffer: list[str] = []
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            level = self._infer_heading_level(line)
            if level is not None:
                if buffer:
                    records.append(self._build_record(
                        title=current_heading,
                        content="\n".join(buffer),
                        doc_id=doc_id,
                        file_name=display_name,
                        doc_title=doc_title,
                        chapter=current_heading,
                        heading=current_heading,
                        source_type="txt",
                    ))
                    buffer = []
                current_heading = line
            else:
                buffer.append(line)
        if buffer or not records:
            records.append(self._build_record(
                title=current_heading,
                content="\n".join(buffer) or text,
                doc_id=doc_id,
                file_name=display_name,
                doc_title=doc_title,
                chapter=current_heading,
                heading=current_heading,
                source_type="txt",
            ))
        return records

    def _extract_xlsx(self, file_path: str | io.BytesIO, doc_id: str = "doc_001", file_name: str | None = None) -> list[dict[str, Any]]:
        """Extract sheet-by-sheet tabular records from `.xlsx` workbooks."""
        if openpyxl is None:
            logger.warning("openpyxl is not installed; skipping .xlsx extraction.")
            return []
        stream = self._read_stream_bytes(file_path)
        display_name = os.path.basename(file_name or (file_path if isinstance(file_path, str) else "workbook.xlsx"))
        doc_title = self._resolve_doc_title(None, display_name)
        wb = openpyxl.load_workbook(io.BytesIO(stream), data_only=True, read_only=True)
        records: list[dict[str, Any]] = []
        try:
            for sheet_name in wb.sheetnames:
                ws = wb[sheet_name]
                rows_text: list[str] = []
                headers: list[str] | None = None
                for row_idx, row in enumerate(ws.iter_rows(values_only=True)):
                    cells = [str(c).strip() if c is not None else "" for c in row]
                    if not any(cells):
                        continue
                    if headers is None and row_idx == 0:
                        headers = cells
                        rows_text.append(" | ".join(c for c in cells if c))
                    elif headers:
                        pairs = [f"{h}: {v}" for h, v in zip(headers, cells) if h and v]
                        rows_text.append("; ".join(pairs) if pairs else " | ".join(c for c in cells if c))
                    else:
                        rows_text.append(" | ".join(c for c in cells if c))
                if rows_text:
                    records.append(self._build_record(
                        title=sheet_name,
                        content="\n".join(rows_text),
                        doc_id=doc_id,
                        file_name=display_name,
                        doc_title=doc_title,
                        chapter=sheet_name,
                        heading=sheet_name,
                        page_or_slide=f"Sheet: {sheet_name}",
                        source_type="xlsx",
                    ))
        finally:
            wb.close()
        return records

    def _build_record(self, title: str, content: str, doc_id: str, file_name: str, doc_title: str, heading: str, source_type: str, chapter: str = "", section: str = "", subsection: str = "", page_or_slide: str | int | None = None) -> dict[str, Any]:
        """Build a standardized RAG record with hierarchical TOC metadata."""
        metadata: dict[str, Any] = {
            "document_id": doc_id,
            "file_name": file_name,
            "document_title": doc_title,
            "chapter": chapter or "",
            "section": section or "",
            "subsection": subsection or "",
            "heading": heading,
            "source_type": source_type,
        }
        if page_or_slide is not None:
            metadata["page_or_slide"] = str(page_or_slide)

        return {
            "title": title,
            "content": content.strip(),
            "metadata": metadata,
        }

    def _clean_title_from_filename(self, file_name: str) -> str:
        stem = os.path.splitext(os.path.basename(file_name))[0]
        cleaned = re.sub(r"[_\-]+", " ", stem).strip()
        cleaned = re.sub(r"\s+", " ", cleaned)
        return cleaned or os.path.basename(file_name)

    def _resolve_doc_title(self, candidate: str | None, file_name: str) -> str:
        if candidate:
            cleaned = re.sub(r"\s+", " ", candidate).strip()
            lowered = cleaned.lower()
            if (
                cleaned
                and lowered not in _GENERIC_DOC_TITLES
                and not lowered.startswith("microsoft word -")
                and not lowered.endswith((".pdf", ".docx", ".ppt", ".pptx"))
            ):
                return cleaned
        return self._clean_title_from_filename(file_name)

    def _infer_heading_level(self, text: str) -> int | None:
        """Infer heading depth (1=chapter, 2=section, 3=subsection) from numbering or keywords."""
        stripped = re.sub(r"\s+", " ", text).strip()
        if not stripped or len(stripped) > 160:
            return None

        if re.match(r"^\d+\.\d+\.\d+(?:\.\d+)*\.?\s+\S+", stripped):
            return 3
        if re.match(r"^\d+\.\d+\.?\s+\S+", stripped):
            return 2
        if re.match(r"^(?:chapter|module|unit|part|lesson)\s+\d+(?:\b|[:.\-\s])", stripped, re.IGNORECASE):
            return 1
        if re.match(r"^\d+\.?\s+[A-Z][^\n]{1,120}$", stripped):
            return 1
        return None

    def _update_hierarchy(self, hierarchy: dict[str, str], level: int, heading: str) -> dict[str, str]:
        updated = dict(hierarchy)
        if level <= 1:
            updated["chapter"] = heading
            updated["section"] = ""
            updated["subsection"] = ""
        elif level == 2:
            updated["section"] = heading
            updated["subsection"] = ""
        else:
            updated["subsection"] = heading
        return updated

    def _ocr_image_bytes(self, image_bytes: bytes, context_label: str) -> str:
        if self._tesseract_available is False:
            return ""
        try:
            import cv2
            import pytesseract

            if os.path.exists(_DEFAULT_TESSERACT_PATH):
                pytesseract.pytesseract.tesseract_cmd = _DEFAULT_TESSERACT_PATH
            image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
            if image.width < 32 or image.height < 32:
                return ""
            img = np.array(image)
            gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
            _, thresh = cv2.threshold(gray, 150, 255, cv2.THRESH_BINARY)
            text = pytesseract.image_to_string(thresh).strip()
            self._tesseract_available = True
            return text
        except ImportError:
            self._tesseract_available = False
            logger.warning("OCR dependencies (cv2/pytesseract) unavailable; skipping image OCR.")
            return ""
        except Exception as img_err:
            if img_err.__class__.__name__ == "TesseractNotFoundError":
                self._tesseract_available = False
                logger.warning("Tesseract OCR executable not found; skipping image OCR.")
                return ""
            logger.warning(f"Failed to OCR image ({context_label}): {img_err}")
            return ""

    def _read_stream_bytes(self, file_path: str | io.BytesIO) -> bytes:
        if isinstance(file_path, io.BytesIO):
            file_path.seek(0)
            return file_path.read()
        with open(file_path, "rb") as f:
            return f.read()

    def _strip_leading_heading(self, text: str, heading: str) -> str:
        lines = text.splitlines()
        if not lines:
            return ""
        norm_heading = re.sub(r"\s+", " ", heading).strip().lower()
        first_line = re.sub(r"\s+", " ", lines[0]).strip().lower()
        if first_line == norm_heading:
            return "\n".join(lines[1:]).strip()
        return text.strip()

    def _is_toc_like_page(self, page_text: str) -> bool:
        lines = [line.strip() for line in page_text.splitlines() if line.strip()]
        if not lines:
            return False
        first_lines = " ".join(lines[:3]).lower()
        dotted_or_numbered = sum(
            1 for line in lines if re.search(r"(?:\.{3,}|\s{2,})\d{1,4}$", line)
        )
        if "table of contents" in first_lines or first_lines.startswith("contents"):
            return dotted_or_numbered >= 2 or len(lines) >= 3
        return len(lines) >= 4 and (dotted_or_numbered / len(lines)) >= 0.45

    def _collect_pdf_page_elements(self, pdf: fitz.Document) -> dict[int, list[tuple[float, float, str]]]:
        """Extract reading-order `(y0, x0, text)` elements (text lines + image OCR) per 1-based page."""
        page_elements: dict[int, list[tuple[float, float, str]]] = {}

        for page_num, page in enumerate(pdf, start=1):
            elements: list[tuple[float, float, str]] = []
            page_dict = page.get_text("dict")
            for block in page_dict.get("blocks", []):
                if block.get("type", 0) != 0:
                    continue
                for line in block.get("lines", []):
                    spans = [s for s in line.get("spans", []) if s.get("text", "").strip()]
                    if not spans:
                        continue
                    line_text = re.sub(r"\s+", " ", "".join(s["text"] for s in spans)).strip()
                    if line_text:
                        bbox = line.get("bbox") or (0.0, 0.0, 0.0, 0.0)
                        elements.append((float(bbox[1]), float(bbox[0]), line_text))

            seen_xrefs: set[int] = set()
            for img_info in page.get_image_info(xrefs=True):
                xref = img_info.get("xref", 0)
                if not xref or xref in seen_xrefs:
                    continue
                seen_xrefs.add(xref)
                bbox = img_info.get("bbox") or (0.0, 0.0, 0.0, 0.0)
                try:
                    base_image = pdf.extract_image(xref)
                    ocr_text = self._ocr_image_bytes(base_image["image"], f"page {page_num}")
                    if ocr_text:
                        elements.append((float(bbox[1]), float(bbox[0]), ocr_text))
                except Exception as img_err:
                    logger.warning(f"Failed to process image on page {page_num}: {img_err}")

            elements.sort(key=lambda item: (round(item[0], 1), round(item[1], 1)))
            page_elements[page_num] = elements

        return page_elements

    def _find_heading_y_on_page(self, elements: list[tuple[float, float, str]], heading: str) -> float | None:
        norm_heading = re.sub(r"\s+", " ", heading).strip().lower()
        if not norm_heading:
            return None
        for y0, _, text in elements:
            norm_block = re.sub(r"\s+", " ", text).strip().lower()
            if norm_block == norm_heading or norm_block.startswith(norm_heading):
                return y0
        for y0, _, text in elements:
            norm_block = re.sub(r"\s+", " ", text).strip().lower()
            if norm_heading in norm_block:
                return y0
        return None

    def _detect_pdf_headings_without_toc(self, pdf: fitz.Document) -> list[tuple[int, str, int, float | None]]:
        """Detect structural headings via numbering and font-size tiers when no PDF outline exists."""
        font_counts: Counter[float] = Counter()
        line_candidates: list[tuple[int, str, float, bool, float]] = []

        for page_num, page in enumerate(pdf, start=1):
            raw_text = page.get_text("text") or ""
            if self._is_toc_like_page(raw_text):
                continue

            page_dict = page.get_text("dict")
            for block in page_dict.get("blocks", []):
                if block.get("type", 0) != 0:
                    continue
                for line in block.get("lines", []):
                    spans = [s for s in line.get("spans", []) if s.get("text", "").strip()]
                    if not spans:
                        continue
                    line_text = re.sub(r"\s+", " ", "".join(s["text"] for s in spans)).strip()
                    if not line_text or re.fullmatch(r"\d{1,4}", line_text):
                        continue

                    max_size = max(float(s.get("size", 0.0)) for s in spans)
                    is_bold = any(
                        bool(int(s.get("flags", 0)) & 16) or "bold" in str(s.get("font", "")).lower()
                        for s in spans
                    )
                    for span in spans:
                        rounded_size = round(float(span.get("size", 0.0)), 1)
                        font_counts[rounded_size] += len(span.get("text", "").strip())

                    y0 = float(line.get("bbox", (0.0, 0.0, 0.0, 0.0))[1])
                    line_candidates.append((page_num, line_text, max_size, is_bold, y0))

        if not font_counts or not line_candidates:
            return []

        body_size = font_counts.most_common(1)[0][0]
        large_sizes = sorted({round(sz, 1) for _, _, sz, _, _ in line_candidates if sz >= body_size * 1.18}, reverse=True)
        size_to_level = {sz: min(idx + 1, 3) for idx, sz in enumerate(large_sizes[:3])}

        detected: list[tuple[int, str, int, float | None]] = []
        for page_num, line_text, max_size, is_bold, y0 in line_candidates:
            if len(line_text) > 140:
                continue

            numbered_level = self._infer_heading_level(line_text)
            rounded_sz = round(max_size, 1)

            if numbered_level is not None and (is_bold or max_size >= body_size * 1.02 or numbered_level >= 2):
                detected.append((numbered_level, line_text, page_num, y0))
            elif rounded_sz in size_to_level and not line_text.endswith((".", ",", ";")):
                detected.append((size_to_level[rounded_sz], line_text, page_num, y0))

        return detected

    def _slice_pdf_by_toc(self, *, toc_entries: list[tuple[int, str, int, float | None]], page_elements: dict[int, list[tuple[float, float, str]]], total_pages: int, doc_id: str, display_name: str, doc_title: str) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        hierarchy = {"chapter": "", "section": "", "subsection": ""}

        # Prefer exact text y0 on the target page so bookmark offsets never leak neighboring headings
        resolved_entries: list[tuple[int, str, int, float | None]] = []
        for level, heading, page_num, y_pos in toc_entries:
            if page_num < 1 or page_num > total_pages:
                continue
            cleaned_heading = re.sub(r"\s+", " ", heading).strip()
            if not cleaned_heading:
                continue
            matched_y = self._find_heading_y_on_page(page_elements.get(page_num, []), cleaned_heading)
            resolved_y = matched_y if matched_y is not None else y_pos
            resolved_entries.append((level, cleaned_heading, page_num, resolved_y))

        if not resolved_entries:
            return []

        first_page, _, first_y = resolved_entries[0][2], resolved_entries[0][1], resolved_entries[0][3]
        front_pages_text: list[str] = []
        front_page_nums: list[int] = []
        for p in range(1, first_page + 1):
            elems = page_elements.get(p, [])
            if p == first_page:
                if first_y is not None:
                    selected = [txt for y0, _, txt in elems if y0 < first_y - 4]
                else:
                    selected = []
            else:
                selected = [txt for _, _, txt in elems]
            joined = "\n".join(selected).strip()
            if joined and not self._is_toc_like_page(joined):
                front_pages_text.append(joined)
                front_page_nums.append(p)

        if front_pages_text:
            front_label = (
                str(front_page_nums[0])
                if len(front_page_nums) == 1
                else f"{front_page_nums[0]}-{front_page_nums[-1]}"
            )
            records.append(self._build_record(title=f"{doc_title} - Overview", content="\n\n".join(front_pages_text), doc_id=doc_id, file_name=display_name, doc_title=doc_title, heading="Overview", page_or_slide=front_label, source_type="pdf"))

        for idx, (level, heading, start_page, start_y) in enumerate(resolved_entries):
            hierarchy = self._update_hierarchy(hierarchy, level, heading)

            if idx + 1 < len(resolved_entries):
                next_page = resolved_entries[idx + 1][2]
                next_y = resolved_entries[idx + 1][3]
            else:
                next_page = total_pages + 1
                next_y = None

            pages_text: list[str] = []
            content_pages: list[int] = []

            end_page_bound = min(next_page, total_pages)
            for p in range(start_page, end_page_bound + 1):
                elems = page_elements.get(p, [])
                if not elems:
                    continue

                if p == start_page and p == next_page:
                    low = (start_y - 4) if start_y is not None else -1e9
                    high = (next_y - 4) if next_y is not None else 1e9
                    selected = [txt for y0, _, txt in elems if low <= y0 < high]
                elif p == start_page:
                    low = (start_y - 4) if start_y is not None else -1e9
                    selected = [txt for y0, _, txt in elems if y0 >= low]
                elif p == next_page:
                    if next_y is None:
                        selected = []
                    else:
                        selected = [txt for y0, _, txt in elems if y0 < next_y - 4]
                else:
                    selected = [txt for _, _, txt in elems]

                page_chunk = "\n".join(selected).strip()
                if p == start_page and page_chunk:
                    page_chunk = self._strip_leading_heading(page_chunk, heading)
                if page_chunk:
                    pages_text.append(page_chunk)
                    content_pages.append(p)

            if not pages_text:
                continue

            page_label = (
                str(content_pages[0])
                if len(content_pages) == 1
                else f"{content_pages[0]}-{content_pages[-1]}"
            )
            records.append(self._build_record(title=heading, content="\n\n".join(pages_text), doc_id=doc_id, file_name=display_name, doc_title=doc_title, chapter=hierarchy["chapter"], section=hierarchy["section"], subsection=hierarchy["subsection"], heading=heading, page_or_slide=page_label, source_type="pdf"))

        return records

    def _extract_pdf(self, file_path: str | io.BytesIO, doc_id: str = "doc_001", file_name: str | None = None) -> list[dict[str, Any]]:
        """Extract TOC-structured records from a PDF using bookmarks, heading detection, or page fallback."""
        stream = self._read_stream_bytes(file_path)
        display_name = os.path.basename(
            file_name or (file_path if isinstance(file_path, str) else "document.pdf")
        )

        with fitz.open(stream=stream, filetype="pdf") as pdf:
            doc_title = self._resolve_doc_title((pdf.metadata or {}).get("title"), display_name)
            page_elements = self._collect_pdf_page_elements(pdf)
            total_pages = len(pdf)

            raw_toc = pdf.get_toc(simple=False)
            toc_entries: list[tuple[int, str, int, float | None]] = []
            for entry in raw_toc:
                level, heading, page_num = int(entry[0]), str(entry[1]), int(entry[2])
                dest = entry[3] if len(entry) > 3 and isinstance(entry[3], dict) else {}
                to_point = dest.get("to")
                y_pos = float(to_point.y) if to_point is not None and hasattr(to_point, "y") else None
                toc_entries.append((level, heading, page_num, y_pos))

            if not toc_entries:
                toc_entries = self._detect_pdf_headings_without_toc(pdf)

            if toc_entries:
                records = self._slice_pdf_by_toc(toc_entries=toc_entries, page_elements=page_elements, total_pages=total_pages, doc_id=doc_id, display_name=display_name, doc_title=doc_title)
                if records:
                    return records

            fallback_records: list[dict[str, Any]] = []
            for page_num in range(1, total_pages + 1):
                page_text = "\n".join(txt for _, _, txt in page_elements.get(page_num, [])).strip()
                if not page_text:
                    continue
                heading = f"Page {page_num}"
                fallback_records.append(self._build_record(title=f"{doc_title} - {heading}", content=page_text, doc_id=doc_id, file_name=display_name, doc_title=doc_title, heading=heading, page_or_slide=str(page_num), source_type="pdf"))
            return fallback_records

    def _docx_heading_level(self, para: Paragraph) -> int | None:
        style_name = (para.style.name if para.style and para.style.name else "").strip()
        lower_style = style_name.lower()

        if lower_style.startswith("toc") or "toc heading" in lower_style:
            return -1

        match = re.match(r"^heading\s*(\d+)$", lower_style)
        if match:
            return min(int(match.group(1)), 3)

        if lower_style == "subtitle":
            return 2

        text = para.text.strip()
        if not text:
            return None

        inferred = self._infer_heading_level(text)
        if inferred is not None:
            runs = [r for r in para.runs if r.text.strip()]
            is_bold = bool(runs) and all(bool(r.bold) for r in runs)
            if is_bold or lower_style != "normal":
                return inferred

        return None

    def _extract_docx(self, file_path: str | io.BytesIO, doc_id: str = "doc_001", file_name: str | None = None) -> list[dict[str, Any]]:
        """Extract TOC/heading-structured records from a DOCX file in document reading order."""
        stream = self._read_stream_bytes(file_path)
        display_name = os.path.basename(
            file_name or (file_path if isinstance(file_path, str) else "document.docx")
        )
        doc = docx.Document(io.BytesIO(stream))

        title_candidate = doc.core_properties.title if doc.core_properties else None
        if not title_candidate:
            for para in doc.paragraphs[:10]:
                if para.style and para.style.name and para.style.name.lower() == "title" and para.text.strip():
                    title_candidate = para.text.strip()
                    break
        doc_title = self._resolve_doc_title(title_candidate, display_name)

        records: list[dict[str, Any]] = []
        hierarchy = {"chapter": "", "section": "", "subsection": ""}
        current_heading = ""
        buffer: list[str] = []

        def flush_buffer() -> None:
            nonlocal buffer
            body = "\n\n".join(buffer).strip()
            buffer = []
            if not body:
                return
            heading = current_heading or doc_title
            records.append(self._build_record(title=heading, content=body, doc_id=doc_id, file_name=display_name, doc_title=doc_title, chapter=hierarchy["chapter"], section=hierarchy["section"], subsection=hierarchy["subsection"], heading=heading, source_type="docx"))

        for child in doc.element.body.iterchildren():
            if isinstance(child, CT_P):
                para = Paragraph(child, doc)
                text = para.text.strip()
                if not text:
                    continue

                style_lower = (para.style.name if para.style and para.style.name else "").strip().lower()
                if style_lower == "title" and text == doc_title and not current_heading and not buffer:
                    continue

                level = self._docx_heading_level(para)
                if level == -1:
                    continue
                if level is not None:
                    flush_buffer()
                    hierarchy = self._update_hierarchy(hierarchy, level, text)
                    current_heading = text
                else:
                    buffer.append(text)

            elif isinstance(child, CT_Tbl):
                table = Table(child, doc)
                table_rows: list[str] = []
                for row in table.rows:
                    row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                    if row_cells:
                        table_rows.append(" | ".join(row_cells))
                if table_rows:
                    buffer.append("\n".join(table_rows))

        flush_buffer()
        return records

    def _convert_ppt_to_pptx_bytes(self, ppt_bytes: bytes) -> bytes | None:
        """Convert legacy binary `.ppt` to `.pptx` using LibreOffice if installed."""
        soffice = shutil.which("soffice") or shutil.which("libreoffice")
        if not soffice:
            return None

        with tempfile.TemporaryDirectory() as tmp_dir:
            in_path = os.path.join(tmp_dir, "input.ppt")
            with open(in_path, "wb") as f:
                f.write(ppt_bytes)
            try:
                subprocess.run([soffice, "--headless", "--convert-to", "pptx", "--outdir", tmp_dir, in_path], check=True, capture_output=True, timeout=60)
                out_path = os.path.join(tmp_dir, "input.pptx")
                if os.path.exists(out_path):
                    with open(out_path, "rb") as f:
                        return f.read()
            except Exception as err:
                logger.warning(f"LibreOffice conversion failed for .ppt: {err}")
        return None

    def _extract_ppt_with_python_pptx(self, stream: bytes, doc_id: str, display_name: str) -> list[dict[str, Any]]:
        prs = Presentation(io.BytesIO(stream))
        title_candidate = prs.core_properties.title if prs.core_properties else None
        if not title_candidate and len(prs.slides) > 0 and prs.slides[0].shapes.title:
            title_candidate = prs.slides[0].shapes.title.text.strip()
        doc_title = self._resolve_doc_title(title_candidate, display_name)

        slide_to_section: dict[int, str] = {}
        try:
            for sec in getattr(prs, "sections", []):
                sec_name = (getattr(sec, "name", "") or "").strip()
                for slide in getattr(sec, "slides", []):
                    slide_to_section[slide.slide_id] = sec_name
        except Exception:
            pass

        records: list[dict[str, Any]] = []
        hierarchy = {"chapter": "", "section": "", "subsection": ""}

        def extract_shape_lines(shape: Any, slide_idx: int) -> list[str]:
            lines: list[str] = []
            if MSO_SHAPE_TYPE is not None and shape.shape_type == MSO_SHAPE_TYPE.GROUP:
                for sub_shape in shape.shapes:
                    lines.extend(extract_shape_lines(sub_shape, slide_idx))
                return lines

            if getattr(shape, "has_text_frame", False):
                for para in shape.text_frame.paragraphs:
                    txt = para.text.strip()
                    if txt:
                        lines.append(txt)

            if getattr(shape, "has_table", False):
                for row in shape.table.rows:
                    row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                    if row_cells:
                        lines.append(" | ".join(row_cells))

            if MSO_SHAPE_TYPE is not None and shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                try:
                    ocr_text = self._ocr_image_bytes(shape.image.blob, f"slide {slide_idx}")
                    if ocr_text:
                        lines.append(ocr_text)
                except Exception:
                    pass

            return lines

        for slide_idx, slide in enumerate(prs.slides, start=1):
            slide_title = ""
            title_shape = slide.shapes.title
            if title_shape and getattr(title_shape, "has_text_frame", False):
                slide_title = re.sub(r"\s+", " ", title_shape.text_frame.text).strip()

            body_lines: list[str] = []
            for shape in slide.shapes:
                if title_shape is not None and shape == title_shape:
                    continue
                body_lines.extend(extract_shape_lines(shape, slide_idx))

            if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
                notes_text = slide.notes_slide.notes_text_frame.text.strip()
                if notes_text:
                    body_lines.append(f"Speaker Notes:\n{notes_text}")

            heading = slide_title or f"Slide {slide_idx}"
            if slide.slide_id in slide_to_section and slide_to_section[slide.slide_id]:
                sec_name = slide_to_section[slide.slide_id]
                if sec_name != hierarchy["chapter"]:
                    hierarchy = self._update_hierarchy(hierarchy, 1, sec_name)

            layout_name = (slide.slide_layout.name if slide.slide_layout else "").lower()
            inferred_level = self._infer_heading_level(heading)
            if "section header" in layout_name:
                hierarchy = self._update_hierarchy(hierarchy, 1, heading)
            elif inferred_level is not None:
                hierarchy = self._update_hierarchy(hierarchy, inferred_level, heading)
            elif slide_title:
                hierarchy = self._update_hierarchy(hierarchy, 2, heading)

            content = "\n\n".join(body_lines).strip()
            if not content and not slide_title:
                continue
            if not content:
                content = slide_title

            records.append(self._build_record(title=heading, content=content, doc_id=doc_id, file_name=display_name, doc_title=doc_title, chapter=hierarchy["chapter"], section=hierarchy["section"], subsection=hierarchy["subsection"], heading=heading, page_or_slide=f"Slide {slide_idx}", source_type="ppt"))

        return records

    def _extract_pptx_via_xml(self, stream: bytes, doc_id: str, display_name: str) -> list[dict[str, Any]]:
        """Stdlib XML fallback for `.pptx` when `python-pptx` is not installed."""
        ns_a = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
        ns_p = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
        ns_dc = "{http://purl.org/dc/elements/1.1/}"

        with zipfile.ZipFile(io.BytesIO(stream)) as zf:
            names = set(zf.namelist())
            title_candidate = None
            if "docProps/core.xml" in names:
                core_root = ET.fromstring(zf.read("docProps/core.xml"))
                title_el = core_root.find(f".//{ns_dc}title")
                if title_el is not None and title_el.text:
                    title_candidate = title_el.text.strip()

            slide_files = sorted((n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)), key=lambda p: int(re.search(r"(\d+)\.xml$", p).group(1)))

            doc_title = self._resolve_doc_title(title_candidate, display_name)
            records: list[dict[str, Any]] = []
            hierarchy = {"chapter": "", "section": "", "subsection": ""}

            for slide_idx, slide_path in enumerate(slide_files, start=1):
                root = ET.fromstring(zf.read(slide_path))
                slide_title = ""
                body_lines: list[str] = []

                for sp in root.findall(f".//{ns_p}sp"):
                    ph = sp.find(f".//{ns_p}ph")
                    ph_type = ph.attrib.get("type", "") if ph is not None else ""
                    paras = []
                    for para in sp.findall(f".//{ns_a}p"):
                        p_text = "".join(t.text or "" for t in para.findall(f".//{ns_a}t")).strip()
                        if p_text:
                            paras.append(p_text)
                    if not paras:
                        continue
                    if ph_type in ("title", "ctrTitle") and not slide_title:
                        slide_title = re.sub(r"\s+", " ", " ".join(paras)).strip()
                    else:
                        body_lines.extend(paras)

                for tbl in root.findall(f".//{ns_a}tbl"):
                    for tr in tbl.findall(f"{ns_a}tr"):
                        row_cells = []
                        for tc in tr.findall(f"{ns_a}tc"):
                            cell_txt = " ".join(t.text or "" for t in tc.findall(f".//{ns_a}t")).strip()
                            if cell_txt:
                                row_cells.append(cell_txt)
                        if row_cells:
                            body_lines.append(" | ".join(row_cells))

                notes_path = f"ppt/notesSlides/notesSlide{slide_idx}.xml"
                if notes_path in names:
                    notes_root = ET.fromstring(zf.read(notes_path))
                    notes_paras = [
                        "".join(t.text or "" for t in p.findall(f".//{ns_a}t")).strip()
                        for p in notes_root.findall(f".//{ns_a}p")
                    ]
                    notes_text = "\n".join(line for line in notes_paras if line and not line.isdigit())
                    if notes_text:
                        body_lines.append(f"Speaker Notes:\n{notes_text}")

                heading = slide_title or f"Slide {slide_idx}"
                inferred_level = self._infer_heading_level(heading)
                if inferred_level is not None:
                    hierarchy = self._update_hierarchy(hierarchy, inferred_level, heading)
                elif slide_title:
                    hierarchy = self._update_hierarchy(hierarchy, 2, heading)

                content = "\n\n".join(body_lines).strip()
                if not content and not slide_title:
                    continue
                if not content:
                    content = slide_title

                records.append(self._build_record(title=heading, content=content, doc_id=doc_id, file_name=display_name, doc_title=doc_title, chapter=hierarchy["chapter"], section=hierarchy["section"], subsection=hierarchy["subsection"], heading=heading, page_or_slide=f"Slide {slide_idx}", source_type="ppt"))

            return records

    def _extract_ppt(self, file_path: str | io.BytesIO, doc_id: str = "doc_001", file_name: str | None = None) -> list[dict[str, Any]]:
        """Extract slide- and section-structured records from `.pptx` or `.ppt` presentations."""
        stream = self._read_stream_bytes(file_path)
        display_name = os.path.basename(
            file_name or (file_path if isinstance(file_path, str) else "presentation.pptx")
        )

        if display_name.lower().endswith(".ppt") and not zipfile.is_zipfile(io.BytesIO(stream)):
            converted = self._convert_ppt_to_pptx_bytes(stream)
            if converted is None:
                logger.error(
                    f"Legacy binary .ppt file '{display_name}' requires LibreOffice ('soffice') or .pptx format."
                )
                return []
            stream = converted

        if Presentation is not None:
            return self._extract_ppt_with_python_pptx(stream, doc_id=doc_id, display_name=display_name)

        logger.warning("python-pptx is not installed; using built-in XML parser for .pptx.")
        return self._extract_pptx_via_xml(stream, doc_id=doc_id, display_name=display_name)

    def store_to_pinecone(self, index_name: str | None = None, **_unused: Any):
        """Process extracted TOC records and store chunked embeddings into Pinecone Cloud."""
        extracted_records = self.extract_all()
        if not extracted_records:
            logger.warning("No data extracted from files.")
            return None

        presigned_url_cache: dict[str, str] = {}
        documents: list[Document] = []
        course_catalog_map: dict[str, dict[str, Any]] = {}
        base_s3_prefix = S3_DATA.S3_DIRECTORY.strip("/")

        for record in extracted_records:
            text_content = (record.get("content") or "").strip()
            if not text_content:
                continue

            meta = dict(record.get("metadata") or {})
            doc_id = str(meta.get("document_id", ""))
            file_name = str(meta.get("file_name", ""))
            s3_key = self._s3_keys.get(doc_id, f"{S3_DATA.S3_DIRECTORY}{file_name}")

            # Infer course_slug from S3 subfolder (e.g. training_data/<course_slug>/<file>) or fallback to doc_title
            rel_key = s3_key[len(base_s3_prefix):].lstrip("/") if base_s3_prefix and s3_key.startswith(base_s3_prefix) else s3_key
            key_parts = [p for p in rel_key.split("/") if p]
            if self.course_name:
                resolved_course_name = self.course_name
                resolved_course_slug = re.sub(r"[^a-z0-9]+", "_", resolved_course_name.lower()).strip("_") or "general_course"
            elif len(key_parts) >= 2:
                resolved_course_slug = re.sub(r"[^a-z0-9]+", "_", key_parts[0].lower()).strip("_") or "general_course"
                resolved_course_name = key_parts[0].replace("_", " ").replace("-", " ").strip().title()
            else:
                resolved_course_name = str(meta.get("document_title") or self._clean_title_from_filename(file_name)).strip()
                resolved_course_slug = re.sub(r"[^a-z0-9]+", "_", resolved_course_name.lower()).strip("_") or "general_course"

            if self.directory_path.startswith("s3://"):
                if doc_id not in presigned_url_cache:
                    try:
                        presigned_url_cache[doc_id] = S3_DATA.s3_client.generate_presigned_url("get_object", Params={"Bucket": S3_DATA.BUCKET_NAME, "Key": s3_key}, ExpiresIn=604800)
                    except Exception as e:
                        logger.error(f"Failed to generate pre-signed URL for {file_name}: {e}")
                        presigned_url_cache[doc_id] = ""
                presigned_url = presigned_url_cache[doc_id]
            else:
                presigned_url = ""

            chroma_meta = {
                "title": str(record.get("title") or meta.get("heading") or ""),
                "document_id": doc_id,
                "file_name": file_name,
                "document_title": str(meta.get("document_title", "")),
                "course_name": resolved_course_name,
                "course_slug": resolved_course_slug,
                "chapter": str(meta.get("chapter", "")),
                "section": str(meta.get("section", "")),
                "subsection": str(meta.get("subsection", "")),
                "heading": str(meta.get("heading", "")),
                "source_type": str(meta.get("source_type", "")),
                "source": file_name,
                "source_url": presigned_url,
                "s3_key": s3_key,
                "document_name": str(meta.get("document_title") or file_name),
            }
            if "page_or_slide" in meta and meta["page_or_slide"] is not None:
                chroma_meta["page_or_slide"] = str(meta["page_or_slide"])

            entry = course_catalog_map.setdefault(
                resolved_course_slug,
                {"course_slug": resolved_course_slug, "course_name": resolved_course_name, "chapters": [], "documents": []},
            )
            doc_t = chroma_meta["document_title"]
            if doc_t and doc_t not in entry["documents"]:
                entry["documents"].append(doc_t)
            chap = chroma_meta["chapter"] or chroma_meta["heading"]
            if chap and chap not in entry["chapters"]:
                entry["chapters"].append(chap)

            documents.append(Document(page_content=text_content, metadata=chroma_meta))

        self.last_course_summaries = list(course_catalog_map.values())

        if not documents:
            logger.warning("No non-empty documents prepared for chunking.")
            return None

        text_splitter = RecursiveCharacterTextSplitter(chunk_size=2500, chunk_overlap=250)
        chunks = text_splitter.split_documents(documents)
        logger.info(f"Created {len(chunks)} text chunks.")

        if not chunks:
            logger.warning("No text chunks produced after splitting.")
            return None

        client = get_vector_client(index_name=index_name)
        collection_name = CONSTANT.VECTOR_COLLECTION
        collection = client.get_or_create_collection(name=collection_name)

        # Replace only chunks belonging to the re-extracted S3 keys so other courses stay intact
        for key_val in sorted({c.metadata.get("s3_key", "") for c in chunks if c.metadata.get("s3_key")}):
            try:
                collection.delete(where={"s3_key": key_val})
            except Exception as del_exc:
                logger.debug(f"Selective delete skipped for '{key_val}': {del_exc}")

        logger.info(
            f"Using Pinecone Namespace: '{collection_name}' (Existing Count: {collection.count()})"
        )

        ids = [str(uuid.uuid4()) for _ in chunks]
        texts = [chunk.page_content for chunk in chunks]
        metadatas = [chunk.metadata for chunk in chunks]

        if getattr(collection, "uses_integrated_embed", False):
            logger.info("Using Pinecone integrated document embeddings; upserting chunks directly...")
            embedding_vectors = None
        else:
            embeddings = get_embeddings("all-MiniLM-L6-v2")
            logger.info("Generating embeddings for chunks...")
            embedding_vectors = embeddings.embed_documents(texts)

        collection.add(ids=ids, documents=texts, metadatas=metadatas, embeddings=embedding_vectors)
        logger.info(f"ids: {len(ids)} | documents: {len(texts)} | metadatas: {len(metadatas)}")
        logger.info(
            f"Successfully embedded and stored {len(chunks)} chunks into Pinecone Cloud namespace '{collection_name}'!"
        )
        return collection

    # Backward-compatible alias
    store_to_chroma = store_to_pinecone


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    bucket_name = S3_DATA.BUCKET_NAME
    s3_directory = S3_DATA.S3_DIRECTORY.strip("/")
    s3_folder_path = f"s3://{bucket_name}/{s3_directory}/"
    extractor = PDFExtractor(s3_folder_path)
    extractor.store_to_pinecone()