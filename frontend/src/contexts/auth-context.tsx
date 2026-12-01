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
import {
  clearCsrfToken,
  getErrorMessage,
  registerUnauthorizedHandler,
} from "@/services/api-client";
import { toast } from "sonner";

interface AuthContextType {
  user: User | null;
  tenant: Tenant | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  login: (email: string, pass: string) => Promise<void>;
  register: (
    email: string,
    pass: string,
    organizationName?: string
  ) => Promise<void>;
  createOrganization: (name: string, slug?: string) => Promise<void>;
  logout: () => Promise<void>;
  logoutAll: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [tenant, setTenant] = useState<Tenant | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const router = useRouter();
  const pathname = usePathname();

  const refreshUser = useCallback(async () => {
    try {
      // apiClient automatically runs /auth/refresh once on 401 before failing.
      const data = await authService.getMe();
      setUser(data.user);
      setTenant(data.tenant);
    } catch {
      setUser(null);
      setTenant(null);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    registerUnauthorizedHandler(() => {
      setUser(null);
      setTenant(null);
    });
    return () => registerUnauthorizedHandler(null);
  }, []);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  // Route protection based on server-verified session state
  useEffect(() => {
    if (isLoading) return;

    const isAuthPage =
      pathname?.startsWith("/login") || pathname?.startsWith("/register");

    if (!user && !isAuthPage) {
      router.push("/login");
    } else if (user && isAuthPage) {
      router.push("/dashboard");
    }
  }, [isLoading, user, pathname, router]);

  const login = async (email: string, pass: string) => {
    setIsLoading(true);
    try {
      const authRes = await authService.login(email, pass);
      setUser(authRes.user);
      setTenant(authRes.tenant);
      toast.success("Welcome back!", {
        description: authRes.tenant
          ? `Signed in to ${authRes.tenant.name}`
          : `Signed in as ${authRes.user.email}`,
      });
      router.push("/dashboard");
    } catch (err: unknown) {
      toast.error("Sign in failed", { description: getErrorMessage(err) });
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
      const authRes = await authService.register(email, pass);

      if (organizationName?.trim()) {
        await authService.createTenant(organizationName.trim());
        const me = await authService.getMe();
        setUser(me.user);
        setTenant(me.tenant);
      } else {
        setUser(authRes.user);
        setTenant(authRes.tenant);
      }

      toast.success("Account created successfully!");
      router.push("/dashboard");
    } catch (err: unknown) {
      toast.error("Registration failed", { description: getErrorMessage(err) });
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
      toast.error("Error", { description: getErrorMessage(err) });
      throw err;
    }
  };

  const logout = async () => {
    try {
      await authService.logout();
      clearCsrfToken();
      setUser(null);
      setTenant(null);
      toast.info("Logged out", { description: "You have been signed out." });
      router.push("/login");
    } catch (err: unknown) {
      toast.error("Sign out failed", {
        description: getErrorMessage(err),
      });
    }
  };

  const logoutAll = async () => {
    try {
      await authService.logoutAll();
      clearCsrfToken();
      setUser(null);
      setTenant(null);
      toast.info("Signed out everywhere", {
        description: "All active sessions have been revoked.",
      });
      router.push("/login");
    } catch (err: unknown) {
      toast.error("Sign out failed", {
        description: getErrorMessage(err),
      });
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        tenant,
        isLoading,
        isAuthenticated: !!user,
        login,
        register,
        createOrganization,
        logout,
        logoutAll,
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
