export interface RAGSourceReference {
  document_id: string;
  filename?: string | null;
  source_type?: string | null;
  chunk_index?: number | null;
  page_number?: number | null;
  relevance_score?: number | null;
  snippet?: string | null;
}

export interface RAGRetrievalMetadata {
  dense_candidates_count: number;
  sparse_candidates_count: number;
  fused_candidates_count: number;
  final_context_chunks_count: number;
  reranker_applied: boolean;
  reranker_fallback: boolean;
  dense_latency_ms: number;
  sparse_latency_ms: number;
  rerank_latency_ms: number;
  llm_latency_ms: number;
  total_latency_ms: number;
  llm_model: string;
  prompt_tokens?: number | null;
  completion_tokens?: number | null;
  total_tokens?: number | null;
}

export interface RAGChatResponse {
  answer: string;
  sources: RAGSourceReference[];
  retrieval_metadata: RAGRetrievalMetadata;
  request_id: string;
  session_id?: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  sources?: RAGSourceReference[];
  metadata?: RAGRetrievalMetadata;
  createdAt: Date;
  status?: "sending" | "done" | "error";
  errorMessage?: string;
}

