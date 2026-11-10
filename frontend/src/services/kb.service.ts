import { apiClient } from "./api-client";
import { KnowledgeBase, KnowledgeBaseListResponse } from "@/types/kb";

export const kbService = {
  async listKnowledgeBases(): Promise<KnowledgeBaseListResponse> {
    const res = await apiClient.get<KnowledgeBaseListResponse>("/knowledge-bases");
    return res.data;
  },

  async getKnowledgeBase(kbId: string): Promise<KnowledgeBase> {
    const res = await apiClient.get<KnowledgeBase>(`/knowledge-bases/${kbId}`);
    return res.data;
  },

  async createKnowledgeBase(name: string): Promise<KnowledgeBase> {
    const res = await apiClient.post<KnowledgeBase>("/knowledge-bases", { name });
    return res.data;
  },
};

