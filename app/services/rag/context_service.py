"""
app/services/rag/context_service.py – Context Processing Layer for Multi-Tenant RAG.

Architecture Position:
  Hybrid Retrieval (Dense + Sparse + RRF)
              |
              v
  Cross-Encoder Reranker
              |
              v
  --> [CONTEXT PROCESSING LAYER] <--
        1. Multi-Tenant Security Verification
        2. Relevance Filtering (Logit-aware, non-destructive fallback)
        3. Exact Duplicate & Near-Redundancy Removal (Condition-preserving)
        4. Complementary Information Preservation (Maximal Marginal Relevance)
        5. Token Budget Management & Structured Context Construction
              |
              v
  Groq LLM Answer Generation

Design Principles:
- Multi-Tenant Isolation: Strictly drops chunks from mismatched tenants.
- Condition Preservation: Chunks with differing prices, times, dates, or exceptions
  are NEVER discarded as redundant, even if they share high semantic overlap.
- Complementary Diversity: Balances query relevance against semantic novelty so
  broad questions retain distinct key facts (breakfast, wifi, room service, policies).
- Zero Extra Model Calls: Uses fast, vectorized / n-gram token operations and tiktoken,
  introducing sub-millisecond overhead.
"""

from __future__ import annotations

import hashlib
import logging
import re
import time
import uuid
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional, Set, Tuple

from app.config import get_settings
from app.services.rag.context_builder import BoundedContext

logger = logging.getLogger(__name__)

# Fast tokenizer initialization with fallback
_tiktoken_encoder = None
try:
    import tiktoken

    _tiktoken_encoder = tiktoken.get_encoding("cl100k_base")
except Exception:
    _tiktoken_encoder = None


def estimate_tokens(text: str) -> int:
    """
    Estimate token count for a text string using BPE tokenizer or character ratio.
    """
    if not text:
        return 0
    if _tiktoken_encoder is not None:
        try:
            return len(_tiktoken_encoder.encode(text, disallowed_special=()))
        except Exception:
            pass
    return max(1, int(len(text) / 3.8))


@dataclass
class ProcessedContext(BoundedContext):
    """
    Extends BoundedContext with granular context-processing diagnostics.
    Fully compatible with existing generate_answer and prompt_builder.
    """

    relevance_filtered_count: int = 0
    duplicates_removed_count: int = 0
    complementary_selected_count: int = 0
    context_processing_latency_ms: float = 0.0
    processing_metadata: Dict[str, Any] = field(default_factory=dict)


# Regex patterns for normalization and condition extraction
_NORM_RE = re.compile(r"[^\w\s]", re.UNICODE)
_WHITESPACE_RE = re.compile(r"\s+")
_NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?\b")
_TIME_RE = re.compile(r"\b\d{1,2}(?::\d{2})?\s*(?:am|pm)\b", re.IGNORECASE)
_MONEY_RE = re.compile(r"[\$€£]|(?:usd|eur|gbp|inr)\b", re.IGNORECASE)
_CONDITION_KEYWORDS = {
    "free",
    "fee",
    "charge",
    "cancel",
    "cancellation",
    "refund",
    "refundable",
    "non-refundable",
    "penalty",
    "deposit",
    "requires",
    "required",
    "minimum",
    "maximum",
    "min",
    "max",
    "except",
    "unless",
    "only",
    "prior",
    "before",
    "after",
    "suite",
    "standard",
    "deluxe",
    "tier",
    "weekday",
    "weekend",
    "hours",
    "days",
}


def normalize_text_for_hashing(text: str) -> str:
    """Strip punctuation and extra whitespace for exact duplicate hash detection."""
    clean = _NORM_RE.sub(" ", text.lower())
    return _WHITESPACE_RE.sub(" ", clean).strip()


_STOPWORDS = {
    "is", "from", "to", "in", "the", "and", "between", "of", "a", "an", "on", "at",
    "for", "with", "are", "by", "this", "that", "these", "those", "our", "all", "be",
    "will", "can", "has", "have", "had", "been", "we", "you", "they", "it"
}


def tokenize_content_words(text: str) -> Set[str]:
    """Tokenize lowercase alphanumeric content words, removing common stop words."""
    words = re.findall(r"\b\w{2,}\b", text.lower())
    return set(w for w in words if w not in _STOPWORDS)


def tokenize_words(text: str) -> Set[str]:
    """Tokenize lowercase alphanumeric words for fast set-based similarity."""
    return set(re.findall(r"\b\w{2,}\b", text.lower()))


def calculate_semantic_similarity(
    text_a: str,
    text_b: str,
    tokens_a: Optional[Set[str]] = None,
    tokens_b: Optional[Set[str]] = None,
) -> float:
    """
    Compute fast semantic overlap combining content-word overlap coefficient
    and sequence character ratio without external model latency.
    """
    s_a = tokens_a if tokens_a is not None else tokenize_content_words(text_a)
    s_b = tokens_b if tokens_b is not None else tokenize_content_words(text_b)
    if not s_a or not s_b:
        return 0.0

    intersection = len(s_a.intersection(s_b))
    overlap = float(intersection) / float(min(len(s_a), len(s_b))) if min(len(s_a), len(s_b)) > 0 else 0.0
    seq_ratio = SequenceMatcher(None, text_a.lower(), text_b.lower()).ratio()
    return max(overlap, seq_ratio)


def normalize_time(s: str) -> str:
    """Normalize time string to standard format: e.g. 7 am -> 07:00am, 7:00 am -> 07:00am."""
    s_clean = s.lower().replace(" ", "")
    m = re.match(r"(\d{1,2})(?::(\d{2}))?(am|pm)", s_clean)
    if m:
        h, mn, ap = m.groups()
        mn_val = mn if mn else "00"
        return f"{int(h):02d}:{mn_val}{ap}"
    return s_clean


def extract_condition_markers(text: str) -> Dict[str, Any]:
    """
    Extract factual condition markers: numbers, times, currencies, and policy constraints.
    Two chunks that discuss the same topic but have different condition markers
    must NOT be considered duplicates.
    """
    text_clean = text.lower().replace("complimentary", "free")
    raw_times = _TIME_RE.findall(text_clean)
    times = set(normalize_time(t) for t in raw_times)

    # Strip time expressions before searching for standalone numbers
    text_without_times = _TIME_RE.sub(" ", text_clean)
    numbers = set(_NUMBER_RE.findall(text_without_times))

    # Policy constraint states
    is_non_refundable = "non-refundable" in text_clean or "non refundable" in text_clean
    has_penalty_or_fee = bool(re.search(r"\b(penalty|fee|charge|deposit)\b", text_clean))
    is_free_cancel = "free cancellation" in text_clean or ("free" in text_clean and "cancel" in text_clean)

    return {
        "times": times,
        "numbers": numbers,
        "is_non_refundable": is_non_refundable,
        "has_penalty_or_fee": has_penalty_or_fee,
        "is_free_cancel": is_free_cancel,
    }


def have_conflicting_conditions(text_a: str, text_b: str) -> bool:
    """
    Return True if chunk A and chunk B contain differing prices, times, numbers, or conditions.
    """
    ca = extract_condition_markers(text_a)
    cb = extract_condition_markers(text_b)

    # Differing times (e.g. 7:00 AM vs 6:00 AM, or 24 hours vs 48 hours)
    if ca["times"] and cb["times"] and ca["times"] != cb["times"]:
        return True

    # Differing standalone numbers (e.g. $10 vs $50, 1 night vs 2 nights, 48 hours vs 7 days)
    if ca["numbers"] and cb["numbers"] and ca["numbers"] != cb["numbers"]:
        return True

    # Free cancellation vs non-refundable / penalty fee
    if ca["is_free_cancel"] != cb["is_free_cancel"] and (
        ca["is_non_refundable"] or cb["is_non_refundable"] or ca["has_penalty_or_fee"] or cb["has_penalty_or_fee"]
    ):
        return True

    if ca["is_non_refundable"] != cb["is_non_refundable"]:
        return True

    if ca["has_penalty_or_fee"] != cb["has_penalty_or_fee"]:
        return True

    return False


class ContextProcessor:
    """
    Main Context Processing Service.
    Transforms raw reranked candidate chunks into an optimized, diverse,
    non-redundant, and token-bounded context for Groq answer generation.

    Configurable flags allow running in Simplified Mode (recommended for MS-MARCO
    cross-encoders with broad queries) or Advanced Mode (with semantic dedup, MMR,
    and logit cutoffs).
    """

    def __init__(
        self,
        min_relevance_score: Optional[float] = None,
        score_delta_limit: Optional[float] = None,
        similarity_threshold: Optional[float] = None,
        max_context_tokens: Optional[int] = None,
        max_chunks: Optional[int] = None,
        diversity_lambda: Optional[float] = None,
        enable_relevance_filtering: Optional[bool] = None,
        enable_score_delta_filtering: Optional[bool] = None,
        enable_semantic_dedup: Optional[bool] = None,
        enable_mmr: Optional[bool] = None,
        enable_exact_dedup: Optional[bool] = None,
    ):
        settings = get_settings()

        # Feature flags for stage toggling (disabled by default in simplified mode)
        self.enable_relevance_filtering = (
            enable_relevance_filtering
            if enable_relevance_filtering is not None
            else getattr(settings, "CONTEXT_RELEVANCE_FILTER_ENABLED", False)
        )
        if enable_score_delta_filtering is not None:
            self.enable_score_delta_filtering = enable_score_delta_filtering
        elif enable_relevance_filtering is not None:
            self.enable_score_delta_filtering = enable_relevance_filtering
        else:
            self.enable_score_delta_filtering = getattr(settings, "CONTEXT_SCORE_DELTA_FILTER_ENABLED", False)
        self.enable_semantic_dedup = (
            enable_semantic_dedup
            if enable_semantic_dedup is not None
            else getattr(settings, "CONTEXT_SEMANTIC_DEDUP_ENABLED", False)
        )
        self.enable_mmr = (
            enable_mmr
            if enable_mmr is not None
            else getattr(settings, "CONTEXT_MMR_ENABLED", False)
        )
        self.enable_exact_dedup = (
            enable_exact_dedup
            if enable_exact_dedup is not None
            else getattr(settings, "CONTEXT_EXACT_DEDUP_ENABLED", True)
        )

        self.min_relevance_score = (
            min_relevance_score
            if min_relevance_score is not None
            else getattr(settings, "CONTEXT_RELEVANCE_MIN_SCORE", -9.5)
        )
        self.score_delta_limit = (
            score_delta_limit
            if score_delta_limit is not None
            else getattr(settings, "CONTEXT_SCORE_DELTA_LIMIT", 7.5)
        )
        self.similarity_threshold = (
            similarity_threshold
            if similarity_threshold is not None
            else getattr(settings, "CONTEXT_SIMILARITY_THRESHOLD", 0.65)
        )
        self.max_context_tokens = (
            max_context_tokens
            if max_context_tokens is not None
            else getattr(settings, "RAG_CONTEXT_TOKEN_BUDGET", 2048)
        )
        self.max_chunks = (
            max_chunks
            if max_chunks is not None
            else getattr(settings, "CONTEXT_MAX_CHUNKS", 6)
        )
        self.diversity_lambda = (
            diversity_lambda
            if diversity_lambda is not None
            else getattr(settings, "CONTEXT_DIVERSITY_LAMBDA", 0.70)
        )

    # -----------------------------------------------------------------------
    # Step 1: Multi-Tenant Security & Relevance Filtering
    # -----------------------------------------------------------------------
    def filter_relevance(
        self,
        candidates: List[Any],
        expected_tenant_id: Optional[str | uuid.UUID] = None,
    ) -> Tuple[List[Any], int, int]:
        """
        Enforce tenant isolation and optionally remove irrelevant noise chunks.
        Returns:
            Tuple of (valid_candidates, dropped_relevance_count, rejected_tenant_count)
        """
        if not candidates:
            return [], 0, 0

        tenant_str = str(expected_tenant_id) if expected_tenant_id else None
        valid_tenant_candidates: List[Any] = []
        rejected_tenant_count = 0

        # 1. Tenant Security Verification (ALWAYS ENFORCED)
        for c in candidates:
            c_tenant = getattr(c, "tenant_id", None)
            if tenant_str and str(c_tenant) != tenant_str:
                rejected_tenant_count += 1
                logger.error(
                    "Security isolation breach prevented: chunk %s belongs to tenant %s (expected %s). Dropping.",
                    getattr(c, "chunk_id", "unknown"),
                    c_tenant,
                    tenant_str,
                )
                continue
            valid_tenant_candidates.append(c)

        if rejected_tenant_count > 0:
            logger.warning(
                "[Diagnostic] Chunks rejected by tenant validation: %d (tenant: %s)",
                rejected_tenant_count,
                tenant_str,
            )
        else:
            logger.debug("[Diagnostic] Chunks rejected by tenant validation: 0")

        if not valid_tenant_candidates:
            return [], 0, rejected_tenant_count

        # If relevance threshold and score delta filtering are DISABLED (Simplified Mode):
        # Preserve all valid tenant candidates in their exact reranker order!
        if not self.enable_relevance_filtering:
            logger.info(
                "[Diagnostic] Relevance filtering is DISABLED. Preserving all %d valid tenant chunks without score cutoff.",
                len(valid_tenant_candidates),
            )
            return valid_tenant_candidates, 0, rejected_tenant_count

        # Find maximum cross-encoder score among non-fallback candidates
        scored_values = [
            float(c.reranker_score)
            for c in valid_tenant_candidates
            if hasattr(c, "reranker_score") and c.reranker_score is not None
        ]
        max_score = max(scored_values) if scored_values else None

        # Absolute noise floor check
        if max_score is not None and max_score < self.min_relevance_score:
            logger.info(
                "[Diagnostic] Max reranker score %.2f < min_relevance_score %.2f. Dropping all %d candidates as noise.",
                max_score,
                self.min_relevance_score,
                len(valid_tenant_candidates),
            )
            return [], len(valid_tenant_candidates), rejected_tenant_count

        filtered: List[Any] = []
        dropped_count = 0

        for c in valid_tenant_candidates:
            score = getattr(c, "reranker_score", None)
            is_fallback = getattr(c, "is_fallback", False)

            if is_fallback or score is None:
                filtered.append(c)
                continue

            # Absolute floor check
            if score < -10.5:
                dropped_count += 1
                continue

            # Relative drop check (score delta filtering)
            if self.enable_score_delta_filtering and max_score is not None and (max_score - score) > self.score_delta_limit:
                dropped_count += 1
                continue

            filtered.append(c)

        logger.info(
            "[Diagnostic] Relevance filtering enabled: kept %d chunks, dropped %d chunks.",
            len(filtered),
            dropped_count,
        )
        return filtered, dropped_count, rejected_tenant_count

    # -----------------------------------------------------------------------
    # Step 2: Exact Duplicate & Redundancy Removal
    # -----------------------------------------------------------------------
    def remove_duplicates(self, candidates: List[Any]) -> Tuple[List[Any], int, int]:
        """
        Deduplicate identical and near-identical chunks.
        Always supports exact duplicate removal via normalized text hashing (SHA-256).
        Optionally supports semantic near-duplicate removal with condition preservation.

        Returns:
            Tuple of (deduped_candidates, exact_duplicates_count, semantic_duplicates_count)
        """
        if not candidates:
            return [], 0, 0

        seen_hashes: Set[str] = set()
        seen_token_sets: List[Tuple[Set[str], str]] = []  # (tokens, text)
        deduped: List[Any] = []
        exact_duplicates_count = 0
        semantic_duplicates_count = 0

        for c in candidates:
            raw_text = getattr(c, "text", "") or ""
            norm_text = normalize_text_for_hashing(raw_text)
            if not norm_text:
                continue

            # 1. Exact Normalized Text Hash Check (SHA-256)
            if self.enable_exact_dedup:
                text_hash = hashlib.sha256(norm_text.encode("utf-8")).hexdigest()
                if text_hash in seen_hashes:
                    exact_duplicates_count += 1
                    continue
                seen_hashes.add(text_hash)

            # 2. Near-Duplicate Semantic Overlap Check (Disabled in simplified mode)
            if self.enable_semantic_dedup:
                c_tokens = tokenize_content_words(raw_text)
                is_redundant = False

                for existing_tokens, existing_raw_text in seen_token_sets:
                    sim = calculate_semantic_similarity(raw_text, existing_raw_text, c_tokens, existing_tokens)
                    if sim >= self.similarity_threshold:
                        # High lexical/semantic overlap: verify if conditions/details differ
                        if not have_conflicting_conditions(raw_text, existing_raw_text):
                            is_redundant = True
                            break

                if is_redundant:
                    semantic_duplicates_count += 1
                    continue

                seen_token_sets.append((c_tokens, raw_text))

            deduped.append(c)

        logger.info(
            "[Diagnostic] Exact duplicates removed: %d (semantic duplicates removed: %d, kept: %d).",
            exact_duplicates_count,
            semantic_duplicates_count,
            len(deduped),
        )
        return deduped, exact_duplicates_count, semantic_duplicates_count

    # -----------------------------------------------------------------------
    # Step 3: Complementary Information Preservation (MMR Selection)
    # -----------------------------------------------------------------------
    def select_complementary_chunks(
        self,
        candidates: List[Any],
        question: str,
    ) -> List[Any]:
        """
        Select candidate subset.
        If MMR is enabled: applies Maximal Marginal Relevance diversity selection.
        If MMR is disabled (simplified mode): preserves reranker ordering and slices to max_chunks.
        """
        if not candidates or len(candidates) <= 1:
            return candidates

        # Target selection count
        k = min(self.max_chunks, len(candidates))

        if not self.enable_mmr:
            logger.info(
                "[Diagnostic] MMR diversity selection DISABLED. Preserving original reranker ordering for %d chunks.",
                k,
            )
            return candidates[:k]

        # MMR diversity algorithm
        logger.info(
            "[Diagnostic] MMR diversity selection ENABLED (lambda=%.2f, target_k=%d).",
            self.diversity_lambda,
            k,
        )
        candidate_tokens = [tokenize_content_words(getattr(c, "text", "")) for c in candidates]
        candidate_texts = [getattr(c, "text", "") for c in candidates]

        scores = []
        for c in candidates:
            score = getattr(c, "reranker_score", None)
            if score is None:
                score = getattr(c, "rrf_score", 0.0)
            scores.append(float(score))

        min_s = min(scores)
        max_s = max(scores)
        score_range = max_s - min_s if max_s > min_s else 1.0
        normalized_scores = [(s - min_s) / score_range for s in scores]

        selected_indices: List[int] = []
        remaining_indices = list(range(len(candidates)))

        first_idx = int(max(remaining_indices, key=lambda i: normalized_scores[i]))
        selected_indices.append(first_idx)
        remaining_indices.remove(first_idx)

        while len(selected_indices) < k and remaining_indices:
            best_idx = None
            best_mmr_score = -float("inf")

            for idx in remaining_indices:
                rel = normalized_scores[idx]
                tokens_curr = candidate_tokens[idx]
                text_curr = candidate_texts[idx]

                max_sim_to_selected = max(
                    calculate_semantic_similarity(
                        text_curr,
                        candidate_texts[sel],
                        tokens_curr,
                        candidate_tokens[sel],
                    )
                    for sel in selected_indices
                )

                mmr = (self.diversity_lambda * rel) - ((1.0 - self.diversity_lambda) * max_sim_to_selected)

                if mmr > best_mmr_score:
                    best_mmr_score = mmr
                    best_idx = idx

            if best_idx is not None:
                selected_indices.append(best_idx)
                remaining_indices.remove(best_idx)
            else:
                break

        return [candidates[i] for i in selected_indices]

    # -----------------------------------------------------------------------
    # Step 4: Token Budget Management & Structured Context Construction
    # -----------------------------------------------------------------------
    def build_structured_context(
        self,
        selected_chunks: List[Any],
    ) -> Tuple[str, List[Any], int, int, bool]:
        """
        Format selected chunks into clean [Source N] attribution blocks within the token budget.
        Preserves source metadata and reranker ordering.
        """
        if not selected_chunks:
            return "", [], 0, 0, False

        net_token_budget = max(50, self.max_context_tokens)

        context_blocks: List[str] = []
        included: List[Any] = []
        current_tokens = 0
        truncated = False

        for idx, chunk in enumerate(selected_chunks, start=1):
            src_name = getattr(chunk, "source_name", None) or "Document"
            doc_id = getattr(chunk, "source_id", "unknown")
            chunk_idx = getattr(chunk, "chunk_index", 0)
            page = getattr(chunk, "page_number", None)
            page_str = f" (Page {page})" if page is not None else ""
            heading = getattr(chunk, "section_heading", None)
            heading_str = f"\nSection: {heading}" if heading else ""
            text = (getattr(chunk, "text", "") or "").strip()

            block = (
                f"[Source {len(included) + 1}]\n"
                f"Document: {src_name}{page_str}\n"
                f"Source ID: {doc_id} | Chunk: {chunk_idx}{heading_str}\n"
                f"Content:\n{text}"
            )

            block_tokens = estimate_tokens(block)

            # Check token budget headroom
            if current_tokens + block_tokens > net_token_budget:
                remaining_tokens = max(0, net_token_budget - current_tokens)
                if not included and remaining_tokens >= 30:
                    char_limit = int(remaining_tokens * 3.5)
                    sliced_text = text[:char_limit].rstrip() + "..."
                    sliced_block = (
                        f"[Source 1]\n"
                        f"Document: {src_name}{page_str}\n"
                        f"Source ID: {doc_id} | Chunk: {chunk_idx}{heading_str}\n"
                        f"Content:\n{sliced_text}"
                    )
                    sliced_tokens = estimate_tokens(sliced_block)
                    context_blocks.append(sliced_block)
                    included.append(chunk)
                    current_tokens += sliced_tokens

                logger.info(
                    "[Diagnostic] Token budget reached (%d / %d tokens). Truncating context at %d chunks.",
                    current_tokens,
                    net_token_budget,
                    len(included),
                )
                truncated = True
                break

            context_blocks.append(block)
            included.append(chunk)
            current_tokens += block_tokens

        full_context_text = "\n\n".join(context_blocks)
        total_chars = len(full_context_text)
        total_tokens = estimate_tokens(full_context_text)

        logger.info(
            "[Diagnostic] Chunks selected for final context: %d. Final context token count: %d / %d tokens (chars: %d, truncated: %s).",
            len(included),
            total_tokens,
            net_token_budget,
            total_chars,
            truncated,
        )

        return full_context_text, included, total_chars, total_tokens, truncated

    # -----------------------------------------------------------------------
    # End-to-End Orchestrator Pipeline
    # -----------------------------------------------------------------------
    def process(
        self,
        candidates: List[Any],
        question: str = "",
        expected_tenant_id: Optional[str | uuid.UUID] = None,
    ) -> ProcessedContext:
        """
        Execute full context processing pipeline with diagnostic logging.
        """
        start_time = time.monotonic()
        logger.info(
            "[Diagnostic] Chunks received for context processing: %d for question: '%s' [tenant: %s]",
            len(candidates),
            question,
            expected_tenant_id,
        )

        # Step 1: Relevance & Tenant Isolation
        rel_chunks, dropped_relevance, rejected_tenant = self.filter_relevance(
            candidates=candidates,
            expected_tenant_id=expected_tenant_id,
        )

        # Step 2: Deduplication with Condition Preservation
        deduped_chunks, exact_dups, semantic_dups = self.remove_duplicates(candidates=rel_chunks)

        # Step 3: Selection (Reranker Order or MMR)
        diverse_chunks = self.select_complementary_chunks(
            candidates=deduped_chunks,
            question=question,
        )

        # Step 4: Token Budgeting & Structured Context
        (
            context_text,
            final_chunks,
            total_chars,
            estimated_tokens,
            truncated,
        ) = self.build_structured_context(selected_chunks=diverse_chunks)

        latency_ms = (time.monotonic() - start_time) * 1000.0

        metadata = {
            "initial_candidates_count": len(candidates),
            "rejected_tenant_count": rejected_tenant,
            "relevance_filtered_count": dropped_relevance,
            "exact_duplicates_removed_count": exact_dups,
            "semantic_duplicates_removed_count": semantic_dups,
            "duplicates_removed_count": exact_dups + semantic_dups,
            "complementary_selected_count": len(diverse_chunks),
            "final_context_chunks_count": len(final_chunks),
            "total_tokens": estimated_tokens,
            "truncated": truncated,
            "latency_ms": round(latency_ms, 2),
            "relevance_filtering_enabled": self.enable_relevance_filtering,
            "score_delta_filtering_enabled": self.enable_score_delta_filtering,
            "semantic_dedup_enabled": self.enable_semantic_dedup,
            "mmr_enabled": self.enable_mmr,
            "exact_dedup_enabled": self.enable_exact_dedup,
        }

        return ProcessedContext(
            context_text=context_text,
            included_chunks=final_chunks,
            total_characters=total_chars,
            estimated_tokens=estimated_tokens,
            truncated=truncated,
            relevance_filtered_count=dropped_relevance,
            duplicates_removed_count=exact_dups + semantic_dups,
            complementary_selected_count=len(diverse_chunks),
            context_processing_latency_ms=round(latency_ms, 2),
            processing_metadata=metadata,
        )


def process_context(
    candidates: List[Any],
    question: str = "",
    expected_tenant_id: Optional[str | uuid.UUID] = None,
    max_token_budget: Optional[int] = None,
    min_relevance_score: Optional[float] = None,
    score_delta_limit: Optional[float] = None,
    similarity_threshold: Optional[float] = None,
    max_chunks: Optional[int] = None,
    diversity_lambda: Optional[float] = None,
    enable_relevance_filtering: Optional[bool] = None,
    enable_score_delta_filtering: Optional[bool] = None,
    enable_semantic_dedup: Optional[bool] = None,
    enable_mmr: Optional[bool] = None,
    enable_exact_dedup: Optional[bool] = None,
) -> ProcessedContext:
    """
    Convenience functional interface to process candidate chunks through the Context Processing Layer.
    """
    processor = ContextProcessor(
        min_relevance_score=min_relevance_score,
        score_delta_limit=score_delta_limit,
        similarity_threshold=similarity_threshold,
        max_context_tokens=max_token_budget,
        max_chunks=max_chunks,
        diversity_lambda=diversity_lambda,
        enable_relevance_filtering=enable_relevance_filtering,
        enable_score_delta_filtering=enable_score_delta_filtering,
        enable_semantic_dedup=enable_semantic_dedup,
        enable_mmr=enable_mmr,
        enable_exact_dedup=enable_exact_dedup,
    )
    return processor.process(
        candidates=candidates,
        question=question,
        expected_tenant_id=expected_tenant_id,
    )
