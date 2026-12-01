"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  X,
  Sparkles,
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
  LogOut,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useAuth } from "@/contexts/auth-context";

interface MobileNavProps {
  open: boolean;
  onClose: () => void;
}

export function MobileNav({ open, onClose }: MobileNavProps) {
  const pathname = usePathname();
  const { tenant, user, logout } = useAuth();

  if (!open) return null;

  const links = [
    { title: "Dashboard", href: "/dashboard", icon: LayoutDashboard },
    { title: "Documents", href: "/documents", icon: FileText },
    { title: "Collections", href: "/collections", icon: FolderKanban },
    { title: "Chat Playground", href: "/chat", icon: MessageSquare },
    { title: "Conversations", href: "/conversations", icon: MessagesSquare },
    { title: "Website Integration", href: "/widget", icon: Globe },
    { title: "RAG Debugging", href: "/rag-debug", icon: Cpu },
    { title: "Analytics", href: "/analytics", icon: BarChart3 },
    { title: "Activity Logs", href: "/activity-logs", icon: Clock },
    { title: "Settings", href: "/settings", icon: Settings },
  ];

  return (
    <div className="fixed inset-0 z-50 flex lg:hidden">
      {/* Backdrop */}
      <div
        className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm"
        onClick={onClose}
      />

      {/* Drawer */}
      <div className="relative flex w-72 flex-1 flex-col bg-[#0f172a] text-slate-200">
        <div className="flex h-16 items-center justify-between border-b border-slate-800 px-4">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600">
              <Sparkles className="h-4 w-4 text-white" />
            </div>
            <span className="font-bold text-white">NexusRAG</span>
          </div>
          <button
            onClick={onClose}
            className="rounded p-1 text-slate-400 hover:text-white"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-1">
          {links.map((link) => {
            const Icon = link.icon;
            const isActive = pathname === link.href;
            return (
              <Link
                key={link.href}
                href={link.href}
                onClick={onClose}
                className={cn(
                  "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium",
                  isActive
                    ? "bg-indigo-600 text-white"
                    : "text-slate-300 hover:bg-slate-800"
                )}
              >
                <Icon className="h-4 w-4" />
                <span>{link.title}</span>
              </Link>
            );
          })}
        </div>

        <div className="border-t border-slate-800 p-4">
          <div className="mb-3 flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-700 text-xs text-white">
              {user?.email?.charAt(0).toUpperCase()}
            </div>
            <div className="overflow-hidden">
              <p className="truncate text-xs font-medium text-white">
                {user?.email}
              </p>
              <p className="text-[11px] text-slate-400">{tenant?.name}</p>
            </div>
          </div>
          <button
            onClick={() => {
              onClose();
              logout();
            }}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-slate-800 py-2 text-xs font-medium text-red-400 hover:bg-slate-700"
          >
            <LogOut className="h-3.5 w-3.5" />
            <span>Sign Out</span>
          </button>
        </div>
      </div>
    </div>
  );
}

