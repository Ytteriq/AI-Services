"""
app/services/document_parser.py – Extract text from PDF, DOCX, TXT, and Markdown files.

Supported formats:
  PDF  – PyMuPDF (fitz)
  DOCX – python-docx
  TXT  – UTF-8 (with chardet fallback)
  MD   – UTF-8

Scanned / image-only PDFs are detected but OCR is not performed.
"""

from __future__ import annotations

import io
import logging
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import BinaryIO, Optional

import chardet

logger = logging.getLogger(__name__)

PARSER_VERSION = "1.0.0"

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".markdown"}
SUPPORTED_MIME_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/plain",
    "text/markdown",
    "text/x-markdown",
}


class ExtractionStatus(str, Enum):
    SUCCESS = "success"
    EMPTY = "empty"
    SCANNED_PDF = "scanned_pdf"
    CORRUPTED = "corrupted"
    UNSUPPORTED = "unsupported"
    PASSWORD_PROTECTED = "password_protected"
    ERROR = "error"


@dataclass
class ExtractionResult:
    status: ExtractionStatus
    text: str = ""
    page_count: int = 0
    char_count: int = 0
    content_hash: str = ""
    parser: str = ""
    parser_version: str = PARSER_VERSION
    error_message: Optional[str] = None
    warnings: list[str] = field(default_factory=list)
    extraction_time_s: float = 0.0


def detect_content_type(data: bytes, filename: str) -> str:
    """
    Detect the actual content type from file magic bytes + extension.
    Returns a MIME type string.
    """
    ext = Path(filename).suffix.lower()

    # PDF magic: %PDF
    if data[:4] == b"%PDF":
        return "application/pdf"

    # DOCX magic: PK (ZIP-based)
    if data[:2] == b"PK" and ext == ".docx":
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    # Markdown
    if ext in {".md", ".markdown"}:
        return "text/markdown"

    if ext == ".txt":
        return "text/plain"

    return "application/octet-stream"


def validate_file_type(data: bytes, filename: str) -> str:
    """
    Validate the uploaded file is a supported type based on content.
    Returns the detected MIME type or raises ValueError.
    """
    mime = detect_content_type(data, filename)
    if mime not in SUPPORTED_MIME_TYPES:
        ext = Path(filename).suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            raise ValueError(
                f"Unsupported file type. Extension '{ext}' is not allowed. "
                f"Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
            )
    return mime


def extract_pdf(file_obj: BinaryIO) -> ExtractionResult:
    """Extract text from a PDF using PyMuPDF."""
    import fitz  # PyMuPDF

    start = time.monotonic()
    file_obj.seek(0)
    data = file_obj.read()

    if not data:
        return ExtractionResult(
            status=ExtractionStatus.EMPTY,
            parser="pymupdf",
            error_message="PDF file is empty.",
        )

    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        return ExtractionResult(
            status=ExtractionStatus.CORRUPTED,
            parser="pymupdf",
            error_message=f"Could not open PDF: {exc}",
        )

    # Password protected check
    if doc.is_encrypted:
        doc.close()
        return ExtractionResult(
            status=ExtractionStatus.PASSWORD_PROTECTED,
            parser="pymupdf",
            error_message="PDF is password-protected. Cannot extract text.",
        )

    page_count = doc.page_count
    texts: list[str] = []
    image_only_pages = 0

    for page_num in range(page_count):
        page = doc.load_page(page_num)
        page_text = page.get_text("text")
        if page_text.strip():
            texts.append(f"[Page {page_num + 1}]\n{page_text}")
        else:
            image_only_pages += 1

    doc.close()

    full_text = "\n\n".join(texts)
    char_count = len(full_text)

    # If ALL pages have no text, flag as scanned
    if page_count > 0 and image_only_pages == page_count:
        return ExtractionResult(
            status=ExtractionStatus.SCANNED_PDF,
            page_count=page_count,
            parser="pymupdf",
            error_message=(
                "PDF appears to be a scanned document. "
                "No extractable text was found. OCR is not supported in this version."
            ),
        )

    if char_count == 0:
        return ExtractionResult(
            status=ExtractionStatus.EMPTY,
            page_count=page_count,
            parser="pymupdf",
            error_message="PDF contains no extractable text.",
        )

    warnings = []
    if image_only_pages > 0:
        warnings.append(
            f"{image_only_pages} of {page_count} pages appear to be image-only and were skipped."
        )

    import hashlib
    content_hash = hashlib.sha256(full_text.encode("utf-8")).hexdigest()

    return ExtractionResult(
        status=ExtractionStatus.SUCCESS,
        text=full_text,
        page_count=page_count,
        char_count=char_count,
        content_hash=content_hash,
        parser="pymupdf",
        warnings=warnings,
        extraction_time_s=time.monotonic() - start,
    )


def extract_docx(file_obj: BinaryIO) -> ExtractionResult:
    """Extract text from a DOCX file using python-docx."""
    from docx import Document
    from docx.opc.exceptions import PackageNotFoundError

    start = time.monotonic()
    file_obj.seek(0)

    try:
        doc = Document(file_obj)
    except PackageNotFoundError as exc:
        return ExtractionResult(
            status=ExtractionStatus.CORRUPTED,
            parser="python-docx",
            error_message=f"Could not open DOCX: {exc}",
        )
    except Exception as exc:
        return ExtractionResult(
            status=ExtractionStatus.CORRUPTED,
            parser="python-docx",
            error_message=f"Unexpected error opening DOCX: {exc}",
        )

    parts: list[str] = []

    # Extract paragraphs
    for para in doc.paragraphs:
        text = para.text.strip()
        if text:
            parts.append(text)

    # Extract tables
    for table in doc.tables:
        for row in table.rows:
            row_texts = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if row_texts:
                parts.append(" | ".join(row_texts))

    full_text = "\n\n".join(parts)
    char_count = len(full_text)

    if char_count == 0:
        return ExtractionResult(
            status=ExtractionStatus.EMPTY,
            parser="python-docx",
            error_message="DOCX contains no extractable text.",
        )

    import hashlib
    content_hash = hashlib.sha256(full_text.encode("utf-8")).hexdigest()

    return ExtractionResult(
        status=ExtractionStatus.SUCCESS,
        text=full_text,
        page_count=0,  # DOCX doesn't expose page count without rendering
        char_count=char_count,
        content_hash=content_hash,
        parser="python-docx",
        extraction_time_s=time.monotonic() - start,
    )


def extract_text_file(file_obj: BinaryIO) -> ExtractionResult:
    """Extract text from a plain TXT or Markdown file with encoding detection."""
    import hashlib

    start = time.monotonic()
    file_obj.seek(0)
    raw = file_obj.read()

    if not raw:
        return ExtractionResult(
            status=ExtractionStatus.EMPTY,
            parser="native",
            error_message="Text file is empty.",
        )

    # Try UTF-8 first
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        # Fall back to chardet detection
        detected = chardet.detect(raw)
        encoding = detected.get("encoding") or "latin-1"
        try:
            text = raw.decode(encoding, errors="replace")
        except Exception as exc:
            return ExtractionResult(
                status=ExtractionStatus.ERROR,
                parser="native",
                error_message=f"Could not decode text file: {exc}",
            )

    char_count = len(text)
    content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()

    return ExtractionResult(
        status=ExtractionStatus.SUCCESS,
        text=text,
        page_count=1,
        char_count=char_count,
        content_hash=content_hash,
        parser="native",
        extraction_time_s=time.monotonic() - start,
    )


def extract_document(
    file_obj: BinaryIO,
    filename: str,
    mime_type: Optional[str] = None,
) -> ExtractionResult:
    """
    Dispatch to the correct extractor based on MIME type or filename extension.
    """
    ext = Path(filename).suffix.lower()

    if mime_type is None:
        file_obj.seek(0)
        header = file_obj.read(8)
        file_obj.seek(0)
        mime_type = detect_content_type(header, filename)

    try:
        if mime_type == "application/pdf" or ext == ".pdf":
            return extract_pdf(file_obj)

        if (
            mime_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            or ext == ".docx"
        ):
            return extract_docx(file_obj)

        if mime_type in ("text/plain", "text/markdown", "text/x-markdown") or ext in {
            ".txt",
            ".md",
            ".markdown",
        }:
            return extract_text_file(file_obj)

        return ExtractionResult(
            status=ExtractionStatus.UNSUPPORTED,
            parser="none",
            error_message=f"Unsupported file type: {mime_type} / {ext}",
        )

    except Exception as exc:
        logger.exception("Unexpected error extracting document '%s': %s", filename, exc)
        return ExtractionResult(
            status=ExtractionStatus.ERROR,
            parser="unknown",
            error_message="An unexpected error occurred during extraction.",
        )
