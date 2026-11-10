export interface User {
  id: string;
  email: string;
}

export interface Tenant {
  id: string;
  name: string;
  slug: string;
  status: string;
  role: "owner" | "admin" | "member";
}

export interface AuthMeResponse {
  user: User;
  tenant: Tenant | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
}

