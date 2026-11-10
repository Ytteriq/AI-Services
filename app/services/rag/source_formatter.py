"""
app/services/rag/source_formatter.py – Format public source references from selected context chunks.

Responsibilities:
- Sanitizes and extracts public source references.
- Deduplicates repeated document references.
- Strips sensitive internal storage paths, R2 keys, or raw payloads.
"""

from __future__ import annotations

from typing import Any, List, Optional

from app.schemas.rag import RAGSourceReference


def format_source_references(chunks: List[Any]) -> List[RAGSourceReference]:
    """
    Format public source references from the chunks actually used in the prompt context.
    Deduplicates by document_id and chunk_index.
    """
    seen = set()
    sources: List[RAGSourceReference] = []

    for c in chunks:
        doc_id = str(getattr(c, "source_id", "unknown"))
        chunk_idx = getattr(c, "chunk_index", None)
        key = (doc_id, chunk_idx)

        if key in seen:
            continue
        seen.add(key)

        score = None
        if hasattr(c, "reranker_score") and c.reranker_score is not None:
            score = round(float(c.reranker_score), 4)
        elif hasattr(c, "rrf_score"):
            score = round(float(c.rrf_score), 4)
        elif hasattr(c, "score"):
            score = round(float(c.score), 4)

        raw_text = getattr(c, "text", "") or ""
        snippet = raw_text[:250].strip() + ("..." if len(raw_text) > 250 else "") if raw_text else None

        sources.append(
            RAGSourceReference(
                document_id=doc_id,
                filename=getattr(c, "source_name", None),
                source_type=getattr(c, "source_type", None),
                chunk_index=chunk_idx,
                page_number=getattr(c, "page_number", None),
                relevance_score=score,
                snippet=snippet,
            )
        )

    return sources

