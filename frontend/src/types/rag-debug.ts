export interface DebugChunk {
  chunk_id: string;
  source_id: string;
  source_name: string;
  source_type: string;
  chunk_index: number;
  page_number?: number | null;
  text: string;
  score?: number | null;
  dense_score?: number | null;
  sparse_score?: number | null;
  rrf_score?: number | null;
  reranker_score?: number | null;
  dense_rank?: number | null;
  sparse_rank?: number | null;
  is_fallback?: boolean;
}

export interface StageDense {
  count: number;
  latency_ms: number;
  candidates: DebugChunk[];
}

export interface StageSparse {
  count: number;
  latency_ms: number;
  candidates: DebugChunk[];
}

export interface StageFusion {
  count: number;
  latency_ms: number;
  candidates: DebugChunk[];
}

export interface StageRerank {
  applied: boolean;
  latency_ms: number;
  candidates: DebugChunk[];
}

export interface StageContext {
  included_chunks_count: number;
  total_characters: number;
  estimated_tokens: number;
  truncated: boolean;
  context_text: string;
}

export interface StageLLM {
  model: string;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  total_tokens: number | null;
  latency_ms: number;
  answer: string;
}

export interface RAGDebugResponse {
  question: string;
  normalized_query: string;
  stages: {
    dense: StageDense;
    sparse: StageSparse;
    fusion: StageFusion;
    rerank: StageRerank;
    context: StageContext;
    llm: StageLLM;
  };
  answer: string;
  sources: Array<{
    document_id: string;
    filename?: string | null;
    source_type?: string | null;
    chunk_index?: number | null;
    page_number?: number | null;
    relevance_score?: number | null;
    snippet?: string | null;
  }>;
  total_latency_ms: number;
  request_id: string;
}

