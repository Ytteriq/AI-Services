"""
scripts/inspect_qdrant_points.py – Inspect collection status, points count, and sample metadata.

Does not delete any data or recreate collections.
Does not print credentials or expose full document bodies.
"""

from __future__ import annotations

import argparse
import os
import sys

# Ensure project root is in sys.path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app.config import get_settings
from app.services.vector_store.qdrant_client import get_qdrant_client
from app.services.vector_store.qdrant_collection import get_collection_info


def inspect_points(limit: int = 5) -> int:
    settings = get_settings()
    if not settings.is_qdrant_configured:
        print("[ERROR] Qdrant is not configured in .env.")
        return 1

    client = get_qdrant_client()
    target_collection = settings.QDRANT_COLLECTION_NAME

    print("=" * 70)
    print(f" Qdrant Points Inspection: {target_collection}")
    print("=" * 70)

    # 1. Collection Information
    try:
        info = get_collection_info(client, target_collection)
        print(f"\n[Collection Overview]")
        print(f"  - Collection Name      : {info.get('name')}")
        print(f"  - Status               : {info.get('status')}")
        print(f"  - Vector Size          : {info.get('vector_size')}")
        print(f"  - Distance             : {info.get('distance')}")
        print(f"  - Total Points Count   : {info.get('points_count')}")
        print(f"  - Indexed Vectors      : {info.get('indexed_vectors_count')}")
    except Exception as exc:
        print(f"[ERROR] Could not retrieve collection info: {exc}")
        return 2

    # 2. Sample Points
    print(f"\n[Sample Points Inspection (up to {limit} points)]")
    try:
        scroll_resp = client.scroll(
            collection_name=target_collection,
            limit=limit,
            with_payload=True,
            with_vectors=False,
        )
        points, _ = scroll_resp
        if not points:
            print("  (Collection contains 0 points. Ingest documents to populate.)")
            return 0

        for i, pt in enumerate(points, 1):
            payload = pt.payload or {}
            tenant_id = payload.get("tenant_id", "MISSING")
            kb_id = payload.get("knowledge_base_id", "MISSING")
            src_id = payload.get("source_id", "MISSING")
            chunk_idx = payload.get("chunk_index", "MISSING")
            src_type = payload.get("source_type", "MISSING")
            src_name = payload.get("source_name", "N/A")
            page_num = payload.get("page_number", "N/A")
            text_preview = payload.get("text", "")[:80] + ("..." if len(payload.get("text", "")) > 80 else "")

            has_tenant = bool(tenant_id and tenant_id != "MISSING")
            has_kb = bool(kb_id and kb_id != "MISSING")
            has_source = bool(src_id and src_id != "MISSING")

            print(f"\n  Point #{i}:")
            print(f"    - ID                 : {pt.id}")
            print(f"    - tenant_id          : {tenant_id} (Valid: {has_tenant})")
            print(f"    - knowledge_base_id  : {kb_id} (Valid: {has_kb})")
            print(f"    - source_id          : {src_id} (Valid: {has_source})")
            print(f"    - chunk_index        : {chunk_idx}")
            print(f"    - source_type        : {src_type}")
            print(f"    - source_name        : {src_name}")
            print(f"    - page_number        : {page_num}")
            print(f"    - text preview       : {text_preview!r}")

        print("\n" + "=" * 70)
        print(" INSPECTION COMPLETE")
        print("=" * 70)
        return 0

    except Exception as exc:
        print(f"[ERROR] Could not scroll points: {exc}")
        return 3


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Inspect Qdrant collection points")
    parser.add_argument("--limit", type=int, default=5, help="Number of sample points to inspect")
    args = parser.parse_args()
    sys.exit(inspect_points(limit=args.limit))
