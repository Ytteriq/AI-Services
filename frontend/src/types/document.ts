export type SourceStatus = "pending" | "processing" | "ready" | "completed" | "failed" | "deleting";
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
  status: "pending" | "queued" | "processing" | "completed" | "failed";
  progress?: number;
  error_message?: string | null;
  created_at: string;
  updated_at: string;
}

export interface SourcePageSummary {
  id: string;
  page_url: string;
  final_url?: string | null;
  title?: string | null;
  status: "pending" | "completed" | "failed" | "skipped";
  error_message?: string | null;
  crawled_at?: string | null;
  created_at: string;
}

export interface WebsiteCrawlStatusResponse {
  source_id: string;
  knowledge_base_id: string;
  source_url: string;
  status: string;
  job_id?: string | null;
  job_status?: string | null;
  pages_discovered: number;
  pages_completed: number;
  pages_failed: number;
  pages_skipped: number;
  error_message?: string | null;
  created_at: string;
  updated_at: string;
  pages: SourcePageSummary[];
}

export interface WebsiteSubmitRequest {
  url: string;
  crawl_entire_website?: boolean;
  max_pages?: number;
  max_depth?: number;
  include_subpages?: boolean;
  respect_robots_txt?: boolean;
}
