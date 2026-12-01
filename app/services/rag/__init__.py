"""
app/services/rag – Retrieval-Augmented Generation (RAG) pipeline package.
"""

from app.services.rag.context_builder import BoundedContext, build_context
from app.services.rag.context_service import ContextProcessor, ProcessedContext, process_context
from app.services.rag.dense_retriever import retrieve_dense_chunks
from app.services.rag.fusion import FusedChunk, reciprocal_rank_fusion
from app.services.rag.intent_classifier import QueryIntent, ResponseMode, classify_query_intent
from app.services.rag.llm_client import generate_groq_answer, get_groq_client, verify_model_accessible
from app.services.rag.llm_service import LLMGenerationOutput, generate_answer
from app.services.rag.orchestrator import answer_question
from app.services.rag.prompt_builder import build_chat_messages, build_prompts
from app.services.rag.query_processor import process_query
from app.services.rag.reranker import RerankedChunk, get_reranker, rerank_chunks
from app.services.rag.rrf import fuse_rankings
from app.services.rag.source_formatter import format_source_references
from app.services.rag.sparse_retriever import retrieve_sparse_bm25_chunks

__all__ = [
    "BoundedContext",
    "ContextProcessor",
    "FusedChunk",
    "HybridRetrievalResult",
    "LLMGenerationOutput",
    "ProcessedContext",
    "QueryIntent",
    "RerankedChunk",
    "ResponseMode",
    "answer_question",
    "build_chat_messages",
    "build_context",
    "build_prompts",
    "classify_query_intent",
    "format_source_references",
    "fuse_rankings",
    "generate_answer",
    "generate_groq_answer",
    "get_groq_client",
    "get_reranker",
    "process_context",
    "process_query",
    "reciprocal_rank_fusion",
    "rerank_chunks",
    "retrieve_dense_chunks",
    "retrieve_hybrid",
    "retrieve_sparse_bm25_chunks",
    "verify_model_accessible",
]

