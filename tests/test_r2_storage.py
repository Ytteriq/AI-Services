"""
tests/test_r2_storage.py – Tests for Cloudflare R2 storage service using mocks.
"""

import io
from unittest.mock import MagicMock, patch
import pytest
from botocore.exceptions import ClientError

from app.services.r2_storage import (
    R2ConfigurationError,
    R2NotFoundError,
    R2PermissionError,
    R2StorageError,
    delete_object,
    delete_prefix,
    download_bytes,
    download_stream,
    download_text,
    get_object_metadata,
    get_r2_client,
    object_exists,
    reset_r2_client,
    upload_bytes,
    upload_fileobj,
    upload_text,
)


def test_r2_disabled_raises_configuration_error():
    reset_r2_client()
    with patch("app.services.r2_storage.get_settings") as mock_settings:
        s = MagicMock()
        s.R2_ENABLED = False
        mock_settings.return_value = s

        with pytest.raises(R2ConfigurationError, match="disabled"):
            get_r2_client()


def test_r2_missing_credentials_raises_configuration_error():
    reset_r2_client()
    with patch("app.services.r2_storage.get_settings") as mock_settings:
        s = MagicMock()
        s.R2_ENABLED = True
        s.R2_ACCESS_KEY_ID = None
        s.R2_SECRET_ACCESS_KEY = None
        s.r2_effective_endpoint_url = "https://test.r2.cloudflarestorage.com"
        mock_settings.return_value = s

        with pytest.raises(R2ConfigurationError, match="missing"):
            get_r2_client()


def test_upload_and_download_bytes():
    reset_r2_client()
    mock_client = MagicMock()
    mock_client.put_object.return_value = {"ETag": '"test-etag-123"'}

    mock_body = MagicMock()
    mock_body.read.return_value = b"Hello Cloudflare R2"
    mock_client.get_object.return_value = {"Body": mock_body}

    with patch("app.services.r2_storage.get_r2_client", return_value=mock_client), \
         patch("app.services.r2_storage.get_bucket_name", return_value="test-bucket"):

        # Upload
        res = upload_bytes("tenants/t1/s1/original.pdf", b"test pdf content", content_type="application/pdf")
        assert res["key"] == "tenants/t1/s1/original.pdf"
        assert res["etag"] == "test-etag-123"
        mock_client.put_object.assert_called_once()

        # Download
        downloaded = download_bytes("tenants/t1/s1/original.pdf")
        assert downloaded == b"Hello Cloudflare R2"
        mock_client.get_object.assert_called_once_with(Bucket="test-bucket", Key="tenants/t1/s1/original.pdf")


def test_upload_and_download_text():
    reset_r2_client()
    mock_client = MagicMock()
    mock_client.put_object.return_value = {"ETag": '"etag-text"'}

    mock_body = MagicMock()
    mock_body.read.return_value = "## Extracted Markdown Content".encode("utf-8")
    mock_client.get_object.return_value = {"Body": mock_body}

    with patch("app.services.r2_storage.get_r2_client", return_value=mock_client), \
         patch("app.services.r2_storage.get_bucket_name", return_value="test-bucket"):

        upload_text("tenants/t1/s1/extracted.md", "## Extracted Markdown Content")
        mock_client.put_object.assert_called_once()

        text_result = download_text("tenants/t1/s1/extracted.md")
        assert text_result == "## Extracted Markdown Content"


def test_upload_fileobj():
    reset_r2_client()
    mock_client = MagicMock()

    with patch("app.services.r2_storage.get_r2_client", return_value=mock_client), \
         patch("app.services.r2_storage.get_bucket_name", return_value="test-bucket"):

        bio = io.BytesIO(b"file stream data")
        res = upload_fileobj("tenants/t1/s1/original.docx", bio, content_type="application/vnd.openxmlformats")
        assert res["key"] == "tenants/t1/s1/original.docx"
        mock_client.upload_fileobj.assert_called_once()


def test_object_exists():
    reset_r2_client()
    mock_client = MagicMock()
    mock_client.head_object.return_value = {"ContentLength": 100}

    with patch("app.services.r2_storage.get_r2_client", return_value=mock_client), \
         patch("app.services.r2_storage.get_bucket_name", return_value="test-bucket"):

        assert object_exists("tenants/t1/s1/original.pdf") is True

        # Simulate 404
        error_response = {"Error": {"Code": "404", "Message": "Not Found"}}
        mock_client.head_object.side_effect = ClientError(error_response, "HeadObject")
        assert object_exists("tenants/t1/s1/missing.pdf") is False


def test_get_object_metadata():
    reset_r2_client()
    mock_client = MagicMock()
    mock_client.head_object.return_value = {
        "ContentLength": 1024,
        "ContentType": "application/pdf",
        "ETag": '"etag-meta"',
        "LastModified": "2026-10-23T12:00:00Z",
        "Metadata": {"author": "demo"},
    }

    with patch("app.services.r2_storage.get_r2_client", return_value=mock_client), \
         patch("app.services.r2_storage.get_bucket_name", return_value="test-bucket"):

        meta = get_object_metadata("tenants/t1/s1/original.pdf")
        assert meta["content_length"] == 1024
        assert meta["content_type"] == "application/pdf"
        assert meta["etag"] == "etag-meta"
        assert meta["metadata"] == {"author": "demo"}


def test_delete_object():
    reset_r2_client()
    mock_client = MagicMock()

    with patch("app.services.r2_storage.get_r2_client", return_value=mock_client), \
         patch("app.services.r2_storage.get_bucket_name", return_value="test-bucket"):

        assert delete_object("tenants/t1/s1/original.pdf") is True
        mock_client.delete_object.assert_called_once_with(Bucket="test-bucket", Key="tenants/t1/s1/original.pdf")


def test_delete_prefix():
    reset_r2_client()
    mock_client = MagicMock()
    mock_paginator = MagicMock()
    mock_paginator.paginate.return_value = [
        {"Contents": [{"Key": "tenants/t1/s1/original.pdf"}, {"Key": "tenants/t1/s1/extracted.md"}]},
        {"Contents": [{"Key": "tenants/t1/s1/pages/p1.md"}]},
    ]
    mock_client.get_paginator.return_value = mock_paginator

    with patch("app.services.r2_storage.get_r2_client", return_value=mock_client), \
         patch("app.services.r2_storage.get_bucket_name", return_value="test-bucket"):

        deleted = delete_prefix("tenants/t1/s1/")
        assert deleted == 3
        assert mock_client.delete_objects.call_count == 2


def test_r2_permission_error_handling():
    reset_r2_client()
    mock_client = MagicMock()
    error_response = {"Error": {"Code": "AccessDenied", "Message": "Access Denied"}}
    mock_client.get_object.side_effect = ClientError(error_response, "GetObject")

    with patch("app.services.r2_storage.get_r2_client", return_value=mock_client), \
         patch("app.services.r2_storage.get_bucket_name", return_value="test-bucket"):

        with pytest.raises(R2PermissionError, match="access denied"):
            download_bytes("tenants/t1/s1/original.pdf")
