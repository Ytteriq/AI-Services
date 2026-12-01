"""
app/services/rag/query_processor.py – Query preprocessing and validation.

Responsibilities:
- Validate the question.
- Normalize whitespace while preserving essential punctuation, codes, tariffs, and numbers.
- Reject empty questions.
- Enforce configurable maximum question length.
- Preserve meaningful product names, codes, and keywords (e.g. 'PERFUME-73921', 'Aurora-Guest').
- Optional query expansion (disabled by default).
"""

from __future__ import annotations

import logging
import re
from typing import Optional

from app.config import get_settings

logger = logging.getLogger(__name__)

# Pattern to collapse multiple whitespace characters into a single space
_WHITESPACE_RE = re.compile(r"\s+")

# Pattern to resolve conversational deictic references where 'here' refers to the property/establishment
_DEICTIC_RE = re.compile(
    r"\b(staying|stay|visit|visiting|booking|booked|eating|dining|stayed)\s+here\b",
    re.IGNORECASE,
)


class QueryValidationError(ValueError):
    """Raised when user query fails validation."""


def process_query(
    question: str,
    max_length: Optional[int] = None,
    enable_expansion: bool = False,
) -> str:
    """
    Validate and preprocess user query for retrieval.

    Raises QueryValidationError if query is invalid or empty.
    """
    if question is None:
        raise QueryValidationError("Question cannot be None.")

    # Strip and collapse internal whitespace
    cleaned = _WHITESPACE_RE.sub(" ", question).strip()

    if not cleaned:
        raise QueryValidationError("Question cannot be empty or whitespace only.")

    settings = get_settings()
    eff_max_len = max_length or getattr(settings, "RAG_MAX_QUESTION_LENGTH", 4000)

    if len(cleaned) > eff_max_len:
        raise QueryValidationError(
            f"Question exceeds maximum allowed length of {eff_max_len} characters (got {len(cleaned)})."
        )

    # Normalize conversational deictic pronouns like 'staying here' to bridge semantic gap in embeddings & BM25
    cleaned = _DEICTIC_RE.sub(r"\1 at this hotel / property", cleaned)

    # Query expansion is disabled by default to avoid semantic drift and unnecessary LLM calls
    if enable_expansion:
        logger.debug("Query expansion requested (stub enabled).")

    return cleaned

