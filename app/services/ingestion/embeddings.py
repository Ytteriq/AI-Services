"""
app/services/ingestion/embeddings.py – SentenceTransformers embedding service.

Model: sentence-transformers/all-MiniLM-L6-v2 (384 dimensions)
Features:
- Singleton model instance loaded once per worker/process.
- Batched embedding generation (default 32 chunks).
- Normalization enabled (compatible with Cosine distance).
- Validates 384 dimensions and finite float values.
- Preserves exact 1:1 index mapping between input chunks and vectors.
"""

from __future__ import annotations

import logging
import math
from typing import List, Optional

from sentence_transformers import SentenceTransformer

from app.config import get_settings

logger = logging.getLogger(__name__)

_embedding_model: Optional[SentenceTransformer] = None


def reset_embedding_model() -> None:
    """Reset cached embedding model instance (for testing)."""
    global _embedding_model
    _embedding_model = None


def get_embedding_model() -> SentenceTransformer:
    """Return the singleton SentenceTransformer model, initialized on first use."""
    global _embedding_model
    if _embedding_model is not None:
        return _embedding_model

    settings = get_settings()
    model_name = settings.EMBEDDING_MODEL

    logger.info("Loading SentenceTransformer model '%s'...", model_name)
    try:
        model = SentenceTransformer(model_name)
        _embedding_model = model
        logger.info("SentenceTransformer model '%s' loaded successfully.", model_name)
        return _embedding_model
    except Exception as exc:
        logger.error("Failed to load embedding model '%s': %s", model_name, exc)
        raise RuntimeError(f"Could not initialize embedding model: {exc}") from exc


def generate_embeddings(
    texts: List[str],
    batch_size: Optional[int] = None,
    normalize: bool = True,
) -> List[List[float]]:
    """
    Generate 384-dimensional embeddings for a list of texts in batches.
    Validates output vectors and guarantees 1:1 mapping with inputs.
    """
    if not texts:
        return []

    settings = get_settings()
    eff_batch_size = batch_size or settings.EMBEDDING_BATCH_SIZE
    expected_dim = settings.EMBEDDING_DIMENSION
    model = get_embedding_model()

    # Sanitise texts: replace empty or whitespace-only with placeholder to preserve index mapping
    clean_texts = [t if (t and t.strip()) else "empty" for t in texts]

    all_embeddings: List[List[float]] = []

    # Process in batches to limit memory usage
    total = len(clean_texts)
    for start_idx in range(0, total, eff_batch_size):
        batch = clean_texts[start_idx : start_idx + eff_batch_size]
        try:
            # encode returns numpy array
            batch_vectors = model.encode(
                batch,
                batch_size=len(batch),
                normalize_embeddings=normalize,
                show_progress_bar=False,
            )

            for vec in batch_vectors:
                vec_list = [float(x) for x in vec]
                # Validate dimension
                if len(vec_list) != expected_dim:
                    raise ValueError(
                        f"Embedding dimension error: expected {expected_dim}, got {len(vec_list)}"
                    )
                # Validate finite values
                if not all(math.isfinite(x) for x in vec_list):
                    raise ValueError("Embedding contains non-finite values (NaN or Inf).")

                all_embeddings.append(vec_list)

        except Exception as exc:
            logger.error(
                "Embedding generation failed for batch %d to %d: %s",
                start_idx,
                start_idx + len(batch),
                exc,
            )
            raise RuntimeError(f"Embedding generation failed: {exc}") from exc

    if len(all_embeddings) != len(texts):
        raise RuntimeError(
            f"Embedding count mismatch: input {len(texts)} != output {len(all_embeddings)}"
        )

    return all_embeddings


def generate_query_embedding(query: str, normalize: bool = True) -> List[float]:
    """Generate a single 384-dimensional embedding for a retrieval search query."""
    if not query or not query.strip():
        raise ValueError("Search query cannot be empty.")
    embeddings = generate_embeddings([query.strip()], batch_size=1, normalize=normalize)
    return embeddings[0]
