"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard,
  FileText,
  FolderKanban,
  MessageSquare,
  MessagesSquare,
  Globe,
  Cpu,
  BarChart3,
  Clock,
  Settings,
  UserCheck,
  Building2,
  LogOut,
  Sparkles,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useAuth } from "@/contexts/auth-context";

interface NavItem {
  title: string;
  href: string;
  icon: React.ElementType;
}

interface NavSection {
  title: string;
  items: NavItem[];
}

const navSections: NavSection[] = [
  {
    title: "OVERVIEW",
    items: [
      {
        title: "Dashboard",
        href: "/dashboard",
        icon: LayoutDashboard,
      },
    ],
  },
  {
    title: "KNOWLEDGE",
    items: [
      {
        title: "Documents",
        href: "/documents",
        icon: FileText,
      },
      {
        title: "Collections",
        href: "/collections",
        icon: FolderKanban,
      },
    ],
  },
  {
    title: "AI ASSISTANT",
    items: [
      {
        title: "Chat Playground",
        href: "/chat",
        icon: MessageSquare,
      },
      {
        title: "Conversations",
        href: "/conversations",
        icon: MessagesSquare,
      },
      {
        title: "Website Integration",
        href: "/widget",
        icon: Globe,
      },
    ],
  },
  {
    title: "MONITORING",
    items: [
      {
        title: "RAG Debugging",
        href: "/rag-debug",
        icon: Cpu,
      },
      {
        title: "Analytics",
        href: "/analytics",
        icon: BarChart3,
      },
      {
        title: "Activity Logs",
        href: "/activity-logs",
        icon: Clock,
      },
    ],
  },
  {
    title: "SETTINGS",
    items: [
      {
        title: "General Settings",
        href: "/settings",
        icon: Settings,
      },
    ],
  },
];

export function Sidebar({ className }: { className?: string }) {
  const pathname = usePathname();
  const { tenant, user, logout } = useAuth();

  return (
    <aside
      className={cn(
        "flex h-screen w-64 flex-col border-r border-slate-800 bg-[#0f172a] text-slate-200",
        className
      )}
    >
      {/* Brand Header */}
      <div className="flex h-16 items-center gap-3 border-b border-slate-800/80 px-5">
        <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 shadow-md shadow-indigo-500/20">
          <Sparkles className="h-5 w-5 text-white" />
        </div>
        <div>
          <span className="text-base font-bold tracking-tight text-white">
            NexusRAG
          </span>
          <span className="ml-2 rounded bg-indigo-950 px-1.5 py-0.5 text-[10px] font-semibold text-indigo-400 border border-indigo-800/50">
            Enterprise
          </span>
        </div>
      </div>

      {/* Tenant Context Pill */}
      <div className="mx-3 mt-4 rounded-lg border border-slate-800 bg-slate-900/60 p-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-md bg-indigo-900/50 text-indigo-300">
            <Building2 className="h-4 w-4" />
          </div>
          <div className="flex-1 overflow-hidden">
            <p className="truncate text-xs font-semibold text-white">
              {tenant?.name || "Workspace"}
            </p>
            <p className="truncate text-[11px] text-slate-400">
              {tenant?.slug || "Multi-tenant"}
            </p>
          </div>
          <span className="rounded bg-indigo-500/20 px-1.5 py-0.5 text-[10px] font-medium text-indigo-300 uppercase">
            {tenant?.is_owner ? "Owner" : "Active"}
          </span>
        </div>
      </div>

      {/* Navigation Sections */}
      <div className="flex-1 overflow-y-auto px-3 py-4 space-y-6">
        {navSections.map((section) => (
          <div key={section.title} className="space-y-1">
            <h4 className="px-3 text-[10px] font-bold tracking-wider text-slate-400">
              {section.title}
            </h4>
            <div className="space-y-0.5 pt-1">
              {section.items.map((item) => {
                const Icon = item.icon;
                const isActive = pathname === item.href;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={cn(
                      "group flex items-center gap-3 rounded-lg px-3 py-2 text-xs font-medium transition-colors",
                      isActive
                        ? "bg-indigo-600 text-white font-semibold shadow-sm"
                        : "text-slate-300 hover:bg-slate-800/70 hover:text-white"
                    )}
                  >
                    <Icon
                      className={cn(
                        "h-4 w-4 transition-colors",
                        isActive
                          ? "text-white"
                          : "text-slate-400 group-hover:text-white"
                      )}
                    />
                    <span>{item.title}</span>
                  </Link>
                );
              })}
            </div>
          </div>
        ))}
      </div>

      {/* User Footer */}
      <div className="border-t border-slate-800/80 p-3">
        <div className="flex items-center justify-between rounded-lg bg-slate-900/40 p-2">
          <div className="flex items-center gap-2 overflow-hidden">
            <div className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-700 text-xs font-semibold text-slate-200">
              {user?.email?.charAt(0).toUpperCase() || "U"}
            </div>
            <div className="flex-1 overflow-hidden">
              <p className="truncate text-xs font-medium text-white">
                {user?.email || "User"}
              </p>
              <p className="text-[10px] text-slate-400">
                {tenant?.is_owner ? "Workspace Owner" : "Workspace User"}
              </p>
            </div>
          </div>
          <button
            onClick={logout}
            title="Log out"
            className="rounded p-1.5 text-slate-400 hover:bg-slate-800 hover:text-red-400 transition-colors"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </aside>
  );
}

