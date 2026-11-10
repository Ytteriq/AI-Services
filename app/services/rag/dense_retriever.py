"""
app/services/rag/dense_retriever.py – Dense vector retrieval from Qdrant.

Responsibilities:
- Embed user query using existing Sentence Transformers singleton.
- Mandatory server-side tenant isolation filter (never post-filtered).
- Retrieve candidate chunks (default 10–20).
- Robust error handling for Qdrant service failures.
"""

from __future__ import annotations

import logging
import uuid
from typing import List, Optional

from qdrant_client import QdrantClient

from app.config import get_settings
from app.services.vector_store.qdrant_client import get_qdrant_client
from app.services.vector_store.qdrant_retriever import RetrievedChunk, retrieve_relevant_chunks

logger = logging.getLogger(__name__)


def retrieve_dense_chunks(
    tenant_id: str | uuid.UUID,
    query: str,
    knowledge_base_id: Optional[str | uuid.UUID] = None,
    top_k: Optional[int] = None,
    client: Optional[QdrantClient] = None,
    collection_name: Optional[str] = None,
) -> List[RetrievedChunk]:
    """
    Execute dense vector search against Qdrant with server-side tenant filtering.

    Parameters:
        tenant_id: Mandatory authorized tenant ID.
        query: User question string.
        knowledge_base_id: Optional knowledge base ID.
        top_k: Number of candidate chunks to retrieve.
        client: Optional Qdrant client.
        collection_name: Optional target collection name.

    Returns:
        List of RetrievedChunk sorted by dense similarity score.
    """
    settings = get_settings()
    eff_top_k = top_k if top_k is not None else getattr(settings, "RETRIEVAL_DENSE_TOP_K", 15)

    try:
        chunks = retrieve_relevant_chunks(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
            query=query,
            top_k=eff_top_k,
            client=client,
            collection_name=collection_name,
        )
        return chunks
    except Exception as exc:
        logger.error("Dense retrieval failed for tenant %s: %s", tenant_id, exc)
        raise

