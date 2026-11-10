"""
app/services/ingestion/document_extractor.py – Document text extractor.

Integrates with existing document_parser to support:
- PDF (PyMuPDF) with page numbers preserved
- DOCX (python-docx) with paragraphs & tables
- TXT & Markdown with robust UTF-8 and chardet fallback
"""

from __future__ import annotations

import io
import logging
from typing import BinaryIO, Optional

from app.services.document_parser import (
    ExtractionResult,
    ExtractionStatus,
    extract_document,
    extract_docx,
    extract_pdf,
    extract_text_file,
    validate_file_type,
)

logger = logging.getLogger(__name__)


def extract_document_content(
    file_bytes_or_stream: bytes | BinaryIO,
    filename: str,
    mime_type: Optional[str] = None,
) -> ExtractionResult:
    """
    Extract text content and metadata from an uploaded file.
    Accepts bytes or binary file-like object.
    Preserves page boundaries ([Page N]) and section structure.
    """
    if isinstance(file_bytes_or_stream, bytes):
        file_obj = io.BytesIO(file_bytes_or_stream)
    else:
        file_obj = file_bytes_or_stream

    result = extract_document(file_obj, filename, mime_type)
    logger.debug(
        "Extracted '%s': status=%s chars=%d pages=%d",
        filename,
        result.status.value,
        result.char_count,
        result.page_count,
    )
    return result
