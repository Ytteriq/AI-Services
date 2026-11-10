"""
tests/test_storage_keys.py – Tests for Cloudflare R2 object key generation and validation.
"""

import uuid
import pytest

from app.services.storage_keys import (
    ALLOWED_EXTENSIONS,
    assert_key_belongs_to_tenant,
    get_extracted_markdown_key,
    get_original_document_key,
    get_page_markdown_key,
    get_page_metadata_key,
    get_source_prefix,
    get_tenant_prefix,
    sanitize_extension,
    validate_uuid,
)


def test_validate_uuid_success():
    raw = "214b1fe7-826f-42f4-aec9-5cb1be7c6499"
    assert validate_uuid(raw) == raw
    assert validate_uuid(uuid.UUID(raw)) == raw
    assert validate_uuid(raw.upper()) == raw  # normalized to lowercase


def test_validate_uuid_failure():
    with pytest.raises(ValueError, match="Invalid UUID"):
        validate_uuid("not-a-valid-uuid")

    with pytest.raises(ValueError, match="Invalid UUID"):
        validate_uuid("../../../traversal")


def test_sanitize_extension_allowlist():
    for ext in ("pdf", "docx", "txt", "md", "markdown"):
        assert sanitize_extension(ext) == ext
        assert sanitize_extension(f".{ext}") == ext
        assert sanitize_extension(f".{ext.upper()}") == ext


def test_sanitize_extension_rejects_unsupported():
    for bad_ext in ("exe", "sh", "php", "py", "html", "js", "bin"):
        with pytest.raises(ValueError, match="Unsupported file extension"):
            sanitize_extension(bad_ext)


def test_get_original_document_key():
    tid = uuid.uuid4()
    sid = uuid.uuid4()
    key = get_original_document_key(tid, sid, "pdf")
    assert key == f"tenants/{tid}/{sid}/original.pdf"

    # Leading dot and uppercase
    key_docx = get_original_document_key(str(tid), str(sid), ".DOCX")
    assert key_docx == f"tenants/{tid}/{sid}/original.docx"


def test_get_extracted_markdown_key():
    tid = uuid.uuid4()
    sid = uuid.uuid4()
    key = get_extracted_markdown_key(tid, sid)
    assert key == f"tenants/{tid}/{sid}/extracted.md"


def test_get_page_markdown_and_metadata_keys():
    tid = uuid.uuid4()
    sid = uuid.uuid4()
    pid = uuid.uuid4()

    md_key = get_page_markdown_key(tid, sid, pid)
    assert md_key == f"tenants/{tid}/{sid}/pages/{pid}.md"

    json_key = get_page_metadata_key(tid, sid, pid)
    assert json_key == f"tenants/{tid}/{sid}/pages/{pid}.json"


def test_get_prefixes():
    tid = uuid.uuid4()
    sid = uuid.uuid4()

    assert get_source_prefix(tid, sid) == f"tenants/{tid}/{sid}/"
    assert get_tenant_prefix(tid) == f"tenants/{tid}/"


def test_assert_key_belongs_to_tenant():
    tid_a = uuid.uuid4()
    tid_b = uuid.uuid4()
    sid = uuid.uuid4()

    valid_key = f"tenants/{tid_a}/{sid}/original.pdf"
    # Should not raise
    assert_key_belongs_to_tenant(valid_key, tid_a)

    # Cross-tenant mismatch must raise PermissionError
    with pytest.raises(PermissionError, match="Tenant boundary violation"):
        assert_key_belongs_to_tenant(valid_key, tid_b)

    # Arbitrary / rogue key must raise PermissionError
    with pytest.raises(PermissionError, match="Tenant boundary violation"):
        assert_key_belongs_to_tenant("public/files/document.pdf", tid_a)
