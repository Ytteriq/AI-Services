"""
app/services/vector_store/qdrant_client.py – Singleton Qdrant Cloud client factory.

Provides:
- Authenticated QdrantClient instance reuse.
- Health check and connectivity verification.
- Safe error handling without logging credentials or secrets.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import UnexpectedResponse

from app.config import get_settings

logger = logging.getLogger(__name__)

_qdrant_client: Optional[QdrantClient] = None


class QdrantConfigurationError(Exception):
    """Raised when Qdrant is requested but settings are missing or invalid."""


class QdrantConnectionError(Exception):
    """Raised when connecting or authenticating with Qdrant Cloud fails."""


def reset_qdrant_client() -> None:
    """Reset cached client singleton (primarily for testing and re-configuration)."""
    global _qdrant_client
    if _qdrant_client is not None:
        try:
            _qdrant_client.close()
        except Exception:
            pass
    _qdrant_client = None


def get_qdrant_client() -> QdrantClient:
    """
    Return a singleton authenticated QdrantClient instance.
    Raises QdrantConfigurationError if QDRANT_URL or QDRANT_API_KEY is missing.
    """
    global _qdrant_client

    if _r_client := _qdrant_client:
        return _r_client

    settings = get_settings()

    if not settings.QDRANT_URL or not settings.QDRANT_API_KEY:
        raise QdrantConfigurationError(
            "Qdrant Cloud is not configured. Please set QDRANT_URL and QDRANT_API_KEY in .env."
        )

    try:
        # Initialize client with timeout; never log the api_key
        client = QdrantClient(
            url=settings.QDRANT_URL,
            api_key=settings.QDRANT_API_KEY,
            timeout=30.0,
            prefer_grpc=False,
        )
        _qdrant_client = client
        logger.debug("QdrantClient initialized for endpoint %s", settings.QDRANT_URL)
        return _qdrant_client
    except Exception as exc:
        logger.error("Failed to initialize QdrantClient: %s", type(exc).__name__)
        raise QdrantConnectionError(f"Could not connect to Qdrant Cloud: {exc}") from exc


def check_qdrant_health() -> Dict[str, Any]:
    """
    Perform a live health check against Qdrant Cloud.
    Returns status dictionary. Never exposes API key.
    """
    settings = get_settings()
    if not settings.is_qdrant_configured:
        return {
            "status": "unconfigured",
            "connected": False,
            "error": "QDRANT_URL or QDRANT_API_KEY missing",
        }

    try:
        client = get_qdrant_client()
        collections_resp = client.get_collections()
        existing_collections = [c.name for c in collections_resp.collections]
        target_collection = settings.QDRANT_COLLECTION_NAME
        target_exists = target_collection in existing_collections

        return {
            "status": "healthy",
            "connected": True,
            "endpoint": settings.QDRANT_URL,
            "target_collection": target_collection,
            "target_collection_exists": target_exists,
            "total_collections": len(existing_collections),
        }
    except Exception as exc:
        logger.error("Qdrant health check failed: %s", type(exc).__name__)
        return {
            "status": "unhealthy",
            "connected": False,
            "error": str(exc),
        }
