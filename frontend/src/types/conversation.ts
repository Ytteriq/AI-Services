export interface ConversationMessageItem {
  id: string;
  role: "user" | "assistant";
  text: string;
  time: string;
  created_at: string;
  sources?: any[] | null;
  latency_ms?: number | null;
}

export interface ConversationSummary {
  id: string;
  title: string;
  last_message: string;
  query_count: number;
  message_count: number;
  updated_at: string;
  created_at: string;
  kb_name: string;
  origin_domain?: string | null;
  visitor_id?: string | null;
  messages: ConversationMessageItem[];
}

export interface ConversationListResponse {
  items: ConversationSummary[];
  total: number;
}
