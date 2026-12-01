import { apiClient } from "./api-client";
import {
  AuthMeResponse,
  CsrfResponse,
  LogoutResponse,
  Tenant,
  WorkspaceMember,
  WorkspaceMembersResponse,
} from "@/types/auth";

export const authService = {
  async getCsrfToken(): Promise<CsrfResponse> {
    const res = await apiClient.get<CsrfResponse>("/auth/csrf");
    return res.data;
  },

  async login(email: string, password: string): Promise<AuthMeResponse> {
    const res = await apiClient.post<AuthMeResponse>("/auth/login", {
      email,
      password,
    });
    return res.data;
  },

  async register(email: string, password: string): Promise<AuthMeResponse> {
    const res = await apiClient.post<AuthMeResponse>("/auth/register", {
      email,
      password,
    });
    return res.data;
  },

  async refresh(): Promise<AuthMeResponse> {
    const res = await apiClient.post<AuthMeResponse>("/auth/refresh", {});
    return res.data;
  },

  async logout(): Promise<LogoutResponse> {
    const res = await apiClient.post<LogoutResponse>("/auth/logout", {});
    return res.data;
  },

  async logoutAll(): Promise<LogoutResponse> {
    const res = await apiClient.post<LogoutResponse>("/auth/logout-all", {});
    return res.data;
  },

  async createTenant(name: string, slug?: string): Promise<{
    tenant_id: string;
    name: string;
    slug: string;
    status: string;
    is_owner: boolean;
    owner_id: string;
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

  async updateWorkspace(name: string): Promise<Tenant> {
    const res = await apiClient.put<Tenant>("/tenants/current", { name });
    return res.data;
  },

  async listMembers(): Promise<WorkspaceMembersResponse> {
    const res = await apiClient.get<WorkspaceMembersResponse>("/tenants/current/members");
    return res.data;
  },

  async addMember(email: string): Promise<WorkspaceMember> {
    const res = await apiClient.post<WorkspaceMember>("/tenants/current/members", {
      email,
    });
    return res.data;
  },

  async transferOwnership(
    tenantId: string,
    payload: { new_owner_id?: string; new_owner_email?: string }
  ): Promise<{ tenant_id: string; owner_id: string; message: string }> {
    const res = await apiClient.post(
      `/tenants/${tenantId}/transfer-ownership`,
      payload
    );
    return res.data;
  },

  async deleteWorkspace(
    tenantId: string
  ): Promise<{ id: string; message: string }> {
    const res = await apiClient.delete(`/tenants/${tenantId}`);
    return res.data;
  },
};
