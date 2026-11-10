"""
app/services/local_storage.py – Tenant-specific filesystem storage service.

Directory layout:
  {STORAGE_ROOT}/{tenant_uuid}/sources/{source_uuid}/
      original/original.{ext}
      extracted/content.txt
      extracted/metadata.json
      pages/{page_uuid}.md
      pages/{page_uuid}.json

Security:
  - All paths are resolved against STORAGE_ROOT and checked to stay within it.
  - UUIDs are validated before use.
  - No user-supplied filenames are used as directory names.
  - Never exposes absolute paths in return values; returns relative paths only.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import BinaryIO, Optional

from app.config import get_settings

logger = logging.getLogger(__name__)


class StorageError(Exception):
    """Raised when a storage operation fails."""


class PathTraversalError(StorageError):
    """Raised when a resolved path would escape STORAGE_ROOT."""


def _get_storage_root() -> Path:
    settings = get_settings()
    root = Path(settings.STORAGE_ROOT).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _safe_resolve(base: Path, *parts: str) -> Path:
    """
    Resolve parts relative to base and assert the result stays within base.
    Raises PathTraversalError if the resolved path escapes base.
    """
    candidate = base.joinpath(*parts).resolve()
    # Ensure the resolved path starts with the base (prevents traversal)
    try:
        candidate.relative_to(base)
    except ValueError:
        raise PathTraversalError(
            f"Path traversal detected: '{candidate}' is outside base '{base}'"
        )
    return candidate


def _validate_uuid(value: str | uuid.UUID, name: str = "id") -> str:
    """Return the canonical UUID string, raising ValueError on invalid input."""
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, AttributeError):
        raise ValueError(f"Invalid UUID for {name}: {value!r}")


# ------------------------------------------------------------------ #
# Directory helpers
# ------------------------------------------------------------------ #

def get_tenant_directory(tenant_id: str | uuid.UUID) -> Path:
    """Return (and create) the top-level directory for a tenant."""
    tid = _validate_uuid(tenant_id, "tenant_id")
    root = _get_storage_root()
    tenant_dir = _safe_resolve(root, tid)
    tenant_dir.mkdir(parents=True, exist_ok=True)
    return tenant_dir


def get_source_directory(tenant_id: str | uuid.UUID, source_id: str | uuid.UUID) -> Path:
    """Return the source subdirectory path (not created)."""
    tid = _validate_uuid(tenant_id, "tenant_id")
    sid = _validate_uuid(source_id, "source_id")
    root = _get_storage_root()
    return _safe_resolve(root, tid, "sources", sid)


def create_source_directory(
    tenant_id: str | uuid.UUID,
    source_id: str | uuid.UUID,
) -> Path:
    """Create and return the source directory tree."""
    source_dir = get_source_directory(tenant_id, source_id)
    (source_dir / "original").mkdir(parents=True, exist_ok=True)
    (source_dir / "extracted").mkdir(parents=True, exist_ok=True)
    (source_dir / "pages").mkdir(parents=True, exist_ok=True)
    logger.debug("Created source directory: %s", source_dir)
    return source_dir


def _relative(path: Path) -> str:
    """Convert an absolute path to a relative path from STORAGE_ROOT."""
    root = _get_storage_root()
    return str(path.relative_to(root))


# ------------------------------------------------------------------ #
# File operations
# ------------------------------------------------------------------ #

def calculate_sha256(data: bytes) -> str:
    """Return the SHA-256 hex digest of data."""
    return hashlib.sha256(data).hexdigest()


def calculate_sha256_stream(file_obj: BinaryIO, chunk_size: int = 65536) -> tuple[str, int]:
    """
    Stream-hash a file object without loading it entirely into memory.
    Returns (hex_digest, total_bytes_read).
    """
    h = hashlib.sha256()
    total = 0
    file_obj.seek(0)
    while True:
        chunk = file_obj.read(chunk_size)
        if not chunk:
            break
        h.update(chunk)
        total += len(chunk)
    file_obj.seek(0)
    return h.hexdigest(), total


def save_uploaded_file(
    tenant_id: str | uuid.UUID,
    source_id: str | uuid.UUID,
    file_obj: BinaryIO,
    extension: str,
    max_size_bytes: Optional[int] = None,
) -> tuple[str, str, int]:
    """
    Save an uploaded binary file atomically to the original/ subdirectory.

    Args:
        tenant_id: Tenant UUID.
        source_id: Source UUID.
        file_obj: File-like object (readable, positioned at start).
        extension: File extension WITHOUT leading dot, e.g. 'pdf'.
        max_size_bytes: Reject the file if it exceeds this size.

    Returns:
        (relative_path, sha256_hex, file_size_bytes)

    Raises:
        StorageError: On size violation or write failure.
    """
    source_dir = create_source_directory(tenant_id, source_id)
    original_dir = source_dir / "original"
    safe_ext = extension.lower().lstrip(".")
    dest_filename = f"original.{safe_ext}"
    dest_path = _safe_resolve(original_dir, dest_filename)

    # Write atomically via temp file in the same directory
    h = hashlib.sha256()
    total_bytes = 0
    tmp_path = None

    try:
        fd, tmp_path_str = tempfile.mkstemp(dir=original_dir, suffix=".tmp")
        tmp_path = Path(tmp_path_str)
        with os.fdopen(fd, "wb") as tmp_f:
            file_obj.seek(0)
            while True:
                chunk = file_obj.read(65536)
                if not chunk:
                    break
                if max_size_bytes is not None and (total_bytes + len(chunk)) > max_size_bytes:
                    raise StorageError(
                        f"Upload exceeds maximum allowed size of {max_size_bytes} bytes."
                    )
                tmp_f.write(chunk)
                h.update(chunk)
                total_bytes += len(chunk)

        # Atomic replace
        tmp_path.replace(dest_path)
        tmp_path = None  # successfully moved

    except StorageError:
        raise
    except Exception as exc:
        raise StorageError(f"Failed to save uploaded file: {exc}") from exc
    finally:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)

    rel_path = _relative(dest_path)
    logger.debug("Saved uploaded file: %s (%d bytes)", rel_path, total_bytes)
    return rel_path, h.hexdigest(), total_bytes


def save_extracted_text(
    tenant_id: str | uuid.UUID,
    source_id: str | uuid.UUID,
    text: str,
) -> str:
    """
    Save extracted plaintext content to extracted/content.txt.
    Returns the relative path.
    """
    source_dir = get_source_directory(tenant_id, source_id)
    extracted_dir = _safe_resolve(source_dir, "extracted")
    extracted_dir.mkdir(parents=True, exist_ok=True)
    dest_path = _safe_resolve(extracted_dir, "content.txt")

    _write_text_atomic(dest_path, text)
    return _relative(dest_path)


def save_json_metadata(
    tenant_id: str | uuid.UUID,
    source_id: str | uuid.UUID,
    metadata: dict,
    filename: str = "metadata.json",
) -> str:
    """
    Save metadata dict as JSON to extracted/{filename}.
    Returns the relative path.
    """
    source_dir = get_source_directory(tenant_id, source_id)
    extracted_dir = _safe_resolve(source_dir, "extracted")
    extracted_dir.mkdir(parents=True, exist_ok=True)
    # validate filename to prevent traversal
    safe_name = Path(filename).name
    dest_path = _safe_resolve(extracted_dir, safe_name)

    _write_text_atomic(dest_path, json.dumps(metadata, indent=2, default=str))
    return _relative(dest_path)


def save_markdown(
    tenant_id: str | uuid.UUID,
    source_id: str | uuid.UUID,
    page_id: str | uuid.UUID,
    markdown: str,
) -> str:
    """
    Save a page's Markdown content to pages/{page_uuid}.md.
    Returns the relative path.
    """
    pid = _validate_uuid(page_id, "page_id")
    source_dir = get_source_directory(tenant_id, source_id)
    pages_dir = _safe_resolve(source_dir, "pages")
    pages_dir.mkdir(parents=True, exist_ok=True)
    dest_path = _safe_resolve(pages_dir, f"{pid}.md")

    _write_text_atomic(dest_path, markdown)
    return _relative(dest_path)


def save_page_metadata(
    tenant_id: str | uuid.UUID,
    source_id: str | uuid.UUID,
    page_id: str | uuid.UUID,
    metadata: dict,
) -> str:
    """
    Save page metadata JSON to pages/{page_uuid}.json.
    Returns the relative path.
    """
    pid = _validate_uuid(page_id, "page_id")
    source_dir = get_source_directory(tenant_id, source_id)
    pages_dir = _safe_resolve(source_dir, "pages")
    pages_dir.mkdir(parents=True, exist_ok=True)
    dest_path = _safe_resolve(pages_dir, f"{pid}.json")

    _write_text_atomic(dest_path, json.dumps(metadata, indent=2, default=str))
    return _relative(dest_path)


def delete_source_directory(
    tenant_id: str | uuid.UUID,
    source_id: str | uuid.UUID,
) -> None:
    """
    Safely remove a source directory and all its contents.
    The path is verified to stay within STORAGE_ROOT before deletion.
    """
    source_dir = get_source_directory(tenant_id, source_id)
    if source_dir.exists():
        try:
            shutil.rmtree(source_dir)
            logger.info("Deleted source directory: %s", source_dir)
        except Exception as exc:
            raise StorageError(f"Failed to delete source directory: {exc}") from exc
    else:
        logger.warning("Source directory not found during deletion: %s", source_dir)


def read_authorized_file(
    tenant_id: str | uuid.UUID,
    relative_path: str,
) -> bytes:
    """
    Read a file identified by its relative path, verifying it belongs to the tenant.
    Raises StorageError on path violation or read failure.
    """
    tid = _validate_uuid(tenant_id, "tenant_id")
    root = _get_storage_root()
    tenant_root = _safe_resolve(root, tid)

    # All paths are stored relative to STORAGE_ROOT (starting with tenant_id).
    # Validate that resolving relative_path against root stays strictly within tenant_root.
    abs_path = _safe_resolve(root, relative_path)
    try:
        abs_path.relative_to(tenant_root)
    except ValueError:
        raise PathTraversalError(f"Access denied: path does not belong to tenant {tid}")

    if not abs_path.exists():
        raise StorageError(f"File not found: {relative_path}")

    try:
        return abs_path.read_bytes()
    except Exception as exc:
        raise StorageError(f"Failed to read file: {exc}") from exc


# ------------------------------------------------------------------ #
# Private helpers
# ------------------------------------------------------------------ #

def _write_text_atomic(dest_path: Path, text: str) -> None:
    """Write text to a file atomically using a sibling temp file."""
    tmp_path = None
    try:
        fd, tmp_path_str = tempfile.mkstemp(dir=dest_path.parent, suffix=".tmp")
        tmp_path = Path(tmp_path_str)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        tmp_path.replace(dest_path)
        tmp_path = None
    except Exception as exc:
        raise StorageError(f"Failed to write file {dest_path}: {exc}") from exc
    finally:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
