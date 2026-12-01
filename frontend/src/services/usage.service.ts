import { apiClient } from "./api-client";
import {
  CurrentUsage,
  UsageHistoryResponse,
  UsageLimitsResponse,
} from "@/types/usage";

export const usageService = {
  async getCurrentUsage(): Promise<CurrentUsage> {
    const res = await apiClient.get<CurrentUsage>("/usage/current");
    return res.data;
  },

  async getUsageHistory(limit = 12, offset = 0): Promise<UsageHistoryResponse> {
    const res = await apiClient.get<UsageHistoryResponse>("/usage/history", {
      params: { limit, offset },
    });
    return res.data;
  },

  async getUsageLimits(): Promise<UsageLimitsResponse> {
    const res = await apiClient.get<UsageLimitsResponse>("/usage/limits");
    return res.data;
  },
};
