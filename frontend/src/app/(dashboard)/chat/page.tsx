"use client";

import React, { useState, useEffect, useRef } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  Send,
  Sparkles,
  Bot,
  User as UserIcon,
  Copy,
  Check,
  ChevronDown,
  ChevronUp,
  Clock,
  Layers,
  FileText,
  AlertCircle,
  RotateCcw,
  SlidersHorizontal,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { chatService } from "@/services/chat.service";
import { kbService } from "@/services/kb.service";
import { ChatMessage, RAGSourceReference } from "@/types/chat";
import { KnowledgeBase } from "@/types/kb";
import { toast } from "sonner";

export default function ChatPlaygroundPage() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [inputQuestion, setInputQuestion] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [knowledgeBases, setKnowledgeBases] = useState<KnowledgeBase[]>([]);
  const [selectedKbId, setSelectedKbId] = useState<string>("");
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [expandedSources, setExpandedSources] = useState<Record<string, boolean>>({});

  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    async function fetchKBs() {
      try {
        const res = await kbService.listKnowledgeBases();
        setKnowledgeBases(res.items || []);
      } catch {
        // silently handle
      }
    }
    fetchKBs();
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isLoading]);

  const handleSend = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const query = inputQuestion.trim();
    if (!query || isLoading) return;

    const userMessageId = `user-${Date.now()}`;
    const userMessage: ChatMessage = {
      id: userMessageId,
      role: "user",
      content: query,
      createdAt: new Date(),
      status: "done",
    };

    setMessages((prev) => [...prev, userMessage]);
    setInputQuestion("");
    setIsLoading(true);

    try {
      const response = await chatService.askQuestion(
        query,
        selectedKbId || undefined
      );

      const assistantMessageId = `assistant-${Date.now()}`;
      const assistantMessage: ChatMessage = {
        id: assistantMessageId,
        role: "assistant",
        content: response.answer,
        sources: response.sources,
        metadata: response.retrieval_metadata,
        createdAt: new Date(),
        status: "done",
      };

      setMessages((prev) => [...prev, assistantMessage]);
    } catch (err: unknown) {
      const errorMsg =
        err instanceof Error ? err.message : "Failed to receive answer.";
      toast.error("Retrieval failed", { description: errorMsg });

      const errorMessage: ChatMessage = {
        id: `err-${Date.now()}`,
        role: "assistant",
        content:
          "An error occurred while executing the RAG retrieval pipeline. Please check server logs or retry.",
        createdAt: new Date(),
        status: "error",
        errorMessage: errorMsg,
      };
      setMessages((prev) => [...prev, errorMessage]);
    } finally {
      setIsLoading(false);
    }
  };

  const handleCopy = (id: string, text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
    toast.success("Copied to clipboard");
  };

  const toggleSourceExpand = (id: string) => {
    setExpandedSources((prev) => ({
      ...prev,
      [id]: !prev[id],
    }));
  };

  const handleSuggestionClick = (suggestion: string) => {
    setInputQuestion(suggestion);
  };

  return (
    <div className="flex h-[calc(100vh-8.5rem)] flex-col rounded-2xl border border-slate-200 bg-white shadow-sm overflow-hidden">
      {/* Playground Header / Filter */}
      <div className="flex items-center justify-between border-b border-slate-200/80 bg-slate-50/70 px-4 py-2.5 sm:px-6">
        <div className="flex items-center gap-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-white">
            <Bot className="h-4 w-4" />
          </div>
          <div>
            <h3 className="text-sm font-semibold text-slate-900">
              RAG Assistant Playground
            </h3>
            <p className="text-[11px] text-slate-500">
              Hybrid Qdrant + BM25 + MS-MARCO Cross-Encoder
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <div className="flex items-center gap-1.5 text-xs">
            <span className="text-slate-500 font-medium">Knowledge Base:</span>
            <select
              value={selectedKbId}
              onChange={(e) => setSelectedKbId(e.target.value)}
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs text-slate-700 shadow-sm focus:outline-none focus:ring-1 focus:ring-indigo-500"
            >
              <option value="">All Collections</option>
              {knowledgeBases.map((kb) => (
                <option key={kb.id} value={kb.id}>
                  {kb.name}
                </option>
              ))}
            </select>
          </div>

          {messages.length > 0 && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setMessages([])}
              className="h-8 text-xs text-slate-500 hover:text-slate-900"
              title="Clear conversation"
            >
              <RotateCcw className="h-3.5 w-3.5 mr-1" />
              Clear
            </Button>
          )}
        </div>
      </div>

      {/* Messages Stream */}
      <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-6 bg-slate-50/30">
        {messages.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center text-center p-6">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-100 text-indigo-600 mb-4 shadow-sm">
              <Sparkles className="h-6 w-6" />
            </div>
            <h4 className="text-base font-semibold text-slate-900">
              Start chatting with your knowledge base
            </h4>
            <p className="text-xs text-slate-500 max-w-md mt-1 mb-6">
              Questions are converted into dense Sentence-Transformer vectors and BM25 keywords, fused via RRF, reranked by cross-encoder, and answered by Groq.
            </p>

            {/* Quick Suggestions */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 max-w-lg w-full">
              {[
                "What time is check-in and check-out?",
                "What are the Wi-Fi credentials for guests?",
                "What is the cancellation policy?",
                "Summarize key services offered",
              ].map((suggestion) => (
                <button
                  key={suggestion}
                  onClick={() => handleSuggestionClick(suggestion)}
                  className="rounded-xl border border-slate-200 bg-white p-3 text-left text-xs font-medium text-slate-700 shadow-sm hover:border-indigo-500 hover:bg-indigo-50/30 transition-colors"
                >
                  &ldquo;{suggestion}&rdquo;
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg) => (
            <div
              key={msg.id}
              className={`flex gap-3.5 ${
                msg.role === "user" ? "justify-end" : "justify-start"
              }`}
            >
              {msg.role === "assistant" && (
                <div className="flex h-8 w-8 shrink-0 select-none items-center justify-center rounded-lg bg-indigo-600 text-white shadow-sm mt-1">
                  <Bot className="h-4 w-4" />
                </div>
              )}

              <div
                className={`flex max-w-2xl flex-col space-y-2 ${
                  msg.role === "user" ? "items-end" : "items-start"
                }`}
              >
                {/* Message Bubble */}
                <div
                  className={`relative rounded-2xl px-4 py-3 text-xs leading-relaxed sm:text-sm ${
                    msg.role === "user"
                      ? "bg-indigo-600 text-white shadow-sm rounded-br-none"
                      : "border border-slate-200/80 bg-white text-slate-900 shadow-sm rounded-bl-none"
                  }`}
                >
                  {msg.role === "assistant" ? (
                    <div className="prose prose-xs sm:prose-sm max-w-none prose-slate dark:prose-invert">
                      <ReactMarkdown remarkPlugins={[remarkGfm]}>
                        {msg.content}
                      </ReactMarkdown>
                    </div>
                  ) : (
                    <p className="whitespace-pre-wrap">{msg.content}</p>
                  )}
                </div>

                {/* Assistant Diagnostics and Source Attributions */}
                {msg.role === "assistant" && (
                  <div className="space-y-2 w-full">
                    {/* Diagnostic pill */}
                    {msg.metadata && (
                      <div className="flex flex-wrap items-center gap-2 text-[10px] text-slate-500 pt-0.5">
                        <span className="flex items-center gap-1 rounded bg-slate-100 px-2 py-0.5 font-mono">
                          <Clock className="h-3 w-3 text-slate-400" />
                          {msg.metadata.total_latency_ms} ms
                        </span>
                        <span className="rounded bg-indigo-50 px-2 py-0.5 font-medium text-indigo-700">
                          {msg.metadata.final_context_chunks_count} chunks used
                        </span>
                        {msg.metadata.reranker_applied && (
                          <span className="rounded bg-emerald-50 px-2 py-0.5 font-medium text-emerald-700">
                            Cross-Encoder Reranked
                          </span>
                        )}
                        {msg.metadata.total_tokens && (
                          <span className="rounded bg-slate-100 px-2 py-0.5 font-mono">
                            {msg.metadata.total_tokens} tokens
                          </span>
                        )}
                        <button
                          onClick={() => handleCopy(msg.id, msg.content)}
                          className="flex items-center gap-1 text-slate-400 hover:text-slate-700 ml-auto"
                        >
                          {copiedId === msg.id ? (
                            <>
                              <Check className="h-3 w-3 text-emerald-600" />
                              <span className="text-emerald-600">Copied</span>
                            </>
                          ) : (
                            <>
                              <Copy className="h-3 w-3" />
                              <span>Copy</span>
                            </>
                          )}
                        </button>
                      </div>
                    )}

                    {/* Sources Collapsible Drawer */}
                    {msg.sources && msg.sources.length > 0 && (
                      <div className="rounded-xl border border-slate-200 bg-white p-2.5 space-y-2 w-full text-xs">
                        <button
                          type="button"
                          onClick={() => toggleSourceExpand(msg.id)}
                          className="flex items-center justify-between w-full text-[11px] font-semibold text-slate-700 hover:text-indigo-600"
                        >
                          <span className="flex items-center gap-1.5">
                            <FileText className="h-3.5 w-3.5 text-indigo-500" />
                            Attributed Sources ({msg.sources.length})
                          </span>
                          {expandedSources[msg.id] ? (
                            <ChevronUp className="h-3.5 w-3.5" />
                          ) : (
                            <ChevronDown className="h-3.5 w-3.5" />
                          )}
                        </button>

                        {expandedSources[msg.id] && (
                          <div className="space-y-1.5 pt-1 border-t border-slate-100">
                            {msg.sources.map((src, i) => (
                              <div
                                key={i}
                                className="rounded-lg bg-slate-50 p-2 text-[11px] space-y-1"
                              >
                                <div className="flex items-center justify-between">
                                  <span className="font-semibold text-slate-900 truncate max-w-xs">
                                    {src.filename || "Knowledge Document"}
                                  </span>
                                  {src.relevance_score !== null && (
                                    <span className="rounded bg-indigo-100 px-1.5 py-0.5 text-[9px] font-bold text-indigo-700 font-mono">
                                      Score: {src.relevance_score}
                                    </span>
                                  )}
                                </div>
                                <div className="flex gap-2 text-[10px] text-slate-500">
                                  {src.page_number && <span>Page {src.page_number}</span>}
                                  {src.chunk_index !== null && (
                                    <span>Chunk #{src.chunk_index}</span>
                                  )}
                                </div>
                                {src.snippet && (
                                  <p className="text-[10px] italic text-slate-600 border-l-2 border-indigo-400 pl-2 mt-1">
                                    &ldquo;{src.snippet}&rdquo;
                                  </p>
                                )}
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                )}
              </div>

              {msg.role === "user" && (
                <div className="flex h-8 w-8 shrink-0 select-none items-center justify-center rounded-lg bg-slate-800 text-white shadow-sm mt-1">
                  <UserIcon className="h-4 w-4" />
                </div>
              )}
            </div>
          ))
        )}

        {/* Loading Bubble */}
        {isLoading && (
          <div className="flex gap-3.5 items-start">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-600 text-white">
              <Bot className="h-4 w-4" />
            </div>
            <div className="rounded-2xl border border-slate-200 bg-white px-4 py-3 shadow-sm rounded-bl-none">
              <div className="flex items-center space-x-2">
                <span className="h-2 w-2 rounded-full bg-indigo-600 animate-bounce" />
                <span className="h-2 w-2 rounded-full bg-indigo-600 animate-bounce [animation-delay:0.2s]" />
                <span className="h-2 w-2 rounded-full bg-indigo-600 animate-bounce [animation-delay:0.4s]" />
                <span className="text-xs text-slate-400 pl-1 font-medium">
                  Retrieving & Reranking...
                </span>
              </div>
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Input Form Bar */}
      <div className="border-t border-slate-200 bg-white p-3 sm:p-4">
        <form onSubmit={handleSend} className="flex items-center gap-2">
          <Input
            placeholder="Ask anything about your knowledge base documents..."
            value={inputQuestion}
            onChange={(e) => setInputQuestion(e.target.value)}
            disabled={isLoading}
            className="h-10 text-xs sm:text-sm"
            autoFocus
          />
          <Button
            type="submit"
            disabled={isLoading || !inputQuestion.trim()}
            className="h-10 px-4"
          >
            <Send className="h-4 w-4 mr-1.5" />
            <span className="hidden sm:inline">Send</span>
          </Button>
        </form>
      </div>
    </div>
  );
}

