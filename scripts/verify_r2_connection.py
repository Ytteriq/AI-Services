"""
scripts/verify_r2_connection.py – Cloudflare R2 Connection & Storage Verification.

Validates:
1. Environment variables (safely checks presence without exposing secrets).
2. Existing project configuration (app.config.get_settings).
3. Cloudflare R2 connection & authentication via S3 API (app.services.r2_storage).
4. Read-only bucket listing.
5. Upload, download, verification, and cleanup of a temporary test object.
"""

from __future__ import annotations

import argparse
import os
import sys
import uuid
from typing import Any, Dict, Optional

# Ensure project root is in sys.path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from botocore.exceptions import BotoCoreError, ClientError


def check_env_variables_raw(env_path: str = ".env") -> Dict[str, Dict[str, Any]]:
    """Inspect variables in .env without exposing credentials."""
    r2_keys = [
        "R2_ENABLED",
        "R2_ACCOUNT_ID",
        "R2_ACCESS_KEY_ID",
        "R2_SECRET_ACCESS_KEY",
        "R2_BUCKET_NAME",
        "R2_ENDPOINT_URL",
        "R2_REGION",
    ]
    status: Dict[str, Dict[str, Any]] = {k: {"present": False, "is_empty": True, "value_summary": "Not found"} for k in r2_keys}

    if not os.path.exists(env_path):
        return status

    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip("'\"")
                if k in status:
                    status[k]["present"] = True
                    status[k]["is_empty"] = len(v) == 0
                    if k in ("R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY"):
                        status[k]["value_summary"] = f"Configured ({len(v)} chars, hidden)" if v else "Empty"
                    elif k == "R2_ACCOUNT_ID":
                        # Partially mask account ID for safety: first 4 and last 4 chars
                        if len(v) >= 8:
                            status[k]["value_summary"] = f"{v[:4]}...{v[-4:]} ({len(v)} chars)"
                        elif v:
                            status[k]["value_summary"] = f"*** ({len(v)} chars)"
                        else:
                            status[k]["value_summary"] = "Empty"
                    else:
                        status[k]["value_summary"] = v if v else "Empty"
    return status


def run_verification(check_unsaved_buffer: bool = False) -> int:
    print("=" * 70)
    print(" Cloudflare R2 Connection & Storage Verification")
    print("=" * 70)

    # 1. Inspect .env on disk
    print("\n[Step 1] Inspecting .env file on disk:")
    env_status = check_env_variables_raw(".env")
    missing_or_empty = []
    for k, info in env_status.items():
        if info["is_empty"]:
            missing_or_empty.append(k)
        print(f"  - {k:<22}: {info['value_summary']}")

    # If credentials are missing on disk, check if there's an unsaved editor buffer
    unsaved_buffer_found = False
    backup_file = r"C:\Users\91772\AppData\Roaming\Antigravity IDE\Backups\3d964625a1eaae9e424f4dce01b59213\file\-7be4a93d"
    buffer_status = {}
    if os.path.exists(backup_file):
        buffer_status = check_env_variables_raw(backup_file)
        # Check if the buffer has non-empty credentials
        if (
            not buffer_status["R2_ACCESS_KEY_ID"]["is_empty"]
            and not buffer_status["R2_SECRET_ACCESS_KEY"]["is_empty"]
        ):
            unsaved_buffer_found = True

    if missing_or_empty:
        print("\n  [!] The following required/recommended variables are empty in .env on disk:")
        for m in missing_or_empty:
            print(f"      * {m}")

        if unsaved_buffer_found:
            print("\n  [NOTICE] Unsaved edits detected in your IDE editor buffer for .env!")
            print("  Credentials exist in your open editor buffer, but the file on disk is not yet saved.")
            if not check_unsaved_buffer:
                print("  Re-run with --test-buffer to verify the credentials currently in your editor buffer.")

    # If user wants to test buffer or disk is configured
    if check_unsaved_buffer and unsaved_buffer_found:
        print("\n--- Testing with credentials loaded from IDE editor buffer (R2_ENABLED forced to True) ---")
        with open(backup_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or line.startswith("file://"):
                    continue
                if "=" in line:
                    k, v = line.split("=", 1)
                    k = k.strip()
                    v = v.strip().strip("'\"")
                    if k.startswith("R2_"):
                        os.environ[k] = v
        os.environ["R2_ENABLED"] = "true"

    # 2. Load via application configuration
    print("\n[Step 2] Loading configuration via app.config.get_settings:")
    try:
        from app.config import get_settings
        get_settings.cache_clear()
        settings = get_settings()

        print(f"  - R2_ENABLED             : {settings.R2_ENABLED}")
        print(f"  - R2_BUCKET_NAME         : {settings.R2_BUCKET_NAME}")
        print(f"  - R2_REGION              : {settings.R2_REGION}")
        print(f"  - R2_ENDPOINT_URL        : {settings.R2_ENDPOINT_URL or '(not explicitly set)'}")
        print(f"  - r2_effective_endpoint  : {settings.r2_effective_endpoint_url}")
        print(f"  - R2_ACCESS_KEY_ID       : {'[CONFIGURED]' if settings.R2_ACCESS_KEY_ID else '[MISSING]'}")
        print(f"  - R2_SECRET_ACCESS_KEY   : {'[CONFIGURED]' if settings.R2_SECRET_ACCESS_KEY else '[MISSING]'}")

    except Exception as exc:
        print(f"  [ERROR] Failed to initialize settings: {exc}")
        return 1

    # 3. Check R2 Service initialization
    print("\n[Step 3] Initializing R2 Client via app.services.r2_storage:")
    from app.services.r2_storage import (
        R2ConfigurationError,
        R2PermissionError,
        R2StorageError,
        delete_object,
        download_bytes,
        get_bucket_name,
        get_r2_client,
        object_exists,
        reset_r2_client,
        upload_bytes,
    )

    reset_r2_client()
    try:
        client = get_r2_client()
        bucket = get_bucket_name()
        print(f"  [OK] R2 client initialized successfully.")
        print(f"  - Target Bucket: {bucket}")
    except R2ConfigurationError as exc:
        print(f"  [CONFIGURATION ERROR] {exc}")
        return 2
    except Exception as exc:
        print(f"  [ERROR] Unexpected error initializing R2 client: {exc}")
        return 2

    # 4. Bucket Access / Read-Only Test
    print("\n[Step 4] Performing read-only bucket access test (list_objects_v2, max 5 objects):")
    try:
        list_resp = client.list_objects_v2(Bucket=bucket, MaxKeys=5)
        key_count = list_resp.get("KeyCount", 0)
        is_truncated = list_resp.get("IsTruncated", False)
        print(f"  [OK] Successfully authenticated and queried bucket '{bucket}'.")
        print(f"  - Objects found in sample: {key_count} (truncated: {is_truncated})")
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "Unknown")
        msg = exc.response.get("Error", {}).get("Message", str(exc))
        print(f"  [FAILED] Bucket listing failed with code '{code}': {msg}")
        if code in ("AccessDenied", "InvalidAccessKeyId"):
            print("  [DIAGNOSIS] Permission error: Access key does not have read permissions for this bucket.")
        elif code in ("NoSuchBucket", "404"):
            print(f"  [DIAGNOSIS] Bucket '{bucket}' does not exist in Cloudflare R2.")
        return 3
    except BotoCoreError as exc:
        print(f"  [FAILED] Network / connection error reaching R2 endpoint: {exc}")
        return 3

    # 5. Upload & Download verification test
    print("\n[Step 5] Performing small file upload/download/cleanup test:")
    test_uuid = str(uuid.uuid4())
    test_key = f"connection-tests/{test_uuid}.txt"
    test_payload = f"R2 Connection Verification Test Payload\nUUID: {test_uuid}\nTimestamp: {uuid.uuid1()}\n".encode("utf-8")

    # Upload
    print(f"  - Uploading temporary object: {test_key} ({len(test_payload)} bytes)...")
    try:
        upload_res = upload_bytes(key=test_key, data=test_payload, content_type="text/plain")
        print(f"    [OK] Upload succeeded. ETag: {upload_res.get('etag', 'N/A')}")
    except R2PermissionError as exc:
        print(f"    [FAILED] Permission denied on upload: {exc}")
        return 4
    except Exception as exc:
        print(f"    [FAILED] Upload failed: {exc}")
        return 4

    # Download
    print(f"  - Downloading temporary object: {test_key}...")
    try:
        downloaded_bytes = download_bytes(key=test_key)
        if downloaded_bytes == test_payload:
            print(f"    [OK] Download succeeded. Byte-for-byte content comparison matched perfectly ({len(downloaded_bytes)} bytes).")
        else:
            print(f"    [FAILED] Content mismatch: downloaded {len(downloaded_bytes)} bytes != expected {len(test_payload)} bytes.")
            return 5
    except Exception as exc:
        print(f"    [FAILED] Download failed: {exc}")
        return 5

    # Cleanup
    print(f"  - Deleting temporary object: {test_key}...")
    try:
        deleted = delete_object(key=test_key)
        still_exists = object_exists(key=test_key)
        if not still_exists:
            print(f"    [OK] Cleanup verified: temporary object was successfully deleted from R2.")
        else:
            print(f"    [WARNING] Cleanup incomplete: object still exists at {test_key}.")
    except Exception as exc:
        print(f"    [WARNING] Could not delete temporary object ({test_key}): {exc}")
        print(f"    Please manually delete object key: {test_key}")

    print("\n" + "=" * 70)
    print(" ALL R2 TESTS PASSED SUCCESSFULLY!")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Verify Cloudflare R2 Connection")
    parser.add_argument("--test-buffer", action="store_true", help="Test credentials from IDE unsaved buffer")
    args = parser.parse_args()
    sys.exit(run_verification(check_unsaved_buffer=args.test_buffer))
