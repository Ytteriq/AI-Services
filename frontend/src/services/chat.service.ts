import { apiClient } from "./api-client";
import { RAGChatResponse } from "@/types/chat";
import { RAGDebugResponse } from "@/types/rag-debug";

export const chatService = {
  async askQuestion(
    question: string,
    knowledgeBaseId?: string,
    sessionId?: string
  ): Promise<RAGChatResponse> {
    const payload: { question: string; knowledge_base_id?: string; session_id?: string } = {
      question,
    };
    if (knowledgeBaseId) {
      payload.knowledge_base_id = knowledgeBaseId;
    }
    if (sessionId) {
      payload.session_id = sessionId;
    }
    const res = await apiClient.post<RAGChatResponse>("/chat", payload);
    return res.data;
  },

  async debugQuestion(
    question: string,
    knowledgeBaseId?: string
  ): Promise<RAGDebugResponse> {
    const payload: { question: string; knowledge_base_id?: string } = {
      question,
    };
    if (knowledgeBaseId) {
      payload.knowledge_base_id = knowledgeBaseId;
    }
    const res = await apiClient.post<RAGDebugResponse>("/chat/debug", payload);
    return res.data;
  },
};

