"use client";

import React, { useState } from "react";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Clock,
  Search,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  FileText,
  UserCheck,
  Shield,
  RefreshCw,
} from "lucide-react";
import { formatDate } from "@/lib/utils";

interface LogEntry {
  id: string;
  timestamp: string;
  action: string;
  category: "ingestion" | "retrieval" | "auth" | "admin";
  actor: string;
  status: "success" | "warning" | "error";
  details: string;
  requestId: string;
}

const mockLogs: LogEntry[] = [
  {
    id: "log-1",
    timestamp: "2026-11-06T11:28:14Z",
    action: "Hybrid Query Answered",
    category: "retrieval",
    actor: "customer@session-892",
    status: "success",
    details: "Dense (0.88), BM25 (2.41), RRF (k=60), MS-MARCO Reranker (0.94) -> Groq OSS-120B (420ms)",
    requestId: "req-98f2-491a",
  },
  {
    id: "log-2",
    timestamp: "2026-11-06T11:15:20Z",
    action: "Document Ingestion Completed",
    category: "ingestion",
    actor: "demo.admin@example.com",
    status: "success",
    details: "demo_hotel.txt parsed, 1 chunks generated, vectors indexed in Qdrant",
    requestId: "job-89a1-55bb",
  },
  {
    id: "log-3",
    timestamp: "2026-11-06T10:45:00Z",
    action: "Bearer Token Authentication",
    category: "auth",
    actor: "demo.admin@example.com",
    status: "success",
    details: "JWT token issued with subject user_id (Tenant: Demo Hotel)",
    requestId: "auth-12e4-9988",
  },
  {
    id: "log-4",
    timestamp: "2026-11-06T10:02:11Z",
    action: "Query Refusal Triggered",
    category: "retrieval",
    actor: "guest@session-102",
    status: "warning",
    details: "No relevant chunks found in tenant partition. Direct refusal returned without hallucination.",
    requestId: "req-77cc-1122",
  },
  {
    id: "log-5",
    timestamp: "2026-11-06T09:30:45Z",
    action: "Knowledge Base Initialized",
    category: "admin",
    actor: "demo.admin@example.com",
    status: "success",
    details: "Collection 'Hotel Information' partition verified with active isolation",
    requestId: "kb-00aa-33ff",
  },
];

export default function ActivityLogsPage() {
  const [logs, setLogs] = useState<LogEntry[]>(mockLogs);
  const [search, setSearch] = useState("");
  const [filterCategory, setFilterCategory] = useState<string>("all");

  const filteredLogs = logs.filter((log) => {
    const matchesSearch =
      log.action.toLowerCase().includes(search.toLowerCase()) ||
      log.details.toLowerCase().includes(search.toLowerCase()) ||
      log.actor.toLowerCase().includes(search.toLowerCase()) ||
      log.requestId.toLowerCase().includes(search.toLowerCase());
    const matchesCat =
      filterCategory === "all" || log.category === filterCategory;
    return matchesSearch && matchesCat;
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">
            System Activity & Audit Logs
          </h2>
          <p className="text-xs text-slate-500 sm:text-sm">
            Real-time audit log of ingestion jobs, vector searches, and tenant events.
          </p>
        </div>

        <Button variant="outline" size="sm">
          <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
          Refresh Stream
        </Button>
      </div>

      {/* Filter and Search Bar */}
      <Card>
        <CardContent className="p-4">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="relative flex-1 max-w-md">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <Input
                placeholder="Search logs by action, actor, or request ID..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="pl-9 text-xs"
              />
            </div>

            <div className="flex items-center gap-2">
              <label className="text-xs font-semibold text-slate-500">
                Category:
              </label>
              <select
                value={filterCategory}
                onChange={(e) => setFilterCategory(e.target.value)}
                className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-700 shadow-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="all">All Categories</option>
                <option value="retrieval">Retrieval / Chat</option>
                <option value="ingestion">Ingestion / Files</option>
                <option value="auth">Authentication</option>
                <option value="admin">Admin / Management</option>
              </select>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Logs Table */}
      <Card>
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-slate-200/80">
                <tr className="text-slate-600 font-semibold">
                  <th className="py-3 px-4">Timestamp</th>
                  <th className="py-3 px-4">Event Action</th>
                  <th className="py-3 px-4">Actor</th>
                  <th className="py-3 px-4">Details</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4 text-right">Request ID</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-slate-700">
                {filteredLogs.map((log) => (
                  <tr key={log.id} className="hover:bg-slate-50/70 transition-colors">
                    <td className="py-3 px-4 text-slate-500 whitespace-nowrap">
                      {formatDate(log.timestamp)}
                    </td>
                    <td className="py-3 px-4 font-semibold text-slate-900 whitespace-nowrap">
                      {log.action}
                    </td>
                    <td className="py-3 px-4 text-slate-600 font-mono text-[11px]">
                      {log.actor}
                    </td>
                    <td className="py-3 px-4 max-w-sm truncate text-slate-600">
                      {log.details}
                    </td>
                    <td className="py-3 px-4">
                      <Badge
                        variant={
                          log.status === "success"
                            ? "success"
                            : log.status === "warning"
                            ? "warning"
                            : "destructive"
                        }
                        className="text-[10px] capitalize"
                      >
                        {log.status}
                      </Badge>
                    </td>
                    <td className="py-3 px-4 text-right font-mono text-[10px] text-slate-400">
                      {log.requestId}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

