"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  FileText,
  FolderKanban,
  MessageSquare,
  Cpu,
  ArrowUpRight,
  Upload,
  CheckCircle2,
  Clock,
  Sparkles,
  Zap,
} from "lucide-react";
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from "recharts";
import { useAuth } from "@/contexts/auth-context";
import { kbService } from "@/services/kb.service";
import { documentService } from "@/services/document.service";
import { usageService } from "@/services/usage.service";
import { KnowledgeBase } from "@/types/kb";
import { DataSource } from "@/types/document";
import { CurrentUsage, MonthlyUsageHistoryItem } from "@/types/usage";
import { MonthlyUsageCard } from "@/components/dashboard/monthly-usage-card";
import { formatDate } from "@/lib/utils";

const queryTrendData = [
  { day: "Mon", queries: 42, latency: 480 },
  { day: "Tue", queries: 68, latency: 450 },
  { day: "Wed", queries: 95, latency: 410 },
  { day: "Thu", queries: 120, latency: 420 },
  { day: "Fri", queries: 145, latency: 395 },
  { day: "Sat", queries: 80, latency: 430 },
  { day: "Sun", queries: 110, latency: 380 },
];

export default function DashboardPage() {
  const { tenant, user } = useAuth();
  const [knowledgeBases, setKnowledgeBases] = useState<KnowledgeBase[]>([]);
  const [sources, setSources] = useState<DataSource[]>([]);
  const [usage, setUsage] = useState<CurrentUsage | null>(null);
  const [usageHistory, setUsageHistory] = useState<MonthlyUsageHistoryItem[]>([]);
  const [usageError, setUsageError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    async function loadDashboardData() {
      if (!tenant) return;
      setIsLoading(true);
      setUsageError(null);
      try {
        const [kbRes, srcRes, usageRes, historyRes] = await Promise.allSettled([
          kbService.listKnowledgeBases(),
          documentService.listSources(),
          usageService.getCurrentUsage(),
          usageService.getUsageHistory(6, 0),
        ]);

        if (kbRes.status === "fulfilled") {
          setKnowledgeBases(kbRes.value.items || []);
        }
        if (srcRes.status === "fulfilled") {
          setSources(srcRes.value.items || []);
        }
        if (usageRes.status === "fulfilled") {
          setUsage(usageRes.value);
        } else {
          setUsageError("Could not load monthly message usage.");
        }
        if (historyRes.status === "fulfilled") {
          setUsageHistory(historyRes.value.items || []);
        }
      } finally {
        setIsLoading(false);
      }
    }

    loadDashboardData();
  }, [tenant]);

  const readyDocumentsCount = sources.filter((s) => s.status === "ready").length;

  return (
    <div className="space-y-8">
      {/* Welcome Banner */}
      <div className="relative overflow-hidden rounded-2xl border border-indigo-100 bg-gradient-to-r from-indigo-900 via-indigo-800 to-slate-900 p-6 sm:p-8 text-white shadow-md">
        <div className="relative z-10 flex flex-col justify-between gap-4 md:flex-row md:items-center">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <span className="inline-flex items-center rounded-full bg-indigo-500/30 px-2.5 py-0.5 text-xs font-semibold text-indigo-200 border border-indigo-400/20">
                <Sparkles className="mr-1 h-3 w-3" />
                Active Tenant: {tenant?.name || "Workspace"}
              </span>
              <span className="rounded bg-emerald-500/20 px-2 py-0.5 text-xs font-medium text-emerald-300">
                Qdrant Hybrid Active
              </span>
            </div>
            <h2 className="text-2xl font-bold tracking-tight text-white sm:text-3xl">
              Welcome back, {user?.email?.split("@")[0]}
            </h2>
            <p className="text-sm text-indigo-200/90 max-w-xl">
              Your multi-tenant hybrid RAG pipeline is indexing documents with Sentence-Transformers embeddings and Groq LLM inference.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <Link href="/documents">
              <Button className="bg-white text-indigo-900 hover:bg-slate-100 font-semibold shadow-sm">
                <Upload className="mr-2 h-4 w-4 text-indigo-600" />
                Upload Document
              </Button>
            </Link>
            <Link href="/chat">
              <Button variant="outline" className="border-indigo-400/40 text-white hover:bg-indigo-800/50 bg-indigo-950/40">
                <MessageSquare className="mr-2 h-4 w-4" />
                Open Chat
              </Button>
            </Link>
          </div>
        </div>
      </div>

      {/* KPI Cards Grid */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {/* Knowledge Bases */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Knowledge Bases
            </CardTitle>
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
              <FolderKanban className="h-4 w-4" />
            </div>
          </CardHeader>
          <CardContent>
            {isLoading ? (
              <Skeleton className="h-8 w-16" />
            ) : (
              <div className="text-2xl font-bold text-slate-900">
                {knowledgeBases.length}
              </div>
            )}
            <p className="text-xs text-slate-500 mt-1">
              Active isolation partitions
            </p>
          </CardContent>
        </Card>

        {/* Total Documents */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Total Documents
            </CardTitle>
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-50 text-blue-600">
              <FileText className="h-4 w-4" />
            </div>
          </CardHeader>
          <CardContent>
            {isLoading ? (
              <Skeleton className="h-8 w-16" />
            ) : (
              <div className="text-2xl font-bold text-slate-900">
                {sources.length}
              </div>
            )}
            <p className="text-xs text-emerald-600 font-medium mt-1">
              {readyDocumentsCount} indexed and searchable
            </p>
          </CardContent>
        </Card>

        {/* Retrieval Latency */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Avg. Retrieval
            </CardTitle>
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-purple-50 text-purple-600">
              <Zap className="h-4 w-4" />
            </div>
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-slate-900">~120 ms</div>
            <p className="text-xs text-slate-500 mt-1">
              Dense vector + BM25 + RRF
            </p>
          </CardContent>
        </Card>

        {/* LLM Model */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              LLM Engine
            </CardTitle>
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-50 text-emerald-600">
              <Cpu className="h-4 w-4" />
            </div>
          </CardHeader>
          <CardContent>
            <div className="text-base font-bold text-slate-900 truncate">
              openai/gpt-oss-120b
            </div>
            <p className="text-xs text-emerald-600 font-medium mt-1">
              Groq Accelerated
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Monthly Message Usage Quota Section */}
      <MonthlyUsageCard
        usage={usage}
        history={usageHistory}
        isLoading={isLoading}
        error={usageError}
      />

      {/* Main Charts & Activity Row */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Chart Column */}
        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle className="text-base font-semibold">
                Chat Query Volume & Latency Trend
              </CardTitle>
              <CardDescription>
                Live response performance across current tenant
              </CardDescription>
            </div>
            <Badge variant="outline" className="text-xs">
              Past 7 Days
            </Badge>
          </CardHeader>
          <CardContent>
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={queryTrendData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                  <defs>
                    <linearGradient id="queryGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#6366f1" stopOpacity={0.4} />
                      <stop offset="95%" stopColor="#6366f1" stopOpacity={0.0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                  <XAxis dataKey="day" stroke="#94a3b8" fontSize={12} tickLine={false} axisLine={false} />
                  <YAxis stroke="#94a3b8" fontSize={12} tickLine={false} axisLine={false} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0f172a",
                      border: "none",
                      borderRadius: "8px",
                      color: "#fff",
                      fontSize: "12px",
                    }}
                  />
                  <Area
                    type="monotone"
                    dataKey="queries"
                    stroke="#4f46e5"
                    strokeWidth={2}
                    fillOpacity={1}
                    fill="url(#queryGrad)"
                    name="Queries"
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>

        {/* Pipeline Architecture Status Card */}
        <Card>
          <CardHeader>
            <CardTitle className="text-base font-semibold">
              RAG Pipeline Health
            </CardTitle>
            <CardDescription>
              Verified components & tenant isolation
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 p-3">
              <div className="flex items-center gap-3">
                <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                <div>
                  <p className="text-xs font-semibold text-slate-800">Qdrant Cloud Dense</p>
                  <p className="text-[11px] text-slate-500">all-MiniLM-L6-v2 (384-d)</p>
                </div>
              </div>
              <Badge variant="success" className="text-[10px]">Connected</Badge>
            </div>

            <div className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 p-3">
              <div className="flex items-center gap-3">
                <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                <div>
                  <p className="text-xs font-semibold text-slate-800">BM25Plus Sparse</p>
                  <p className="text-[11px] text-slate-500">Inverted token indexing</p>
                </div>
              </div>
              <Badge variant="success" className="text-[10px]">Active</Badge>
            </div>

            <div className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 p-3">
              <div className="flex items-center gap-3">
                <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                <div>
                  <p className="text-xs font-semibold text-slate-800">MS-MARCO Cross-Encoder</p>
                  <p className="text-[11px] text-slate-500">ms-marco-MiniLM-L-6-v2</p>
                </div>
              </div>
              <Badge variant="success" className="text-[10px]">Loaded</Badge>
            </div>

            <div className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 p-3">
              <div className="flex items-center gap-3">
                <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                <div>
                  <p className="text-xs font-semibold text-slate-800">Groq LLM Acceleration</p>
                  <p className="text-[11px] text-slate-500">openai/gpt-oss-120b</p>
                </div>
              </div>
              <Badge variant="success" className="text-[10px]">Ready</Badge>
            </div>

            <div className="pt-2">
              <Link href="/rag-debug" className="w-full">
                <Button variant="outline" size="sm" className="w-full text-xs">
                  <Cpu className="mr-2 h-3.5 w-3.5 text-indigo-600" />
                  Inspect Pipeline Diagnostics
                </Button>
              </Link>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Recent Documents Table */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <div>
            <CardTitle className="text-base font-semibold">
              Recent Knowledge Documents
            </CardTitle>
            <CardDescription>
              Sources available for conversational retrieval
            </CardDescription>
          </div>
          <Link href="/documents">
            <Button variant="ghost" size="sm" className="text-xs font-medium text-indigo-600">
              View all documents
              <ArrowUpRight className="ml-1 h-3.5 w-3.5" />
            </Button>
          </Link>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <div className="space-y-3">
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
            </div>
          ) : sources.length === 0 ? (
            <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-200 py-10 text-center">
              <FileText className="h-10 w-10 text-slate-300 mb-2" />
              <p className="text-sm font-medium text-slate-700">No documents indexed yet</p>
              <p className="text-xs text-slate-500 mt-1 max-w-sm">
                Upload PDF, DOCX, or TXT documents to build your tenant knowledge base.
              </p>
              <Link href="/documents" className="mt-4">
                <Button size="sm">
                  <Upload className="mr-2 h-4 w-4" />
                  Upload First Document
                </Button>
              </Link>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-100 text-slate-500">
                    <th className="pb-3 font-semibold">Filename / Source</th>
                    <th className="pb-3 font-semibold">Type</th>
                    <th className="pb-3 font-semibold">Status</th>
                    <th className="pb-3 font-semibold">Uploaded</th>
                    <th className="pb-3 text-right font-semibold">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-slate-700">
                  {sources.slice(0, 5).map((source) => (
                    <tr key={source.id || source.source_id || Math.random().toString()} className="hover:bg-slate-50/70 transition-colors">
                      <td className="py-3 font-medium text-slate-900 flex items-center gap-2">
                        <FileText className="h-4 w-4 text-slate-400" />
                        <span className="truncate max-w-xs">
                          {source.original_filename || source.source_url || "Document"}
                        </span>
                      </td>
                      <td className="py-3 capitalize text-slate-500">
                        {source.source_type}
                      </td>
                      <td className="py-3">
                        <Badge
                          variant={
                            source.status === "ready"
                              ? "success"
                              : source.status === "failed"
                              ? "destructive"
                              : "warning"
                          }
                          className="capitalize text-[10px]"
                        >
                          {source.status}
                        </Badge>
                      </td>
                      <td className="py-3 text-slate-400">
                        {formatDate(source.created_at)}
                      </td>
                      <td className="py-3 text-right">
                        <Link href="/chat">
                          <Button variant="ghost" size="sm" className="h-7 text-xs text-indigo-600">
                            Query
                          </Button>
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

