export type UsageWarningLevel = "none" | "warning" | "critical" | "exceeded";

export interface CurrentUsage {
  tenant_id: string;
  plan_tier: string;
  billing_period: string;
  period_start: string;
  period_end: string;
  next_reset_date: string;
  messages_used: number;
  monthly_limit: number;
  remaining_messages: number;
  usage_percentage: number;
  is_limit_reached: boolean;
  warning_level: UsageWarningLevel;
  warning_threshold?: number | null;
  warning_message?: string | null;
  updated_at?: string | null;
}

export interface MonthlyUsageHistoryItem {
  id: string;
  billing_period: string;
  period_start: string;
  period_end: string;
  messages_used: number;
  monthly_limit: number;
  remaining_messages: number;
  usage_percentage: number;
  is_limit_reached: boolean;
  created_at: string;
  updated_at: string;
}

export interface UsageHistoryResponse {
  items: MonthlyUsageHistoryItem[];
  total: number;
  plan_tier: string;
  current_monthly_limit: number;
  next_reset_date: string;
}

export interface UsageLimitsResponse {
  tenant_id: string;
  plan_tier: string;
  monthly_limit: number;
  billing_period: string;
  period_start: string;
  next_reset_date: string;
  available_plans: Record<string, number | null>;
}
