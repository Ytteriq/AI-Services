import { apiClient } from "./api-client";
import { AuthMeResponse, TokenResponse } from "@/types/auth";

export const authService = {
  async login(email: string, password: string): Promise<TokenResponse> {
    const res = await apiClient.post<TokenResponse>("/auth/login", {
      email,
      password,
    });
    return res.data;
  },

  async register(email: string, password: string): Promise<TokenResponse> {
    const res = await apiClient.post<TokenResponse>("/auth/register", {
      email,
      password,
    });
    return res.data;
  },

  async createTenant(name: string, slug?: string): Promise<{
    tenant_id: string;
    name: string;
    slug: string;
    role: string;
  }> {
    const res = await apiClient.post("/tenants", {
      name,
      slug: slug || name.toLowerCase().replace(/[^a-z0-9]/g, "-"),
    });
    return res.data;
  },

  async getMe(): Promise<AuthMeResponse> {
    const res = await apiClient.get<AuthMeResponse>("/auth/me");
    return res.data;
  },
};

