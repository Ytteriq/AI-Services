import React from "react";
import { Sparkles, Shield, Cpu, Database } from "lucide-react";

export default function AuthLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="flex min-h-screen">
      {/* Left Form Area */}
      <div className="flex flex-1 flex-col justify-center px-4 py-12 sm:px-6 lg:flex-none lg:px-20 xl:px-24 bg-white">
        <div className="mx-auto w-full max-w-sm lg:w-96">
          <div className="flex items-center gap-2.5 mb-8">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-600 shadow-md shadow-indigo-500/20">
              <Sparkles className="h-6 w-6 text-white" />
            </div>
            <div>
              <span className="text-xl font-bold tracking-tight text-slate-900">
                NexusRAG
              </span>
              <p className="text-xs text-slate-500">Multi-Tenant AI Platform</p>
            </div>
          </div>
          {children}
        </div>
      </div>

      {/* Right Brand Showcase Panel */}
      <div className="relative hidden w-0 flex-1 lg:block bg-gradient-to-br from-[#0f172a] via-[#1e1b4b] to-[#0f172a] p-12 text-white">
        <div className="flex h-full flex-col justify-between max-w-lg mx-auto">
          <div className="space-y-4">
            <span className="inline-flex items-center rounded-full border border-indigo-500/30 bg-indigo-500/10 px-3 py-1 text-xs font-medium text-indigo-300">
              Enterprise Grade RAG Pipeline
            </span>
            <h2 className="text-3xl font-bold tracking-tight text-white sm:text-4xl">
              Strict Tenant Isolation with Hybrid Dense & Sparse Retrieval
            </h2>
            <p className="text-sm leading-relaxed text-slate-300">
              Power your SaaS chatbots with sub-second cross-encoder reranked Qdrant vector search, BM25Plus keyword matching, and Groq LLM inference.
            </p>
          </div>

          <div className="grid grid-cols-2 gap-4 my-8">
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <Shield className="h-5 w-5 text-emerald-400 mb-2" />
              <h4 className="text-sm font-semibold">Strict Isolation</h4>
              <p className="text-xs text-slate-400 mt-1">
                Zero data leakage across tenants with server-verified filtering.
              </p>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
              <Cpu className="h-5 w-5 text-indigo-400 mb-2" />
              <h4 className="text-sm font-semibold">RRF & Reranker</h4>
              <p className="text-xs text-slate-400 mt-1">
                Combines reciprocal rank fusion with MS-MARCO MiniLM cross-encoder.
              </p>
            </div>
          </div>

          <div className="border-t border-slate-800/80 pt-6 text-xs text-slate-400">
            © 2026 NexusRAG Systems Inc. High-performance multi-tenant architecture.
          </div>
        </div>
      </div>
    </div>
  );
}

