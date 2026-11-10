"""
app/services/storage_keys.py – Server-generated, validated object keys for Cloudflare R2.

Enforces the canonical object-key structure:
  tenants/{tenant_uuid}/{source_uuid}/original.{ext}
  tenants/{tenant_uuid}/{source_uuid}/extracted.md
  tenants/{tenant_uuid}/{source_uuid}/pages/{page_uuid}.md
  tenants/{tenant_uuid}/{source_uuid}/pages/{page_uuid}.json

Security:
  - Validates all UUIDs prior to key generation.
  - Validates file extensions against a strict allowlist.
  - Rejects arbitrary user-supplied paths, directory traversal sequences, or prefixes.
  - Verifies that storage keys strictly belong to the authorized tenant.
"""

from __future__ import annotations

import re
import uuid
from typing import Optional

ALLOWED_EXTENSIONS = frozenset({"pdf", "docx", "txt", "md", "markdown"})


def validate_uuid(value: str | uuid.UUID, name: str = "id") -> str:
    """Validate and return canonical lowercase UUID string."""
    try:
        parsed = uuid.UUID(str(value).strip())
        return str(parsed)
    except (ValueError, AttributeError):
        raise ValueError(f"Invalid UUID for {name}: {value!r}")


def sanitize_extension(extension: str) -> str:
    """Validate and return sanitized extension without leading dot."""
    ext = extension.strip().lower().lstrip(".")
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file extension '{extension}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
        )
    return ext


def get_original_document_key(
    tenant_id: str | uuid.UUID,
    source_id: str | uuid.UUID,
    extension: str,
) -> str:
    """
    Generate object key for original uploaded document:
      tenants/{tenant_uuid}/{source_uuid}/original.{ext}
    """
    tid = validate_uuid(tenant_id, "tenant_id")
    sid = validate_uuid(source_id, "source_id")
    ext = sanitize_extension(extension)
    return f"tenants/{tid}/{sid}/original.{ext}"


def get_extracted_markdown_key(
    tenant_id: str | uuid.UUID,
    source_id: str | uuid.UUID,
) -> str:
    """
    Generate object key for extracted document Markdown:
      tenants/{tenant_uuid}/{source_uuid}/extracted.md
    """
    tid = validate_uuid(tenant_id, "tenant_id")
    sid = validate_uuid(source_id, "source_id")
    return f"tenants/{tid}/{sid}/extracted.md"


def get_page_markdown_key(
    tenant_id: str | uuid.UUID,
    source_id: str | uuid.UUID,
    page_id: str | uuid.UUID,
) -> str:
    """
    Generate object key for scraped website page Markdown:
      tenants/{tenant_uuid}/{source_uuid}/pages/{page_uuid}.md
    """
    tid = validate_uuid(tenant_id, "tenant_id")
    sid = validate_uuid(source_id, "source_id")
    pid = validate_uuid(page_id, "page_id")
    return f"tenants/{tid}/{sid}/pages/{pid}.md"


def get_page_metadata_key(
    tenant_id: str | uuid.UUID,
    source_id: str | uuid.UUID,
    page_id: str | uuid.UUID,
) -> str:
    """
    Generate object key for scraped website page metadata JSON:
      tenants/{tenant_uuid}/{source_uuid}/pages/{page_uuid}.json
    """
    tid = validate_uuid(tenant_id, "tenant_id")
    sid = validate_uuid(source_id, "source_id")
    pid = validate_uuid(page_id, "page_id")
    return f"tenants/{tid}/{sid}/pages/{pid}.json"


def get_source_prefix(
    tenant_id: str | uuid.UUID,
    source_id: str | uuid.UUID,
) -> str:
    """
    Generate the prefix covering all objects under a specific source:
      tenants/{tenant_uuid}/{source_uuid}/
    """
    tid = validate_uuid(tenant_id, "tenant_id")
    sid = validate_uuid(source_id, "source_id")
    return f"tenants/{tid}/{sid}/"


def get_tenant_prefix(tenant_id: str | uuid.UUID) -> str:
    """
    Generate top-level prefix for a tenant:
      tenants/{tenant_uuid}/
    """
    tid = validate_uuid(tenant_id, "tenant_id")
    return f"tenants/{tid}/"


def assert_key_belongs_to_tenant(key: str, authorized_tenant_id: str | uuid.UUID) -> None:
    """
    Verify that an R2 object key strictly begins with tenants/{authorized_tenant_id}/.
    Raises PermissionError if the key belongs to another tenant or is malformed.
    """
    tid = validate_uuid(authorized_tenant_id, "authorized_tenant_id")
    expected_prefix = f"tenants/{tid}/"
    if not key.startswith(expected_prefix):
        raise PermissionError(
            f"Tenant boundary violation: object key '{key}' does not belong to authorized tenant {tid}"
        )
