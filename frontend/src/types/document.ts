export type SourceStatus = "pending" | "processing" | "ready" | "failed" | "deleting";
export type SourceType = "document" | "website";

export interface DataSource {
  id?: string;
  source_id?: string;
  tenant_id: string;
  knowledge_base_id: string;
  source_type: SourceType;
  status: SourceStatus;
  original_filename?: string | null;
  source_url?: string | null;
  content_hash?: string | null;
  storage_path?: string | null;
  extracted_path?: string | null;
  error_message?: string | null;
  created_at: string;
  updated_at: string;
  page_count?: number;
  chunk_count?: number;
}

export interface SourceListResponse {
  items: DataSource[];
  total: number;
  limit: number;
  offset: number;
}

export interface DocumentUploadResponse {
  source_id: string;
  job_id: string;
  status: string;
  message: string;
}

export interface IngestionJob {
  id: string;
  source_id: string;
  tenant_id: string;
  status: "pending" | "processing" | "completed" | "failed";
  progress?: number;
  error_message?: string | null;
  created_at: string;
  updated_at: string;
}

