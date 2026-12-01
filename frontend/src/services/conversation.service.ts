import { apiClient } from "./api-client";
import {
  ConversationListResponse,
  ConversationSummary,
} from "@/types/conversation";

export const conversationService = {
  async listConversations(limit = 50, offset = 0): Promise<ConversationListResponse> {
    const res = await apiClient.get<ConversationListResponse>("/conversations", {
      params: { limit, offset },
    });
    return res.data;
  },

  async getConversation(sessionId: string): Promise<ConversationSummary> {
    const res = await apiClient.get<ConversationSummary>(`/conversations/${sessionId}`);
    return res.data;
  },

  async deleteConversation(sessionId: string): Promise<{ message: string; id: string }> {
    const res = await apiClient.delete<{ message: string; id: string }>(
      `/conversations/${sessionId}`
    );
    return res.data;
  },

  async createConversation(data?: {
    title?: string;
    origin_domain?: string;
  }): Promise<ConversationSummary> {
    const res = await apiClient.post<ConversationSummary>("/conversations", data || {});
    return res.data;
  },
};
