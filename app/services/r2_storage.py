"""
app/services/r2_storage.py – Cloudflare R2 object storage service.

Uses boto3 S3-compatible client connected to Cloudflare R2:
  - Supports streaming uploads and downloads.
  - Enforces bucket privacy (no public URLs).
  - Handles network, configuration, and storage exceptions cleanly.
  - Never logs credentials, secrets, or file bodies.
"""

from __future__ import annotations

import io
import logging
from typing import Any, BinaryIO, Dict, Iterator, Optional

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.config import get_settings

logger = logging.getLogger(__name__)


# ------------------------------------------------------------------ #
# Exceptions
# ------------------------------------------------------------------ #

class R2StorageError(Exception):
    """Base exception for all Cloudflare R2 operations."""


class R2ConfigurationError(R2StorageError):
    """Raised when R2 is requested but credentials or settings are missing."""


class R2NotFoundError(R2StorageError):
    """Raised when an object or bucket is not found."""


class R2PermissionError(R2StorageError):
    """Raised on access denied or permission issues with R2."""


# ------------------------------------------------------------------ #
# Client Factory
# ------------------------------------------------------------------ #

_r2_client = None


def reset_r2_client() -> None:
    """Reset the cached client instance (primarily for testing and reconfig)."""
    global _r2_client
    _r2_client = None


def get_r2_client():
    """
    Return a configured singleton boto3 S3 client for Cloudflare R2.
    Raises R2ConfigurationError if R2_ENABLED is False or credentials are missing.
    """
    global _r2_client
    settings = get_settings()

    if not settings.R2_ENABLED:
        raise R2ConfigurationError(
            "Cloudflare R2 storage is disabled (R2_ENABLED=false). "
            "Please configure R2 credentials in .env to enable."
        )

    if not settings.R2_ACCESS_KEY_ID or not settings.R2_SECRET_ACCESS_KEY:
        raise R2ConfigurationError(
            "Cloudflare R2 is enabled, but R2_ACCESS_KEY_ID or R2_SECRET_ACCESS_KEY is missing."
        )

    endpoint_url = settings.r2_effective_endpoint_url
    if not endpoint_url:
        raise R2ConfigurationError(
            "Cloudflare R2 is enabled, but R2_ENDPOINT_URL (or R2_ACCOUNT_ID) is missing."
        )

    if _r2_client is None:
        try:
            _r2_client = boto3.client(
                service_name="s3",
                endpoint_url=endpoint_url,
                aws_access_key_id=settings.R2_ACCESS_KEY_ID,
                aws_secret_access_key=settings.R2_SECRET_ACCESS_KEY,
                region_name=settings.R2_REGION or "auto",
                config=Config(
                    signature_version="s3v4",
                    s3={"addressing_style": "path"},
                    retries={"max_attempts": 3, "mode": "standard"},
                ),
            )
        except Exception as exc:
            logger.error("Failed to initialize Cloudflare R2 client: %s", exc)
            raise R2StorageError(f"Could not initialize R2 client: {exc}") from exc

    return _r2_client


def get_bucket_name() -> str:
    """Return the configured R2 bucket name."""
    settings = get_settings()
    return settings.R2_BUCKET_NAME


# ------------------------------------------------------------------ #
# Operations
# ------------------------------------------------------------------ #

def upload_bytes(
    key: str,
    data: bytes,
    content_type: Optional[str] = None,
    metadata: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """
    Upload in-memory bytes to R2.
    Returns dict with etag and key.
    """
    client = get_r2_client()
    bucket = get_bucket_name()

    params: Dict[str, Any] = {
        "Bucket": bucket,
        "Key": key,
        "Body": data,
    }
    if content_type:
        params["ContentType"] = content_type
    if metadata:
        params["Metadata"] = {str(k): str(v) for k, v in metadata.items()}

    try:
        response = client.put_object(**params)
        logger.debug("Uploaded object to R2: bucket=%s key=%s (%d bytes)", bucket, key, len(data))
        return {
            "key": key,
            "etag": response.get("ETag", "").strip('"'),
            "size": len(data),
        }
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "Unknown")
        msg = exc.response.get("Error", {}).get("Message", str(exc))
        logger.error("R2 upload failed for key %s [%s]: %s", key, code, msg)
        if code in ("AccessDenied", "InvalidAccessKeyId"):
            raise R2PermissionError(f"R2 access denied: {msg}") from exc
        raise R2StorageError(f"Failed to upload to R2 ({code}): {msg}") from exc
    except BotoCoreError as exc:
        logger.error("R2 network error uploading key %s: %s", key, exc)
        raise R2StorageError(f"R2 network error: {exc}") from exc


def upload_fileobj(
    key: str,
    fileobj: BinaryIO,
    content_type: Optional[str] = None,
    metadata: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """
    Upload a readable binary file-like object to R2 without reading the whole file into memory.
    """
    client = get_r2_client()
    bucket = get_bucket_name()

    extra_args: Dict[str, Any] = {}
    if content_type:
        extra_args["ContentType"] = content_type
    if metadata:
        extra_args["Metadata"] = {str(k): str(v) for k, v in metadata.items()}

    try:
        client.upload_fileobj(
            Fileobj=fileobj,
            Bucket=bucket,
            Key=key,
            ExtraArgs=extra_args if extra_args else None,
        )
        logger.debug("Streamed upload to R2: bucket=%s key=%s", bucket, key)
        return {"key": key}
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "Unknown")
        msg = exc.response.get("Error", {}).get("Message", str(exc))
        logger.error("R2 stream upload failed for key %s [%s]: %s", key, code, msg)
        if code in ("AccessDenied", "InvalidAccessKeyId"):
            raise R2PermissionError(f"R2 access denied: {msg}") from exc
        raise R2StorageError(f"Failed to stream upload to R2 ({code}): {msg}") from exc
    except BotoCoreError as exc:
        logger.error("R2 network error streaming key %s: %s", key, exc)
        raise R2StorageError(f"R2 network error: {exc}") from exc


def upload_text(
    key: str,
    text: str,
    content_type: str = "text/markdown; charset=utf-8",
    metadata: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Upload string content (e.g. Markdown or JSON) as UTF-8 bytes to R2."""
    data = text.encode("utf-8")
    return upload_bytes(key=key, data=data, content_type=content_type, metadata=metadata)


def download_bytes(key: str) -> bytes:
    """Download an entire object from R2 as bytes."""
    client = get_r2_client()
    bucket = get_bucket_name()

    try:
        response = client.get_object(Bucket=bucket, Key=key)
        data = response["Body"].read()
        logger.debug("Downloaded object from R2: bucket=%s key=%s (%d bytes)", bucket, key, len(data))
        return data
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "Unknown")
        msg = exc.response.get("Error", {}).get("Message", str(exc))
        if code in ("NoSuchKey", "404"):
            raise R2NotFoundError(f"Object not found in R2: {key}") from exc
        if code in ("AccessDenied", "InvalidAccessKeyId"):
            raise R2PermissionError(f"R2 access denied: {msg}") from exc
        raise R2StorageError(f"Failed to download from R2 ({code}): {msg}") from exc
    except BotoCoreError as exc:
        logger.error("R2 network error downloading key %s: %s", key, exc)
        raise R2StorageError(f"R2 network error: {exc}") from exc


def download_stream(key: str) -> Iterator[bytes]:
    """
    Stream an object from R2 in chunks (default 64KB) to avoid large memory footprints.
    Yields chunks of bytes.
    """
    client = get_r2_client()
    bucket = get_bucket_name()

    try:
        response = client.get_object(Bucket=bucket, Key=key)
        body = response["Body"]
        while True:
            chunk = body.read(65536)
            if not chunk:
                break
            yield chunk
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "Unknown")
        msg = exc.response.get("Error", {}).get("Message", str(exc))
        if code in ("NoSuchKey", "404"):
            raise R2NotFoundError(f"Object not found in R2: {key}") from exc
        if code in ("AccessDenied", "InvalidAccessKeyId"):
            raise R2PermissionError(f"R2 access denied: {msg}") from exc
        raise R2StorageError(f"Failed to stream from R2 ({code}): {msg}") from exc
    except BotoCoreError as exc:
        raise R2StorageError(f"R2 network error: {exc}") from exc


def download_text(key: str) -> str:
    """Download and decode object content as UTF-8 string."""
    raw = download_bytes(key)
    return raw.decode("utf-8")


def object_exists(key: str) -> bool:
    """Check whether an object exists in the configured R2 bucket."""
    client = get_r2_client()
    bucket = get_bucket_name()

    try:
        client.head_object(Bucket=bucket, Key=key)
        return True
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "Unknown")
        if code in ("NoSuchKey", "404", "NotFound"):
            return False
        if code in ("AccessDenied", "InvalidAccessKeyId"):
            raise R2PermissionError("R2 access denied checking object existence") from exc
        raise R2StorageError(f"Failed checking object existence ({code}): {exc}") from exc
    except BotoCoreError as exc:
        raise R2StorageError(f"R2 network error: {exc}") from exc


def get_object_metadata(key: str) -> Dict[str, Any]:
    """
    Retrieve object metadata without downloading the body.
    Returns dict with content_length, content_type, etag, last_modified, metadata.
    """
    client = get_r2_client()
    bucket = get_bucket_name()

    try:
        res = client.head_object(Bucket=bucket, Key=key)
        return {
            "key": key,
            "content_length": res.get("ContentLength", 0),
            "content_type": res.get("ContentType"),
            "etag": res.get("ETag", "").strip('"'),
            "last_modified": res.get("LastModified"),
            "metadata": res.get("Metadata", {}),
        }
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "Unknown")
        if code in ("NoSuchKey", "404", "NotFound"):
            raise R2NotFoundError(f"Object not found in R2: {key}") from exc
        if code in ("AccessDenied", "InvalidAccessKeyId"):
            raise R2PermissionError("R2 access denied reading metadata") from exc
        raise R2StorageError(f"Failed to read metadata ({code}): {exc}") from exc
    except BotoCoreError as exc:
        raise R2StorageError(f"R2 network error: {exc}") from exc


def delete_object(key: str) -> bool:
    """Delete a single object from R2."""
    client = get_r2_client()
    bucket = get_bucket_name()

    try:
        client.delete_object(Bucket=bucket, Key=key)
        logger.info("Deleted object from R2: bucket=%s key=%s", bucket, key)
        return True
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "Unknown")
        msg = exc.response.get("Error", {}).get("Message", str(exc))
        if code in ("AccessDenied", "InvalidAccessKeyId"):
            raise R2PermissionError(f"R2 access denied: {msg}") from exc
        raise R2StorageError(f"Failed to delete object from R2 ({code}): {msg}") from exc
    except BotoCoreError as exc:
        raise R2StorageError(f"R2 network error: {exc}") from exc


def delete_prefix(prefix: str) -> int:
    """
    Delete all objects matching a prefix (e.g. tenants/{tenant_uuid}/{source_uuid}/).
    Safely batches deletions up to 1000 items per S3 DeleteObjects call.
    Returns total count of deleted objects.
    """
    client = get_r2_client()
    bucket = get_bucket_name()
    deleted_count = 0

    try:
        paginator = client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
            objects_to_delete = [{"Key": obj["Key"]} for obj in page.get("Contents", [])]
            if objects_to_delete:
                client.delete_objects(
                    Bucket=bucket,
                    Delete={"Objects": objects_to_delete, "Quiet": True},
                )
                deleted_count += len(objects_to_delete)
        logger.info("Deleted %d objects under prefix %s from R2 bucket %s", deleted_count, prefix, bucket)
        return deleted_count
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "Unknown")
        msg = exc.response.get("Error", {}).get("Message", str(exc))
        if code in ("AccessDenied", "InvalidAccessKeyId"):
            raise R2PermissionError(f"R2 access denied: {msg}") from exc
        raise R2StorageError(f"Failed to delete prefix {prefix} from R2 ({code}): {msg}") from exc
    except BotoCoreError as exc:
        raise R2StorageError(f"R2 network error deleting prefix {prefix}: {exc}") from exc
