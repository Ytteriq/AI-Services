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
from app.services.rag.llm_client import get_groq_client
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


def generate_answer(
    question: str,
    context: BoundedContext,
    model_name: Optional[str] = None,
    max_tokens: int = 1024,
    temperature: float = 0.0,
) -> LLMGenerationOutput:
    """
    Generate an answer using Groq with grounded prompts.
    If context has no chunks, returns NO_INFO_RESPONSE without calling LLM.
    """
    settings = get_settings()
    eff_model = model_name or settings.LLM_MODEL
    sources = format_source_references(context.included_chunks)

    # 1. Guard against empty context: do not hallucinate
    if not context.included_chunks or not context.context_text.strip():
        logger.info("Empty context for question '%s'. Returning no-info response directly.", question)
        return LLMGenerationOutput(
            answer=NO_INFO_RESPONSE,
            sources=[],
            llm_model=eff_model,
            is_sufficient=False,
            latency_ms=0.0,
        )

    # 2. Build chat messages
    messages = build_chat_messages(question=question, context_text=context.context_text)

    # 3. Call Groq
    client = get_groq_client()
    start_ts = time.monotonic()
    try:
        response = client.chat.completions.create(
            model=eff_model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        latency_ms = (time.monotonic() - start_ts) * 1000.0

        content = response.choices[0].message.content or ""
        usage = response.usage
        prompt_tokens = usage.prompt_tokens if usage else None
        completion_tokens = usage.completion_tokens if usage else None
        total_tokens = usage.total_tokens if usage else None

        return LLMGenerationOutput(
            answer=content.strip(),
            sources=sources,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            latency_ms=latency_ms,
            llm_model=eff_model,
            is_sufficient=True,
        )
    except Exception as exc:
        latency_ms = (time.monotonic() - start_ts) * 1000.0
        logger.error("LLM answer generation failed: %s", exc)
        raise RuntimeError(f"LLM answer generation failed: {exc}") from exc

