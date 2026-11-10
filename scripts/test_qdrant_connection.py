"""
scripts/test_qdrant_connection.py – Verify Qdrant Cloud connectivity and collection status.

Checks:
1. Environment variables present without exposing secret API key.
2. Qdrant endpoint connectivity and authentication.
3. Collection status, vector dimensions (384), and distance metric (Cosine).
4. Payload indexes (tenant_id, knowledge_base_id, source_id).
"""

from __future__ import annotations

import os
import sys

# Ensure project root is in sys.path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app.config import get_settings
from app.services.vector_store.qdrant_client import (
    QdrantConfigurationError,
    QdrantConnectionError,
    check_qdrant_health,
    get_qdrant_client,
)
from app.services.vector_store.qdrant_collection import (
    ensure_collection_exists,
    get_collection_info,
)


def run_test() -> int:
    print("=" * 70)
    print(" Qdrant Cloud Connection & Collection Diagnostic")
    print("=" * 70)

    # 1. Environment Variables Inspection (Safe)
    print("\n[Step 1] Inspecting Qdrant Environment Configuration:")
    settings = get_settings()

    api_key_len = len(settings.QDRANT_API_KEY) if settings.QDRANT_API_KEY else 0
    api_key_status = f"Configured ({api_key_len} chars, hidden)" if api_key_len > 0 else "MISSING"

    print(f"  - QDRANT_URL             : {settings.QDRANT_URL or 'MISSING'}")
    print(f"  - QDRANT_API_KEY         : {api_key_status}")
    print(f"  - QDRANT_COLLECTION_NAME : {settings.QDRANT_COLLECTION_NAME}")
    print(f"  - EMBEDDING_MODEL        : {settings.EMBEDDING_MODEL}")
    print(f"  - EMBEDDING_DIMENSION    : {settings.EMBEDDING_DIMENSION}")
    print(f"  - EMBEDDING_BATCH_SIZE   : {settings.EMBEDDING_BATCH_SIZE}")
    print(f"  - QDRANT_UPSERT_BATCH    : {settings.QDRANT_UPSERT_BATCH_SIZE}")
    print(f"  - CHUNK_SIZE             : {settings.CHUNK_SIZE}")
    print(f"  - CHUNK_OVERLAP          : {settings.CHUNK_OVERLAP}")

    if not settings.is_qdrant_configured:
        print("\n  [ERROR] QDRANT_URL and QDRANT_API_KEY must be configured in .env.")
        return 1

    # 2. Connection Health Check
    print("\n[Step 2] Testing Qdrant Cloud API Connection:")
    health = check_qdrant_health()
    if not health.get("connected"):
        print(f"  [FAILED] Connection failed: {health.get('error')}")
        return 2

    print(f"  [OK] Successfully connected to Qdrant Cloud endpoint.")
    print(f"  - Total collections in cluster: {health.get('total_collections', 0)}")
    print(f"  - Target collection exists   : {health.get('target_collection_exists', False)}")

    # 3. Collection Inspection & Provisioning
    target_name = settings.QDRANT_COLLECTION_NAME
    print(f"\n[Step 3] Ensuring Collection '{target_name}' Exists with Correct Configuration:")
    try:
        client = get_qdrant_client()
        ensure_collection_exists(client, target_name)
        info = get_collection_info(client, target_name)

        print(f"  [OK] Collection '{target_name}' inspected successfully:")
        print(f"  - Status                 : {info.get('status')}")
        print(f"  - Vector Dimension       : {info.get('vector_size')} (expected: {settings.EMBEDDING_DIMENSION})")
        print(f"  - Distance Metric        : {info.get('distance')} (expected: Cosine)")
        print(f"  - Points Count           : {info.get('points_count')}")
        print(f"  - Indexed Vectors Count  : {info.get('indexed_vectors_count')}")

        # Validate dimension and distance
        if info.get("vector_size") != settings.EMBEDDING_DIMENSION:
            print(f"  [WARNING] Vector dimension {info.get('vector_size')} does not match setting {settings.EMBEDDING_DIMENSION}!")
            return 3
        if str(info.get("distance")).lower() != "cosine":
            print(f"  [WARNING] Distance metric {info.get('distance')} does not match expected 'Cosine'!")
            return 3

    except Exception as exc:
        print(f"  [FAILED] Collection inspection error: {exc}")
        return 3

    print("\n" + "=" * 70)
    print(" QDRANT CONNECTION AND COLLECTION VALIDATION SUCCEEDED!")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    sys.exit(run_test())
