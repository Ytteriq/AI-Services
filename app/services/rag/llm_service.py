"""
app/services/rag/llm_service.py – LLM answer generation service.

Responsibilities:
- Executes grounded generation via Groq API.
- If context is empty, returns clean refusal without calling LLM.
- Captures token usage and latency.
- Independent of vector store details.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from app.config import get_settings
from app.schemas.rag import RAGSourceReference
from app.services.rag.context_builder import BoundedContext
from app.services.rag.intent_classifier import ResponseMode, classify_query_intent
from app.services.rag.llm_client import get_groq_client, strip_source_citations
from app.services.rag.prompt_builder import build_chat_messages
from app.services.rag.source_formatter import format_source_references

logger = logging.getLogger(__name__)

NO_INFO_RESPONSE = "I could not find enough information in the available knowledge base documents to answer this question."


@dataclass
class LLMGenerationOutput:
    answer: str
    sources: List[RAGSourceReference]
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    latency_ms: float = 0.0
    llm_model: str = ""
    is_sufficient: bool = True
    response_mode: str = "balanced"


def generate_answer(
    question: str,
    context: BoundedContext,
    model_name: Optional[str] = None,
    max_tokens: Optional[int] = None,
    temperature: float = 0.0,
    conversation_history: Optional[List[Dict[str, str]]] = None,
    response_mode: Optional[ResponseMode | str] = None,
) -> LLMGenerationOutput:
    """
    Generate an answer using Groq with grounded prompts and adaptive response length.
    If context has no chunks, returns NO_INFO_RESPONSE without calling LLM.
    """
    settings = get_settings()
    eff_model = model_name or settings.LLM_MODEL
    sources = format_source_references(context.included_chunks)

    # Classify intent mode and calibrate max_tokens
    if response_mode is not None:
        eff_mode = ResponseMode(response_mode) if isinstance(response_mode, str) else response_mode
        eff_max_tokens = max_tokens or (384 if eff_mode == ResponseMode.SHORT else (1024 if eff_mode == ResponseMode.DETAILED else 768))
    else:
        intent = classify_query_intent(question)
        eff_mode = intent.mode
        eff_max_tokens = max_tokens or intent.recommended_max_tokens

    # 1. Guard against empty context: do not hallucinate
    if not context.included_chunks or not context.context_text.strip():
        reason = f"No candidate chunks remained after context processing (included_chunks=0, context_text_len={len(context.context_text)})."
        logger.warning(
            "[Diagnostic] Insufficient-context fallback triggered for question '%s'. Reason: %s Returning refusal without calling LLM.",
            question,
            reason,
        )
        return LLMGenerationOutput(
            answer=NO_INFO_RESPONSE,
            sources=[],
            llm_model=eff_model,
            is_sufficient=False,
            latency_ms=0.0,
            response_mode=eff_mode.value,
        )

    # 2. Build chat messages with adaptive prompt instructions and conversation context
    messages = build_chat_messages(
        question=question,
        context_text=context.context_text,
        mode=eff_mode,
        conversation_history=conversation_history,
    )

    # 3. Call Groq
    client = get_groq_client()
    start_ts = time.monotonic()
    try:
        response = client.chat.completions.create(
            model=eff_model,
            messages=messages,
            temperature=temperature,
            max_tokens=eff_max_tokens,
        )
        latency_ms = (time.monotonic() - start_ts) * 1000.0

        raw_content = (response.choices[0].message.content or "").strip()
        cleaned_content = strip_source_citations(raw_content)
        usage = response.usage
        prompt_tokens = usage.prompt_tokens if usage else None
        completion_tokens = usage.completion_tokens if usage else None
        total_tokens = usage.total_tokens if usage else None

        return LLMGenerationOutput(
            answer=cleaned_content,
            sources=sources,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            latency_ms=latency_ms,
            llm_model=eff_model,
            is_sufficient=True,
            response_mode=eff_mode.value,
        )
    except Exception as exc:
        latency_ms = (time.monotonic() - start_ts) * 1000.0
        logger.error("LLM answer generation failed: %s", exc)
        raise RuntimeError(f"LLM answer generation failed: {exc}") from exc

