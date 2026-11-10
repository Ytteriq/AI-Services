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
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  Legend,
  LineChart,
  Line,
  PieChart,
  Pie,
  Cell,
} from "recharts";
import {
  BarChart3,
  Clock,
  Cpu,
  Zap,
  TrendingUp,
  ShieldCheck,
  CheckCircle,
} from "lucide-react";

const latencyBreakdownData = [
  { time: "09:00", dense: 35, sparse: 28, rerank: 45, llm: 290 },
  { time: "11:00", dense: 42, sparse: 32, rerank: 50, llm: 310 },
  { time: "13:00", dense: 38, sparse: 29, rerank: 42, llm: 275 },
  { time: "15:00", dense: 45, sparse: 35, rerank: 55, llm: 340 },
  { time: "17:00", dense: 30, sparse: 25, rerank: 40, llm: 260 },
  { time: "19:00", dense: 32, sparse: 26, rerank: 38, llm: 250 },
];

const tokenUsageData = [
  { day: "Mon", prompt: 14200, completion: 4800 },
  { day: "Tue", prompt: 21500, completion: 6900 },
  { day: "Wed", prompt: 28900, completion: 8900 },
  { day: "Thu", prompt: 34200, completion: 11200 },
  { day: "Fri", prompt: 41000, completion: 13500 },
  { day: "Sat", prompt: 22000, completion: 7100 },
  { day: "Sun", prompt: 31000, completion: 9800 },
];

const sourceDistribution = [
  { name: "PDF Documents", value: 65, color: "#4f46e5" },
  { name: "DOCX Files", value: 20, color: "#818cf8" },
  { name: "Plain Text / MD", value: 15, color: "#c7d2fe" },
];

export default function AnalyticsPage() {
  const [timeframe, setTimeframe] = useState<"24h" | "7d" | "30d">("7d");

  return (
    <div className="space-y-6">
      {/* Page Title & Timeframe Toggle */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">
            RAG Performance & Analytics
          </h2>
          <p className="text-xs text-slate-500 sm:text-sm">
            Telemetry metrics for query throughput, component latency, and token consumption.
          </p>
        </div>

        <div className="flex rounded-lg border border-slate-200 bg-white p-1 text-xs">
          {(["24h", "7d", "30d"] as const).map((tf) => (
            <button
              key={tf}
              onClick={() => setTimeframe(tf)}
              className={`rounded px-3 py-1 font-medium transition-colors ${
                timeframe === tf
                  ? "bg-indigo-600 text-white shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              {tf.toUpperCase()}
            </button>
          ))}
        </div>
      </div>

      {/* Stats Summary Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Total Queries
            </CardTitle>
            <BarChart3 className="h-4 w-4 text-indigo-600" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-slate-900">1,842</div>
            <p className="text-xs text-emerald-600 font-medium mt-1">
              +18.4% from last period
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Mean Pipeline Latency
            </CardTitle>
            <Clock className="h-4 w-4 text-purple-600" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-slate-900">386 ms</div>
            <p className="text-xs text-slate-500 mt-1">
              99.2% requests &lt; 800 ms
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Total Token Usage
            </CardTitle>
            <Cpu className="h-4 w-4 text-blue-600" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-slate-900">235.8k</div>
            <p className="text-xs text-slate-500 mt-1">
              173k prompt • 62.8k completion
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Attribution Precision
            </CardTitle>
            <CheckCircle className="h-4 w-4 text-emerald-600" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-slate-900">99.8%</div>
            <p className="text-xs text-emerald-600 font-medium mt-1">
              Zero hallucination fallback
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Latency Breakdown Chart */}
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between">
            <div>
              <CardTitle className="text-base font-semibold">
                Component Latency Stack (ms)
              </CardTitle>
              <CardDescription>
                Detailed stage durations: Dense Qdrant + BM25 Sparse + MS-MARCO Reranker + Groq LLM
              </CardDescription>
            </div>
            <Badge variant="outline">Telemetry Live</Badge>
          </div>
        </CardHeader>
        <CardContent>
          <div className="h-80 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={latencyBreakdownData}
                margin={{ top: 20, right: 20, left: -10, bottom: 0 }}
              >
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                <XAxis dataKey="time" stroke="#94a3b8" fontSize={12} tickLine={false} axisLine={false} />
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
                <Legend iconType="circle" wrapperStyle={{ fontSize: "12px", paddingTop: "10px" }} />
                <Bar dataKey="dense" stackId="a" fill="#6366f1" name="Dense Vector (ms)" />
                <Bar dataKey="sparse" stackId="a" fill="#3b82f6" name="BM25 Sparse (ms)" />
                <Bar dataKey="rerank" stackId="a" fill="#10b981" name="Cross-Encoder (ms)" />
                <Bar dataKey="llm" stackId="a" fill="#f59e0b" name="Groq LLM (ms)" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </CardContent>
      </Card>

      {/* Token Consumption and Document Distribution Row */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle className="text-base font-semibold">
              Token Consumption by Day
            </CardTitle>
            <CardDescription>
              Prompt context tokens vs generated response completion tokens
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={tokenUsageData} margin={{ top: 10, right: 10, left: -10, bottom: 0 }}>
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
                  <Legend iconType="circle" wrapperStyle={{ fontSize: "12px" }} />
                  <Bar dataKey="prompt" fill="#4f46e5" name="Prompt Tokens" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="completion" fill="#a5b4fc" name="Completion Tokens" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-base font-semibold">
              Indexed Format Mix
            </CardTitle>
            <CardDescription>
              Distribution of knowledge documents by source format
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col items-center justify-center">
            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={sourceDistribution}
                    innerRadius={55}
                    outerRadius={80}
                    paddingAngle={4}
                    dataKey="value"
                  >
                    {sourceDistribution.map((entry, index) => (
                      <Cell key={`cell-${index}`} fill={entry.color} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0f172a",
                      border: "none",
                      borderRadius: "8px",
                      color: "#fff",
                      fontSize: "12px",
                    }}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>
            <div className="w-full space-y-1.5 pt-2 text-xs">
              {sourceDistribution.map((item) => (
                <div key={item.name} className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span
                      className="h-2.5 w-2.5 rounded-full"
                      style={{ backgroundColor: item.color }}
                    />
                    <span className="text-slate-600">{item.name}</span>
                  </div>
                  <span className="font-semibold text-slate-800">{item.value}%</span>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

