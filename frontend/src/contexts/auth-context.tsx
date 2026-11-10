"use client";

import React, {
  createContext,
  useContext,
  useEffect,
  useState,
  useCallback,
} from "react";
import { useRouter, usePathname } from "next/navigation";
import { Tenant, User } from "@/types/auth";
import { authService } from "@/services/auth.service";
import { toast } from "sonner";

interface AuthContextType {
  user: User | null;
  tenant: Tenant | null;
  token: string | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  login: (email: string, pass: string) => Promise<void>;
  register: (
    email: string,
    pass: string,
    organizationName?: string
  ) => Promise<void>;
  createOrganization: (name: string, slug?: string) => Promise<void>;
  logout: () => void;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [tenant, setTenant] = useState<Tenant | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const router = useRouter();
  const pathname = usePathname();

  const refreshUser = useCallback(async () => {
    const savedToken = localStorage.getItem("rag_auth_token");
    if (!savedToken) {
      setUser(null);
      setTenant(null);
      setToken(null);
      setIsLoading(false);
      return;
    }
    setToken(savedToken);
    try {
      const data = await authService.getMe();
      setUser(data.user);
      setTenant(data.tenant);
    } catch {
      localStorage.removeItem("rag_auth_token");
      setUser(null);
      setTenant(null);
      setToken(null);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  // Route protection
  useEffect(() => {
    if (isLoading) return;

    const isAuthPage =
      pathname?.startsWith("/login") || pathname?.startsWith("/register");

    if (!token && !isAuthPage) {
      router.push("/login");
    } else if (token && isAuthPage) {
      router.push("/dashboard");
    }
  }, [isLoading, token, pathname, router]);

  const login = async (email: string, pass: string) => {
    setIsLoading(true);
    try {
      const tokenRes = await authService.login(email, pass);
      localStorage.setItem("rag_auth_token", tokenRes.access_token);
      setToken(tokenRes.access_token);
      const me = await authService.getMe();
      setUser(me.user);
      setTenant(me.tenant);
      toast.success("Welcome back!", {
        description: me.tenant
          ? `Signed in to ${me.tenant.name}`
          : `Signed in as ${me.user.email}`,
      });
      router.push("/dashboard");
    } catch (err: unknown) {
      const msg =
        err instanceof Error ? err.message : "Failed to sign in. Please verify credentials.";
      toast.error("Sign in failed", { description: msg });
      throw err;
    } finally {
      setIsLoading(false);
    }
  };

  const register = async (
    email: string,
    pass: string,
    organizationName?: string
  ) => {
    setIsLoading(true);
    try {
      const tokenRes = await authService.register(email, pass);
      localStorage.setItem("rag_auth_token", tokenRes.access_token);
      setToken(tokenRes.access_token);

      if (organizationName?.trim()) {
        await authService.createTenant(organizationName.trim());
      }

      const me = await authService.getMe();
      setUser(me.user);
      setTenant(me.tenant);
      toast.success("Account created successfully!");
      router.push("/dashboard");
    } catch (err: unknown) {
      const msg =
        err instanceof Error ? err.message : "Registration failed.";
      toast.error("Registration failed", { description: msg });
      throw err;
    } finally {
      setIsLoading(false);
    }
  };

  const createOrganization = async (name: string, slug?: string) => {
    try {
      await authService.createTenant(name, slug);
      await refreshUser();
      toast.success("Organization created successfully!");
    } catch (err: unknown) {
      const msg =
        err instanceof Error ? err.message : "Failed to create organization.";
      toast.error("Error", { description: msg });
      throw err;
    }
  };

  const logout = () => {
    localStorage.removeItem("rag_auth_token");
    setToken(null);
    setUser(null);
    setTenant(null);
    toast.info("Logged out", { description: "You have been signed out." });
    router.push("/login");
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        tenant,
        token,
        isLoading,
        isAuthenticated: !!token && !!user,
        login,
        register,
        createOrganization,
        logout,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}

