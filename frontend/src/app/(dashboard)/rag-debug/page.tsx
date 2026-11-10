"use client";

import React, { useState, useEffect } from "react";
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
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import {
  Cpu,
  Search,
  Database,
  Layers,
  ArrowRight,
  Clock,
  Sparkles,
  CheckCircle2,
  AlertTriangle,
  Code2,
  FileText,
  Zap,
} from "lucide-react";
import { chatService } from "@/services/chat.service";
import { kbService } from "@/services/kb.service";
import { RAGDebugResponse, DebugChunk } from "@/types/rag-debug";
import { KnowledgeBase } from "@/types/kb";
import { toast } from "sonner";

export default function RAGDebugPage() {
  const [question, setQuestion] = useState("What time is check-in at the hotel?");
  const [knowledgeBases, setKnowledgeBases] = useState<KnowledgeBase[]>([]);
  const [selectedKbId, setSelectedKbId] = useState<string>("");
  const [isLoading, setIsLoading] = useState(false);
  const [debugData, setDebugData] = useState<RAGDebugResponse | null>(null);
  const [activeTab, setActiveTab] = useState<string>("dense");

  useEffect(() => {
    async function loadKBs() {
      try {
        const res = await kbService.listKnowledgeBases();
        setKnowledgeBases(res.items || []);
      } catch {
        // handle silently
      }
    }
    loadKBs();
  }, []);

  const handleExecuteDebug = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!question.trim()) return;

    setIsLoading(true);
    try {
      const data = await chatService.debugQuestion(
        question.trim(),
        selectedKbId || undefined
      );
      setDebugData(data);
      toast.success("RAG Pipeline inspection complete!");
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Debug execution failed.";
      toast.error("Inspection error", { description: msg });
    } finally {
      setIsLoading(false);
    }
  };

  const renderCandidateCard = (
    c: DebugChunk,
    rank: number,
    type: "dense" | "sparse" | "fusion" | "rerank"
  ) => {
    return (
      <div
        key={c.chunk_id || rank}
        className="rounded-xl border border-slate-200 bg-white p-3.5 space-y-2 shadow-sm transition-all hover:border-indigo-300"
      >
        <div className="flex items-center justify-between text-xs">
          <div className="flex items-center gap-2">
            <span className="flex h-5 w-5 items-center justify-center rounded-full bg-slate-100 text-[10px] font-bold text-slate-700">
              #{rank}
            </span>
            <span className="font-semibold text-slate-900 truncate max-w-xs">
              {c.source_name || "Document"}
            </span>
            <span className="text-[10px] text-slate-400">
              Chunk #{c.chunk_index}
            </span>
          </div>

          <div className="flex items-center gap-2">
            {type === "dense" && c.dense_score !== undefined && (
              <Badge variant="outline" className="font-mono text-[10px]">
                Cosine: {c.dense_score?.toFixed(4)}
              </Badge>
            )}
            {type === "sparse" && c.sparse_score !== undefined && (
              <Badge variant="outline" className="font-mono text-[10px]">
                BM25: {c.sparse_score?.toFixed(4)}
              </Badge>
            )}
            {type === "fusion" && c.rrf_score !== undefined && (
              <div className="flex gap-1.5">
                <span className="rounded bg-indigo-50 px-1.5 py-0.5 text-[10px] font-mono font-bold text-indigo-700">
                  RRF: {c.rrf_score?.toFixed(5)}
                </span>
                <span className="text-[10px] text-slate-400">
                  (D: #{c.dense_rank ?? "—"}, S: #{c.sparse_rank ?? "—"})
                </span>
              </div>
            )}
            {type === "rerank" && c.reranker_score !== undefined && (
              <Badge
                variant={c.is_fallback ? "warning" : "default"}
                className="font-mono text-[10px]"
              >
                Reranker: {c.reranker_score?.toFixed(4)}
              </Badge>
            )}
          </div>
        </div>

        <p className="text-xs text-slate-600 line-clamp-3 bg-slate-50 p-2.5 rounded-lg border border-slate-100 font-mono text-[11px] leading-relaxed">
          {c.text}
        </p>
      </div>
    );
  };

  return (
    <div className="space-y-6">
      {/* Page Title */}
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">
          RAG Pipeline Debugger & Inspector
        </h2>
        <p className="text-xs text-slate-500 sm:text-sm">
          Inspect stage-by-stage retrieval candidates, reciprocal rank fusion, cross-encoder scores, and Groq inference metrics.
        </p>
      </div>

      {/* Query Bar */}
      <Card>
        <CardContent className="p-4">
          <form
            onSubmit={handleExecuteDebug}
            className="flex flex-col gap-3 sm:flex-row sm:items-center"
          >
            <div className="relative flex-1">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <Input
                placeholder="Enter query to trace through retrieval pipeline..."
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                className="pl-9 text-xs sm:text-sm"
                required
              />
            </div>

            <select
              value={selectedKbId}
              onChange={(e) => setSelectedKbId(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-700 shadow-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              <option value="">All Collections</option>
              {knowledgeBases.map((kb) => (
                <option key={kb.id} value={kb.id}>
                  {kb.name}
                </option>
              ))}
            </select>

            <Button type="submit" disabled={isLoading} className="shadow-sm">
              <Cpu className="h-4 w-4 mr-1.5" />
              {isLoading ? "Tracing Pipeline..." : "Inspect Query"}
            </Button>
          </form>
        </CardContent>
      </Card>

      {/* Latency Pipeline Flow Bar */}
      {debugData && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          <div className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
            <span className="text-[10px] font-semibold text-slate-500 uppercase">
              1. Dense Latency
            </span>
            <p className="text-lg font-bold text-slate-900 mt-1">
              {debugData.stages.dense.latency_ms} ms
            </p>
            <span className="text-[10px] text-indigo-600 font-medium">
              {debugData.stages.dense.count} candidates
            </span>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
            <span className="text-[10px] font-semibold text-slate-500 uppercase">
              2. Sparse BM25
            </span>
            <p className="text-lg font-bold text-slate-900 mt-1">
              {debugData.stages.sparse.latency_ms} ms
            </p>
            <span className="text-[10px] text-blue-600 font-medium">
              {debugData.stages.sparse.count} candidates
            </span>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
            <span className="text-[10px] font-semibold text-slate-500 uppercase">
              3. RRF Fusion
            </span>
            <p className="text-lg font-bold text-slate-900 mt-1">
              {debugData.stages.fusion.latency_ms} ms
            </p>
            <span className="text-[10px] text-purple-600 font-medium">
              {debugData.stages.fusion.count} deduplicated
            </span>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
            <span className="text-[10px] font-semibold text-slate-500 uppercase">
              4. Reranker
            </span>
            <p className="text-lg font-bold text-slate-900 mt-1">
              {debugData.stages.rerank.latency_ms} ms
            </p>
            <span className="text-[10px] text-emerald-600 font-medium">
              Cross-Encoder
            </span>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
            <span className="text-[10px] font-semibold text-slate-500 uppercase">
              5. LLM Inference
            </span>
            <p className="text-lg font-bold text-slate-900 mt-1">
              {debugData.stages.llm.latency_ms} ms
            </p>
            <span className="text-[10px] text-amber-600 font-medium truncate block">
              Groq OSS-120B
            </span>
          </div>

          <div className="rounded-xl border border-indigo-200 bg-indigo-50/50 p-3 shadow-sm">
            <span className="text-[10px] font-semibold text-indigo-700 uppercase">
              Total End-to-End
            </span>
            <p className="text-lg font-bold text-indigo-900 mt-1">
              {debugData.total_latency_ms} ms
            </p>
            <span className="text-[10px] text-indigo-600 font-medium">
              Complete Cycle
            </span>
          </div>
        </div>
      )}

      {/* Granular Inspection Tabs */}
      {debugData ? (
        <div className="space-y-4">
          <Tabs value={activeTab} onValueChange={setActiveTab}>
            <TabsList className="bg-slate-100 p-1">
              <TabsTrigger value="dense">
                Dense Vector ({debugData.stages.dense.count})
              </TabsTrigger>
              <TabsTrigger value="sparse">
                BM25 Sparse ({debugData.stages.sparse.count})
              </TabsTrigger>
              <TabsTrigger value="fusion">
                RRF Fusion ({debugData.stages.fusion.count})
              </TabsTrigger>
              <TabsTrigger value="rerank">
                Reranker Output ({debugData.stages.rerank.candidates.length})
              </TabsTrigger>
              <TabsTrigger value="context">
                Prompt Context ({debugData.stages.context.estimated_tokens} tokens)
              </TabsTrigger>
              <TabsTrigger value="answer">Final Answer</TabsTrigger>
            </TabsList>

            {/* Stage 1: Dense Candidates */}
            <TabsContent value="dense" className="space-y-3">
              <Card>
                <CardHeader className="py-4">
                  <div className="flex items-center justify-between">
                    <div>
                      <CardTitle className="text-sm font-semibold">
                        Stage 1: Dense Semantic Retrieval from Qdrant
                      </CardTitle>
                      <CardDescription className="text-xs">
                        Sentence-Transformers all-MiniLM-L6-v2 vector embeddings matched against isolated tenant chunks.
                      </CardDescription>
                    </div>
                    <Badge variant="outline">
                      Latency: {debugData.stages.dense.latency_ms} ms
                    </Badge>
                  </div>
                </CardHeader>
                <CardContent className="space-y-2.5">
                  {debugData.stages.dense.candidates.length === 0 ? (
                    <p className="text-xs text-slate-500 py-4 text-center">
                      No dense candidates returned.
                    </p>
                  ) : (
                    debugData.stages.dense.candidates.map((c, i) =>
                      renderCandidateCard(c, i + 1, "dense")
                    )
                  )}
                </CardContent>
              </Card>
            </TabsContent>

            {/* Stage 2: Sparse Candidates */}
            <TabsContent value="sparse" className="space-y-3">
              <Card>
                <CardHeader className="py-4">
                  <div className="flex items-center justify-between">
                    <div>
                      <CardTitle className="text-sm font-semibold">
                        Stage 2: BM25Plus Inverted Keyword Retrieval
                      </CardTitle>
                      <CardDescription className="text-xs">
                        Exact token scoring with rank_bm25.BM25Plus delta flooring.
                      </CardDescription>
                    </div>
                    <Badge variant="outline">
                      Latency: {debugData.stages.sparse.latency_ms} ms
                    </Badge>
                  </div>
                </CardHeader>
                <CardContent className="space-y-2.5">
                  {debugData.stages.sparse.candidates.length === 0 ? (
                    <p className="text-xs text-slate-500 py-4 text-center">
                      No sparse candidates returned for query terms.
                    </p>
                  ) : (
                    debugData.stages.sparse.candidates.map((c, i) =>
                      renderCandidateCard(c, i + 1, "sparse")
                    )
                  )}
                </CardContent>
              </Card>
            </TabsContent>

            {/* Stage 3: RRF Fusion */}
            <TabsContent value="fusion" className="space-y-3">
              <Card>
                <CardHeader className="py-4">
                  <div className="flex items-center justify-between">
                    <div>
                      <CardTitle className="text-sm font-semibold">
                        Stage 3: Reciprocal Rank Fusion (RRF, k=60)
                      </CardTitle>
                      <CardDescription className="text-xs">
                        Combines positions from both retrievers using score = 1/(60+r_dense) + 1/(60+r_sparse).
                      </CardDescription>
                    </div>
                    <Badge variant="outline">
                      Latency: {debugData.stages.fusion.latency_ms} ms
                    </Badge>
                  </div>
                </CardHeader>
                <CardContent className="space-y-2.5">
                  {debugData.stages.fusion.candidates.map((c, i) =>
                    renderCandidateCard(c, i + 1, "fusion")
                  )}
                </CardContent>
              </Card>
            </TabsContent>

            {/* Stage 4: Reranker */}
            <TabsContent value="rerank" className="space-y-3">
              <Card>
                <CardHeader className="py-4">
                  <div className="flex items-center justify-between">
                    <div>
                      <CardTitle className="text-sm font-semibold">
                        Stage 4: Cross-Encoder Reranking
                      </CardTitle>
                      <CardDescription className="text-xs">
                        ms-marco-MiniLM-L-6-v2 deep transformer scoring for true query-document relevance.
                      </CardDescription>
                    </div>
                    <Badge variant="success">
                      {debugData.stages.rerank.applied ? "Cross-Encoder Applied" : "Fallback RRF"}
                    </Badge>
                  </div>
                </CardHeader>
                <CardContent className="space-y-2.5">
                  {debugData.stages.rerank.candidates.map((c, i) =>
                    renderCandidateCard(c, i + 1, "rerank")
                  )}
                </CardContent>
              </Card>
            </TabsContent>

            {/* Stage 5: Bounded Context */}
            <TabsContent value="context" className="space-y-3">
              <Card>
                <CardHeader className="py-4">
                  <div className="flex items-center justify-between">
                    <div>
                      <CardTitle className="text-sm font-semibold">
                        Stage 5: Bounded Context Assembly
                      </CardTitle>
                      <CardDescription className="text-xs">
                        Strict tenant boundary checks and token budgeting.
                      </CardDescription>
                    </div>
                    <div className="flex gap-2">
                      <Badge variant="outline">
                        {debugData.stages.context.estimated_tokens} tokens
                      </Badge>
                      <Badge variant="outline">
                        {debugData.stages.context.included_chunks_count} chunks included
                      </Badge>
                    </div>
                  </div>
                </CardHeader>
                <CardContent>
                  <pre className="whitespace-pre-wrap rounded-xl border border-slate-200 bg-slate-900 p-4 font-mono text-xs text-slate-100 overflow-x-auto max-h-96">
                    {debugData.stages.context.context_text}
                  </pre>
                </CardContent>
              </Card>
            </TabsContent>

            {/* Stage 6: LLM Answer & Sources */}
            <TabsContent value="answer" className="space-y-3">
              <Card>
                <CardHeader className="py-4">
                  <div className="flex items-center justify-between">
                    <div>
                      <CardTitle className="text-sm font-semibold">
                        Stage 6: Grounded LLM Answer (Groq)
                      </CardTitle>
                      <CardDescription className="text-xs">
                        Model: {debugData.stages.llm.model} • Prompt Tokens:{" "}
                        {debugData.stages.llm.prompt_tokens} • Completion:{" "}
                        {debugData.stages.llm.completion_tokens}
                      </CardDescription>
                    </div>
                    <Badge variant="success">
                      {debugData.stages.llm.latency_ms} ms
                    </Badge>
                  </div>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm text-sm text-slate-900 leading-relaxed">
                    {debugData.answer}
                  </div>

                  <div>
                    <h4 className="text-xs font-semibold text-slate-700 mb-2">
                      Public Source Attribution References
                    </h4>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      {debugData.sources.map((s, i) => (
                        <div
                          key={i}
                          className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-xs space-y-1"
                        >
                          <div className="flex justify-between font-semibold text-slate-800">
                            <span>{s.filename || "Source"}</span>
                            {s.relevance_score && (
                              <span className="font-mono text-indigo-600">
                                {s.relevance_score}
                              </span>
                            )}
                          </div>
                          <p className="text-[10px] text-slate-500">
                            Chunk #{s.chunk_index} • Page {s.page_number || "1"}
                          </p>
                        </div>
                      ))}
                    </div>
                  </div>
                </CardContent>
              </Card>
            </TabsContent>
          </Tabs>
        </div>
      ) : (
        <Card className="flex flex-col items-center justify-center p-12 text-center">
          <Cpu className="h-12 w-12 text-slate-300 mb-3" />
          <h3 className="text-base font-semibold text-slate-900">
            No pipeline trace loaded
          </h3>
          <p className="text-xs text-slate-500 max-w-sm mt-1">
            Submit a question above to step through each phase of the hybrid retrieval, ranking, and generation pipeline.
          </p>
        </Card>
      )}
    </div>
  );
}

