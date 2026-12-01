import { apiClient } from "./api-client";
import {
  DataSource,
  DocumentUploadResponse,
  IngestionJob,
  SourceListResponse,
  SourcePageSummary,
  WebsiteCrawlStatusResponse,
  WebsiteSubmitRequest,
} from "@/types/document";

export const documentService = {
  async listSources(kbId?: string): Promise<SourceListResponse> {
    const url = kbId ? `/sources?kb_id=${kbId}` : "/sources";
    const res = await apiClient.get<SourceListResponse>(url);
    return res.data;
  },

  async getSource(sourceId: string): Promise<DataSource> {
    const res = await apiClient.get<DataSource>(`/sources/${sourceId}`);
    return res.data;
  },

  async deleteSource(sourceId: string): Promise<{ message?: string }> {
    const res = await apiClient.delete<{ message?: string }>(`/sources/${sourceId}`);
    return res.data;
  },

  async uploadDocument(
    kbId: string,
    file: File,
    onProgress?: (progressPercent: number) => void
  ): Promise<DocumentUploadResponse> {
    const formData = new FormData();
    formData.append("file", file);

    const res = await apiClient.post<DocumentUploadResponse>(
      `/knowledge-bases/${kbId}/documents`,
      formData,
      {
        headers: {
          "Content-Type": "multipart/form-data",
        },
        onUploadProgress: (progressEvent) => {
          if (progressEvent.total && onProgress) {
            const percentCompleted = Math.round(
              (progressEvent.loaded * 100) / progressEvent.total
            );
            onProgress(percentCompleted);
          }
        },
      }
    );
    return res.data;
  },

  async scrapeWebsite(
    kbId: string,
    req: WebsiteSubmitRequest
  ): Promise<{ source_id: string; job_id: string; status: string; message: string }> {
    const res = await apiClient.post<{
      source_id: string;
      job_id: string;
      status: string;
      message: string;
    }>(`/knowledge-bases/${kbId}/websites`, req);
    return res.data;
  },

  async getCrawlStatus(sourceId: string): Promise<WebsiteCrawlStatusResponse> {
    const res = await apiClient.get<WebsiteCrawlStatusResponse>(`/sources/${sourceId}/crawl-status`);
    return res.data;
  },

  async listPages(sourceId: string): Promise<{ items: SourcePageSummary[]; total: number }> {
    const res = await apiClient.get<{ items: SourcePageSummary[]; total: number }>(`/sources/${sourceId}/pages`);
    return res.data;
  },

  async deletePage(sourceId: string, pageId: string): Promise<void> {
    await apiClient.delete(`/sources/${sourceId}/pages/${pageId}`);
  },

  async refreshWebsite(sourceId: string): Promise<{ source_id: string; job_id: string; status: string; message: string }> {
    const res = await apiClient.post<{
      source_id: string;
      job_id: string;
      status: string;
      message: string;
    }>(`/sources/${sourceId}/refresh`);
    return res.data;
  },

  async getJob(jobId: string): Promise<IngestionJob> {
    const res = await apiClient.get<IngestionJob>(`/ingestion-jobs/${jobId}`);
    return res.data;
  },
};
