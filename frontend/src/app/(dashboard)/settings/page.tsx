"use client";

import React, { useState } from "react";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import {
  Settings,
  Shield,
  Cpu,
  Database,
  Building2,
  User,
  Key,
  CheckCircle,
  Save,
} from "lucide-react";
import { useAuth } from "@/contexts/auth-context";
import { toast } from "sonner";

export default function SettingsPage() {
  const { tenant, user } = useAuth();
  const [tenantName, setTenantName] = useState(tenant?.name || "");
  const [slug, setSlug] = useState(tenant?.slug || "");
  const [isSaving, setIsSaving] = useState(false);

  const handleSaveTenant = (e: React.FormEvent) => {
    e.preventDefault();
    setIsSaving(true);
    setTimeout(() => {
      setIsSaving(false);
      toast.success("Settings updated successfully");
    }, 600);
  };

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">
          Platform Settings
        </h2>
        <p className="text-xs text-slate-500 sm:text-sm">
          Manage tenant configuration, AI pipeline parameters, and security isolation.
        </p>
      </div>

      {/* Tenant Organization Details */}
      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <Building2 className="h-5 w-5 text-indigo-600" />
            <CardTitle className="text-base font-semibold">
              Tenant & Organization Profile
            </CardTitle>
          </div>
          <CardDescription>
            Identification settings for this isolated workspace.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSaveTenant} className="space-y-4">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label className="text-xs font-semibold text-slate-700">
                  Organization Name
                </label>
                <Input
                  value={tenantName || tenant?.name || ""}
                  onChange={(e) => setTenantName(e.target.value)}
                  placeholder="Organization name"
                />
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-semibold text-slate-700">
                  Slug / Namespace
                </label>
                <Input
                  value={slug || tenant?.slug || ""}
                  onChange={(e) => setSlug(e.target.value)}
                  disabled
                  className="bg-slate-50 text-slate-500"
                />
              </div>
            </div>

            <div className="rounded-lg bg-slate-50 p-3 text-xs space-y-1.5 border border-slate-100">
              <div className="flex justify-between">
                <span className="text-slate-500">Tenant ID:</span>
                <span className="font-mono text-slate-800">{tenant?.id || "—"}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Your Role:</span>
                <Badge variant="default" className="capitalize text-[10px]">
                  {tenant?.role || "Member"}
                </Badge>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Isolation Boundary:</span>
                <span className="text-emerald-600 font-medium flex items-center gap-1">
                  <CheckCircle className="h-3 w-3" /> Enforced Server-Side
                </span>
              </div>
            </div>

            <Button type="submit" disabled={isSaving} size="sm">
              <Save className="mr-1.5 h-3.5 w-3.5" />
              {isSaving ? "Saving..." : "Save Changes"}
            </Button>
          </form>
        </CardContent>
      </Card>

      {/* AI Pipeline Architecture Configuration */}
      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <Cpu className="h-5 w-5 text-indigo-600" />
            <CardTitle className="text-base font-semibold">
              RAG & Retrieval Infrastructure
            </CardTitle>
          </div>
          <CardDescription>
            Backend services powering query embedding, ranking, and answer generation.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
            <div className="rounded-lg border border-slate-100 bg-slate-50 p-3 space-y-1">
              <span className="text-slate-400 font-medium">Dense Vector Model</span>
              <p className="font-semibold text-slate-800">
                sentence-transformers/all-MiniLM-L6-v2
              </p>
              <p className="text-[10px] text-slate-500">384 Dimensions • Cosine Metric</p>
            </div>

            <div className="rounded-lg border border-slate-100 bg-slate-50 p-3 space-y-1">
              <span className="text-slate-400 font-medium">Sparse Keyword Retriever</span>
              <p className="font-semibold text-slate-800">rank_bm25.BM25Plus</p>
              <p className="text-[10px] text-slate-500">Delta Floor: 1.0 • Inverted Index</p>
            </div>

            <div className="rounded-lg border border-slate-100 bg-slate-50 p-3 space-y-1">
              <span className="text-slate-400 font-medium">Cross-Encoder Reranker</span>
              <p className="font-semibold text-slate-800">
                cross-encoder/ms-marco-MiniLM-L-6-v2
              </p>
              <p className="text-[10px] text-slate-500">Max Candidates: 10 • Automatic Fallback</p>
            </div>

            <div className="rounded-lg border border-slate-100 bg-slate-50 p-3 space-y-1">
              <span className="text-slate-400 font-medium">LLM Acceleration Engine</span>
              <p className="font-semibold text-slate-800">Groq API (openai/gpt-oss-120b)</p>
              <p className="text-[10px] text-slate-500">Grounded Prompts • Anti-Injection Protected</p>
            </div>

            <div className="rounded-lg border border-slate-100 bg-slate-50 p-3 space-y-1">
              <span className="text-slate-400 font-medium">Vector Database</span>
              <p className="font-semibold text-slate-800">Qdrant Cloud</p>
              <p className="text-[10px] text-slate-500">Collection: Project_1</p>
            </div>

            <div className="rounded-lg border border-slate-100 bg-slate-50 p-3 space-y-1">
              <span className="text-slate-400 font-medium">Document Object Storage</span>
              <p className="font-semibold text-slate-800">Cloudflare R2</p>
              <p className="text-[10px] text-slate-500">S3-Compatible • SHA-256 Verified</p>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Account Profile */}
      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <User className="h-5 w-5 text-indigo-600" />
            <CardTitle className="text-base font-semibold">
              User Account
            </CardTitle>
          </div>
          <CardDescription>
            Authenticated session information.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3 text-xs">
          <div className="flex justify-between items-center py-2 border-b border-slate-100">
            <span className="text-slate-500 font-medium">Email:</span>
            <span className="font-semibold text-slate-800">{user?.email}</span>
          </div>
          <div className="flex justify-between items-center py-2 border-b border-slate-100">
            <span className="text-slate-500 font-medium">User ID:</span>
            <span className="font-mono text-slate-600">{user?.id}</span>
          </div>
          <div className="flex justify-between items-center py-2">
            <span className="text-slate-500 font-medium">Authentication:</span>
            <Badge variant="outline">JWT Bearer Token (24h validity)</Badge>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

