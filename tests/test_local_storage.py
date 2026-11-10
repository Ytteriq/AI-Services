"""tests/test_local_storage.py – Filesystem storage service tests."""

import io
import uuid
import pytest
from pathlib import Path
from unittest.mock import patch

from app.services.local_storage import (
    PathTraversalError,
    StorageError,
    calculate_sha256,
    create_source_directory,
    delete_source_directory,
    get_source_directory,
    get_tenant_directory,
    save_extracted_text,
    save_json_metadata,
    save_markdown,
    save_uploaded_file,
    read_authorized_file,
)


@pytest.fixture
def storage_root(tmp_path: Path):
    """Patch STORAGE_ROOT to tmp_path/tenants."""
    storage = tmp_path / "tenants"
    storage.mkdir(parents=True)
    with patch("app.services.local_storage._get_storage_root", return_value=storage):
        yield storage


TENANT_ID = str(uuid.uuid4())
SOURCE_ID = str(uuid.uuid4())


def test_create_tenant_directory(storage_root):
    d = get_tenant_directory(TENANT_ID)
    assert d.exists()
    assert d.is_dir()


def test_create_source_directory(storage_root):
    src_dir = create_source_directory(TENANT_ID, SOURCE_ID)
    assert (src_dir / "original").exists()
    assert (src_dir / "extracted").exists()
    assert (src_dir / "pages").exists()


def test_calculate_sha256():
    data = b"hello world"
    h = calculate_sha256(data)
    assert len(h) == 64  # SHA-256 hex is 64 chars
    assert h == "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9"


def test_save_uploaded_file(storage_root):
    content = b"PDF content here"
    file_obj = io.BytesIO(content)
    rel_path, sha, size = save_uploaded_file(TENANT_ID, SOURCE_ID, file_obj, "pdf")
    assert rel_path.endswith(".pdf")
    assert size == len(content)
    assert len(sha) == 64


def test_save_uploaded_file_size_limit(storage_root):
    content = b"X" * 1000
    file_obj = io.BytesIO(content)
    with pytest.raises(StorageError, match="exceeds"):
        save_uploaded_file(TENANT_ID, SOURCE_ID, file_obj, "txt", max_size_bytes=500)


def test_save_extracted_text(storage_root):
    create_source_directory(TENANT_ID, SOURCE_ID)
    rel = save_extracted_text(TENANT_ID, SOURCE_ID, "Hello, World!")
    assert rel.endswith("content.txt")


def test_save_json_metadata(storage_root):
    create_source_directory(TENANT_ID, SOURCE_ID)
    meta = {"key": "value", "num": 42}
    rel = save_json_metadata(TENANT_ID, SOURCE_ID, meta)
    assert rel.endswith("metadata.json")


def test_save_markdown(storage_root):
    page_id = str(uuid.uuid4())
    create_source_directory(TENANT_ID, SOURCE_ID)
    rel = save_markdown(TENANT_ID, SOURCE_ID, page_id, "# Hello")
    assert rel.endswith(f"{page_id}.md")


def test_delete_source_directory(storage_root):
    create_source_directory(TENANT_ID, SOURCE_ID)
    delete_source_directory(TENANT_ID, SOURCE_ID)
    src_dir = get_source_directory(TENANT_ID, SOURCE_ID)
    assert not src_dir.exists()


def test_delete_nonexistent_does_not_raise(storage_root):
    """Deleting a non-existent directory should not raise."""
    delete_source_directory(TENANT_ID, str(uuid.uuid4()))


def test_read_authorized_file(storage_root):
    create_source_directory(TENANT_ID, SOURCE_ID)
    content = b"secret doc content"
    file_obj = io.BytesIO(content)
    rel_path, _, _ = save_uploaded_file(TENANT_ID, SOURCE_ID, file_obj, "txt")
    data = read_authorized_file(TENANT_ID, rel_path)
    assert data == content


def test_path_traversal_rejected_for_invalid_uuid(storage_root):
    with pytest.raises(ValueError, match="Invalid UUID"):
        get_tenant_directory("../../etc/passwd")


def test_tenant_isolation_in_storage(storage_root):
    """Tenant A cannot read Tenant B's files using read_authorized_file."""
    tenant_a = str(uuid.uuid4())
    tenant_b = str(uuid.uuid4())
    source_b = str(uuid.uuid4())
    create_source_directory(tenant_b, source_b)
    content = b"tenant B secret"
    file_obj = io.BytesIO(content)
    rel_b, _, _ = save_uploaded_file(tenant_b, source_b, file_obj, "txt")

    # Tenant A trying to read tenant B's relative path must fail
    with pytest.raises((StorageError, Exception)):
        # rel_b starts with tenant_b UUID, so read from tenant_a context should fail
        read_authorized_file(tenant_a, rel_b)
