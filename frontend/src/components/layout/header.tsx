"use client";

import React from "react";
import { usePathname } from "next/navigation";
import { Menu, ShieldCheck, Zap } from "lucide-react";
import { useAuth } from "@/contexts/auth-context";

interface HeaderProps {
  onMobileMenuToggle: () => void;
}

export function Header({ onMobileMenuToggle }: HeaderProps) {
  const pathname = usePathname();
  const { tenant, user } = useAuth();

  const getPageTitle = (path: string) => {
    switch (path) {
      case "/dashboard":
        return "Overview Dashboard";
      case "/documents":
        return "Knowledge Documents";
      case "/collections":
        return "Knowledge Base Collections";
      case "/chat":
        return "AI Chat Playground";
      case "/conversations":
        return "Saved Conversations";
      case "/rag-debug":
        return "RAG Pipeline Debugger";
      case "/analytics":
        return "Performance Analytics";
      case "/activity-logs":
        return "System Activity Logs";
      case "/settings":
        return "General Settings";
      default:
        return "Dashboard";
    }
  };

  return (
    <header className="sticky top-0 z-30 flex h-16 w-full items-center justify-between border-b border-slate-200/80 bg-white/95 px-4 backdrop-blur sm:px-6">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onMobileMenuToggle}
          className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-900 lg:hidden"
        >
          <Menu className="h-5 w-5" />
          <span className="sr-only">Toggle navigation menu</span>
        </button>

        <div>
          <h1 className="text-base font-semibold text-slate-900 sm:text-lg">
            {getPageTitle(pathname || "")}
          </h1>
        </div>
      </div>

      <div className="flex items-center gap-3">
        {/* Tenant Isolation Badge */}
        <div className="hidden items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700 sm:flex">
          <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
          <span>Tenant Isolated</span>
        </div>

        {/* Engine status indicator */}
        <div className="flex items-center gap-1.5 rounded-full border border-indigo-100 bg-indigo-50/70 px-2.5 py-1 text-xs font-medium text-indigo-700">
          <Zap className="h-3.5 w-3.5 text-indigo-600" />
          <span className="hidden md:inline">Groq / Qdrant</span>
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-500 animate-pulse" />
        </div>

        {/* User Pill */}
        <div className="flex items-center gap-2 border-l border-slate-200 pl-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-full bg-indigo-100 text-xs font-semibold text-indigo-700">
            {user?.email?.charAt(0).toUpperCase() || "A"}
          </div>
          <div className="hidden text-left xl:block">
            <p className="text-xs font-medium text-slate-900">{user?.email}</p>
            <p className="text-[11px] text-slate-500">{tenant?.name || "Workspace"}</p>
          </div>
        </div>
      </div>
    </header>
  );
}

