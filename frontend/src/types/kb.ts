export interface KnowledgeBase {
  id: string;
  tenant_id: string;
  name: string;
  status: "active" | "archived" | string;
  created_at: string;
  document_count?: number;
}

export interface KnowledgeBaseListResponse {
  items: KnowledgeBase[];
  total: number;
}

