"""tests/test_document_parser.py – Document extraction tests."""

import io
import pytest

from app.services.document_parser import (
    ExtractionStatus,
    extract_document,
    extract_text_file,
    extract_docx,
    extract_pdf,
)


# ------------------------------------------------------------------ #
# TXT / Markdown extraction
# ------------------------------------------------------------------ #

def test_extract_txt_success():
    content = "Hello, this is a test document.\nSecond line."
    file_obj = io.BytesIO(content.encode("utf-8"))
    result = extract_text_file(file_obj)
    assert result.status == ExtractionStatus.SUCCESS
    assert "Hello" in result.text
    assert result.char_count > 0


def test_extract_empty_txt():
    file_obj = io.BytesIO(b"")
    result = extract_text_file(file_obj)
    assert result.status == ExtractionStatus.EMPTY


def test_extract_utf8_txt():
    content = "Hello\nCafé\nNaïve\n"
    file_obj = io.BytesIO(content.encode("utf-8"))
    result = extract_text_file(file_obj)
    assert result.status == ExtractionStatus.SUCCESS
    assert "Café" in result.text


def test_extract_latin1_txt():
    """Non-UTF-8 files should still be decoded with chardet fallback."""
    content = "Hello caf\xe9"  # latin-1 encoding
    file_obj = io.BytesIO(content.encode("latin-1"))
    result = extract_text_file(file_obj)
    assert result.status == ExtractionStatus.SUCCESS
    assert len(result.text) > 0


def test_extract_markdown_via_dispatch():
    content = "# Title\n\nThis is **markdown**."
    file_obj = io.BytesIO(content.encode("utf-8"))
    result = extract_document(file_obj, "readme.md")
    assert result.status == ExtractionStatus.SUCCESS
    assert "Title" in result.text


# ------------------------------------------------------------------ #
# PDF extraction
# ------------------------------------------------------------------ #

def test_extract_corrupted_pdf():
    """Non-PDF binary data should return CORRUPTED status."""
    file_obj = io.BytesIO(b"Not a PDF file at all")
    result = extract_pdf(file_obj)
    assert result.status in (ExtractionStatus.CORRUPTED, ExtractionStatus.EMPTY)


def test_extract_empty_pdf_bytes():
    """Empty bytes should return EMPTY status."""
    file_obj = io.BytesIO(b"")
    result = extract_pdf(file_obj)
    assert result.status == ExtractionStatus.EMPTY


def test_extract_pdf_dispatch_by_extension():
    """extract_document should dispatch to PDF extractor for .pdf extension."""
    file_obj = io.BytesIO(b"Not a real PDF")
    result = extract_document(file_obj, "doc.pdf")
    # Should not succeed on garbage data
    assert result.status in (ExtractionStatus.CORRUPTED, ExtractionStatus.EMPTY, ExtractionStatus.ERROR)


# ------------------------------------------------------------------ #
# DOCX extraction
# ------------------------------------------------------------------ #

def test_extract_corrupted_docx():
    """Random bytes labeled as .docx should return CORRUPTED."""
    file_obj = io.BytesIO(b"definitely not a docx file")
    result = extract_docx(file_obj)
    assert result.status == ExtractionStatus.CORRUPTED


def test_extract_docx_dispatch():
    """extract_document should dispatch to DOCX extractor for .docx extension."""
    file_obj = io.BytesIO(b"not a docx")
    result = extract_document(file_obj, "document.docx")
    assert result.status in (ExtractionStatus.CORRUPTED, ExtractionStatus.ERROR)


# ------------------------------------------------------------------ #
# Unsupported type
# ------------------------------------------------------------------ #

def test_extract_unsupported_extension():
    file_obj = io.BytesIO(b"binary data")
    result = extract_document(file_obj, "archive.zip")
    assert result.status == ExtractionStatus.UNSUPPORTED


# ------------------------------------------------------------------ #
# Content hash
# ------------------------------------------------------------------ #

def test_content_hash_is_consistent():
    content = "Repeatable content for hashing."
    f1 = io.BytesIO(content.encode())
    f2 = io.BytesIO(content.encode())
    r1 = extract_text_file(f1)
    r2 = extract_text_file(f2)
    assert r1.content_hash == r2.content_hash


def test_different_content_different_hash():
    r1 = extract_text_file(io.BytesIO(b"Content A"))
    r2 = extract_text_file(io.BytesIO(b"Content B"))
    assert r1.content_hash != r2.content_hash
