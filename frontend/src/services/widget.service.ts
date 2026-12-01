import { apiClient } from "./api-client";
import {
  WidgetAnalytics,
  WidgetSettings,
  WidgetSettingsUpdateRequest,
} from "@/types/widget";

export const widgetService = {
  async getSettings(): Promise<WidgetSettings> {
    const res = await apiClient.get<WidgetSettings>("/widget/settings");
    return res.data;
  },

  async updateSettings(
    payload: WidgetSettingsUpdateRequest
  ): Promise<WidgetSettings> {
    const res = await apiClient.put<WidgetSettings>("/widget/settings", payload);
    return res.data;
  },

  async regenerateKey(): Promise<{ widget_key: string; message: string }> {
    const res = await apiClient.post<{ widget_key: string; message: string }>(
      "/widget/regenerate-key"
    );
    return res.data;
  },

  async getAnalytics(): Promise<WidgetAnalytics> {
    const res = await apiClient.get<WidgetAnalytics>("/widget/analytics");
    return res.data;
  },
};

