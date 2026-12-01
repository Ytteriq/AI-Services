export interface WidgetSettings {
  id: string;
  tenant_id: string;
  website_name: string;
  website_url: string;
  widget_key: string;
  authorized_domains: string[];
  chatbot_name: string;
  business_name: string;
  welcome_message: string;
  primary_color: string;
  chat_button_color: string;
  position: "bottom-right" | "bottom-left";
  window_width: number;
  window_height: number;
  logo_url?: string | null;
  avatar_url?: string | null;
  show_sources: boolean;
  knowledge_base_id?: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface WidgetSettingsUpdateRequest {
  website_name?: string;
  website_url?: string;
  authorized_domains?: string[];
  chatbot_name?: string;
  business_name?: string;
  welcome_message?: string;
  primary_color?: string;
  chat_button_color?: string;
  position?: "bottom-right" | "bottom-left";
  window_width?: number;
  window_height?: number;
  show_sources?: boolean;
  knowledge_base_id?: string | null;
  is_active?: boolean;
}

export interface DailyWidgetMetric {
  date: string;
  conversations: number;
  questions: number;
}

export interface TopQuestionItem {
  question: string;
  count: number;
}

export interface WidgetAnalytics {
  total_conversations: number;
  total_questions: number;
  avg_latency_ms: number;
  activity_trend: {
    date: string;
    conversations: number;
    questions: number;
  }[];
  top_questions: TopQuestionItem[];
}
