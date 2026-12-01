"""
app/services/rag/context_builder.py – Build bounded, attributed context for LLM prompt.

Responsibilities:
- Converts reranked candidates into bounded context for the LLM.
- Respects a configurable context token/character budget.
- Avoids duplicate chunks.
- Prefers highest-ranked evidence.
- Preserves source attribution (filename, document ID, chunk index, page).
- Never includes chunks from another tenant.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, List, Optional

from app.config import get_settings

logger = logging.getLogger(__name__)


@dataclass
class BoundedContext:
    context_text: str
    included_chunks: List[Any] = field(default_factory=list)
    total_characters: int = 0
    estimated_tokens: int = 0
    truncated: bool = False

    @property
    def total_tokens(self) -> int:
        return self.estimated_tokens


def build_context(
    candidates: List[Any],
    expected_tenant_id: Optional[str] = None,
    max_token_budget: Optional[int] = None,
) -> BoundedContext:
    """
    Build a bounded context string from ranked candidate chunks.

    Parameters:
        candidates: List of RerankedChunk or FusedChunk ordered by relevance.
        expected_tenant_id: Mandatory tenant verification to guard against cross-tenant leakage.
        max_token_budget: Maximum estimated tokens (default from settings.RAG_CONTEXT_TOKEN_BUDGET).
    """
    settings = get_settings()
    eff_budget = max_token_budget or getattr(settings, "RAG_CONTEXT_TOKEN_BUDGET", 2048)
    # Conservative conversion: ~3.8 characters per token
    max_char_budget = int(eff_budget * 3.8)

    if not candidates:
        return BoundedContext(
            context_text="",
            included_chunks=[],
            total_characters=0,
            estimated_tokens=0,
            truncated=False,
        )

    context_blocks: List[str] = []
    included: List[Any] = []
    seen_chunk_ids = set()
    current_chars = 0
    truncated = False

    for idx, chunk in enumerate(candidates, start=1):
        # Strict tenant verification
        chunk_tenant = getattr(chunk, "tenant_id", None)
        if expected_tenant_id and str(chunk_tenant) != str(expected_tenant_id):
            logger.error(
                "Security violation: Chunk %s belongs to tenant %s, not expected tenant %s. Skipping.",
                getattr(chunk, "chunk_id", "unknown"),
                chunk_tenant,
                expected_tenant_id,
            )
            continue

        cid = getattr(chunk, "chunk_id", None)
        if cid and cid in seen_chunk_ids:
            continue
        if cid:
            seen_chunk_ids.add(cid)

        src_name = getattr(chunk, "source_name", None) or "Document"
        doc_id = getattr(chunk, "source_id", "unknown")
        chunk_idx = getattr(chunk, "chunk_index", 0)
        page = getattr(chunk, "page_number", None)
        page_str = f"\nPage: {page}" if page is not None else ""
        heading = getattr(chunk, "section_heading", None)
        heading_str = f"\nSection: {heading}" if heading else ""
        text = getattr(chunk, "text", "").strip()

        block = (
            f"[Source {len(included) + 1}]\n"
            f"Document: {src_name} (ID: {doc_id})\n"
            f"Chunk: {chunk_idx}{page_str}{heading_str}\n"
            f"Content:\n{text}"
        )

        block_len = len(block)
        if current_chars + block_len > max_char_budget and included:
            logger.info(
                "Context budget reached (%d chars). Skipping remaining %d candidates.",
                current_chars,
                len(candidates) - idx + 1,
            )
            truncated = True
            break

        context_blocks.append(block)
        included.append(chunk)
        current_chars += block_len + 2  # account for separator

    full_context_text = "\n\n".join(context_blocks)
    estimated_tokens = int(len(full_context_text) / 3.8)

    return BoundedContext(
        context_text=full_context_text,
        included_chunks=included,
        total_characters=len(full_context_text),
        estimated_tokens=estimated_tokens,
        truncated=truncated,
    )

