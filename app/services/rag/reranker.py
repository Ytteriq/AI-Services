"""
app/services/rag/reranker.py – Cross-encoder reranker using Sentence Transformers.

Model: cross-encoder/ms-marco-MiniLM-L-6-v2
Requirements:
- Loaded once per worker process (singleton).
- Scores (question, chunk.text) pairs and reorders fused candidates.
- Keeps RRF score and reranker score separate (neither is a calibrated probability).
- Provides controlled fallback if reranking fails, preserving tenant isolation and logging the error.
- Selects top 3–5 chunks for context.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from sentence_transformers import CrossEncoder

from app.config import get_settings
from app.services.rag.fusion import FusedChunk

logger = logging.getLogger(__name__)

_reranker_instance: Optional[CrossEncoder] = None
_reranker_load_failed: bool = False


def reset_reranker() -> None:
    """Reset cached reranker instance (for testing)."""
    global _reranker_instance, _reranker_load_failed
    _reranker_instance = None
    _reranker_load_failed = False


def get_reranker() -> Optional[CrossEncoder]:
    """
    Return singleton CrossEncoder model, loaded once per worker process.
    Returns None if loading fails, allowing controlled fallback.
    """
    global _reranker_instance, _reranker_load_failed
    if _reranker_instance is not None:
        return _reranker_instance

    if _reranker_load_failed:
        return None

    settings = get_settings()
    model_name = getattr(settings, "RERANKER_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")

    try:
        logger.info("Loading CrossEncoder model '%s'...", model_name)
        _reranker_instance = CrossEncoder(model_name)
        logger.info("CrossEncoder model '%s' loaded successfully.", model_name)
        return _reranker_instance
    except Exception as exc:
        _reranker_load_failed = True
        logger.error("Failed to load CrossEncoder model '%s': %s", model_name, exc)
        return None


@dataclass
class RerankedChunk:
    chunk: FusedChunk
    reranker_score: Optional[float] = None
    is_fallback: bool = False

    @property
    def chunk_id(self) -> str:
        return self.chunk.chunk_id

    @property
    def text(self) -> str:
        return self.chunk.text

    @property
    def tenant_id(self) -> str:
        return self.chunk.tenant_id

    @property
    def knowledge_base_id(self) -> str:
        return self.chunk.knowledge_base_id

    @property
    def source_id(self) -> str:
        return self.chunk.source_id

    @property
    def chunk_index(self) -> int:
        return self.chunk.chunk_index

    @property
    def source_type(self) -> str:
        return self.chunk.source_type

    @property
    def source_name(self) -> Optional[str]:
        return self.chunk.source_name

    @property
    def source_url(self) -> Optional[str]:
        return self.chunk.source_url

    @property
    def page_number(self) -> Optional[int]:
        return self.chunk.page_number

    @property
    def section_heading(self) -> Optional[str]:
        return self.chunk.section_heading

    @property
    def content_hash(self) -> Optional[str]:
        return self.chunk.content_hash

    @property
    def rrf_score(self) -> float:
        return self.chunk.rrf_score

    def to_dict(self) -> Dict[str, Any]:
        data = self.chunk.to_dict()
        data["reranker_score"] = round(self.reranker_score, 4) if self.reranker_score is not None else None
        data["is_fallback"] = self.is_fallback
        return data


def rerank_chunks(
    query: str,
    candidates: List[FusedChunk],
    top_k: Optional[int] = None,
    enabled: Optional[bool] = None,
) -> Tuple[List[RerankedChunk], bool]:
    """
    Rerank fused candidate chunks using a cross-encoder model.

    Returns:
        (reranked_chunks, rerank_success)
        rerank_success is True if cross-encoder scoring succeeded, False if fallback was used.
    """
    if not candidates:
        return [], True

    settings = get_settings()
    eff_top_k = top_k if top_k is not None else getattr(settings, "RERANKER_TOP_K", 4)
    eff_enabled = enabled if enabled is not None else getattr(settings, "RERANKER_ENABLED", True)

    # If reranker explicitly disabled, fall back to RRF ranking
    if not eff_enabled:
        logger.debug("Reranking is disabled in configuration. Falling back to RRF rank.")
        fallback = [RerankedChunk(chunk=c, reranker_score=None, is_fallback=True) for c in candidates[:eff_top_k]]
        return fallback, False

    reranker = get_reranker()
    if reranker is None:
        logger.warning("CrossEncoder model unavailable. Falling back to RRF ranking.")
        fallback = [RerankedChunk(chunk=c, reranker_score=None, is_fallback=True) for c in candidates[:eff_top_k]]
        return fallback, False

    try:
        # Prepare pairs: (query, candidate_text)
        pairs = [(query, c.text) for c in candidates]
        scores = reranker.predict(pairs)

        # Pair candidates with raw reranker scores
        reranked: List[RerankedChunk] = []
        for c, score in zip(candidates, scores):
            reranked.append(RerankedChunk(chunk=c, reranker_score=float(score), is_fallback=False))

        # Sort descending by reranker score, tie-break by RRF score
        reranked.sort(key=lambda x: (-(x.reranker_score or 0.0), -x.rrf_score))
        selected = reranked[:eff_top_k]

        logger.info(
            "Reranked %d candidates using CrossEncoder -> selected top %d",
            len(candidates),
            len(selected),
        )
        return selected, True

    except Exception as exc:
        logger.error("Reranking execution failed: %s. Using controlled fallback to RRF.", exc)
        fallback = [RerankedChunk(chunk=c, reranker_score=None, is_fallback=True) for c in candidates[:eff_top_k]]
        return fallback, False

