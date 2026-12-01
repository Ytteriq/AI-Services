export interface User {
  id: string;
  email: string;
}

export interface Tenant {
  id: string;
  name: string;
  slug: string;
  status: string;
  is_owner: boolean;
  owner_id?: string | null;
}

export interface WorkspaceMember {
  user_id: string;
  email: string;
  is_owner: boolean;
  joined_at: string;
}

export interface WorkspaceMembersResponse {
  items: WorkspaceMember[];
  total: number;
  owner_id?: string | null;
}

export interface AuthMeResponse {
  user: User;
  tenant: Tenant | null;
  csrf_token?: string;
}

export interface CsrfResponse {
  csrf_token: string;
}

export interface LogoutResponse {
  detail: string;
}
