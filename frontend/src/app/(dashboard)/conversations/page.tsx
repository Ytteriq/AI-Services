"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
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
  MessagesSquare,
  Search,
  MessageSquare,
  Clock,
  Download,
  Trash2,
  ExternalLink,
  ChevronRight,
  Bot,
  User,
  RefreshCw,
  Globe,
  Sparkles,
} from "lucide-react";
import { toast } from "sonner";
import { conversationService } from "@/services/conversation.service";
import { ConversationSummary } from "@/types/conversation";

export default function ConversationsPage() {
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [search, setSearch] = useState("");
  const [activeConv, setActiveConv] = useState<ConversationSummary | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isDeleting, setIsDeleting] = useState(false);

  const fetchConversations = async () => {
    setIsLoading(true);
    try {
      const res = await conversationService.listConversations();
      const items = res.items || [];
      setConversations(items);
      if (items.length > 0 && !activeConv) {
        setActiveConv(items[0]);
      } else if (items.length > 0 && activeConv) {
        // Refresh active conversation if it still exists
        const found = items.find((c) => c.id === activeConv.id);
        setActiveConv(found || items[0]);
      } else {
        setActiveConv(null);
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Failed to load conversations.";
      toast.error("Failed to fetch conversations", { description: msg });
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchConversations();
  }, []);

  const filtered = conversations.filter(
    (c) =>
      c.title.toLowerCase().includes(search.toLowerCase()) ||
      c.last_message.toLowerCase().includes(search.toLowerCase()) ||
      (c.visitor_id && c.visitor_id.toLowerCase().includes(search.toLowerCase())) ||
      (c.origin_domain && c.origin_domain.toLowerCase().includes(search.toLowerCase()))
  );

  const handleExport = (conv: ConversationSummary) => {
    const dataStr =
      "data:text/json;charset=utf-8," +
      encodeURIComponent(JSON.stringify(conv, null, 2));
    const downloadAnchor = document.createElement("a");
    downloadAnchor.setAttribute("href", dataStr);
    downloadAnchor.setAttribute("download", `${conv.id}_transcript.json`);
    document.body.appendChild(downloadAnchor);
    downloadAnchor.click();
    downloadAnchor.remove();
    toast.success("Transcript downloaded as JSON");
  };

  const handleDelete = async (id: string) => {
    if (!confirm("Are you sure you want to permanently delete this conversation?")) {
      return;
    }
    setIsDeleting(true);
    try {
      await conversationService.deleteConversation(id);
      setConversations((prev) => prev.filter((c) => c.id !== id));
      if (activeConv?.id === id) {
        const remaining = conversations.filter((c) => c.id !== id);
        setActiveConv(remaining.length > 0 ? remaining[0] : null);
      }
      toast.success("Conversation deleted successfully");
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Failed to delete conversation.";
      toast.error("Delete failed", { description: msg });
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">
            Saved Conversations
          </h2>
          <p className="text-xs text-slate-500 sm:text-sm">
            Review and export past RAG chat sessions with customer attribution.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={fetchConversations}
            disabled={isLoading}
            className="text-xs"
          >
            <RefreshCw className={`mr-1.5 h-3.5 w-3.5 ${isLoading ? "animate-spin" : ""}`} />
            Refresh
          </Button>

          <Link href="/chat">
            <Button size="sm">
              <MessageSquare className="mr-1.5 h-4 w-4" />
              New Chat Session
            </Button>
          </Link>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left Conversation List */}
        <div className="lg:col-span-5 space-y-4">
          <div className="relative">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <Input
              placeholder="Search by topic, question, or visitor..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9 text-xs"
            />
          </div>

          {isLoading ? (
            <div className="space-y-2">
              {[1, 2, 3].map((i) => (
                <div key={i} className="h-24 rounded-xl border border-slate-200 bg-slate-50/50 animate-pulse" />
              ))}
            </div>
          ) : filtered.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-200 p-8 text-center bg-white">
              <MessagesSquare className="mx-auto h-8 w-8 text-slate-300" />
              <p className="mt-2 text-xs font-semibold text-slate-700">No conversations found</p>
              <p className="mt-1 text-[11px] text-slate-400">
                {search ? "Try adjusting your search query." : "Start chatting in the playground or on your website widget."}
              </p>
              {!search && (
                <Link href="/chat">
                  <Button size="sm" variant="outline" className="mt-3 text-xs">
                    Start a Playground Session
                  </Button>
                </Link>
              )}
            </div>
          ) : (
            <div className="space-y-2">
              {filtered.map((conv) => {
                const isSelected = activeConv?.id === conv.id;
                return (
                  <div
                    key={conv.id}
                    onClick={() => setActiveConv(conv)}
                    className={`cursor-pointer rounded-xl border p-3.5 transition-all ${
                      isSelected
                        ? "border-indigo-600 bg-indigo-50/40 shadow-sm"
                        : "border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50/60"
                    }`}
                  >
                    <div className="flex items-start justify-between">
                      <h4 className="font-semibold text-xs text-slate-900 truncate max-w-[220px]">
                        {conv.title}
                      </h4>
                      <span className="text-[10px] text-slate-400 shrink-0">
                        {new Date(conv.updated_at).toLocaleDateString()}
                      </span>
                    </div>

                    <p className="text-[11px] text-slate-500 line-clamp-1 mt-1">
                      {conv.last_message}
                    </p>

                    <div className="flex items-center justify-between pt-2 mt-2 border-t border-slate-100 text-[10px]">
                      <span className="text-indigo-600 font-medium flex items-center gap-1">
                        {conv.origin_domain && conv.origin_domain.toLowerCase() !== "playground" ? (
                          <Globe className="h-3 w-3" />
                        ) : (
                          <Sparkles className="h-3 w-3" />
                        )}
                        {conv.kb_name}
                      </span>
                      <span className="text-slate-400">
                        {conv.message_count} messages
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Right Active Conversation Detail Pane */}
        <div className="lg:col-span-7">
          {activeConv ? (
            <Card className="h-full flex flex-col">
              <CardHeader className="border-b border-slate-100 pb-3 flex flex-row items-center justify-between">
                <div>
                  <CardTitle className="text-sm font-bold text-slate-900">
                    {activeConv.title}
                  </CardTitle>
                  <CardDescription className="text-xs">
                    Partition: {activeConv.kb_name} • {activeConv.query_count} user queries • {activeConv.message_count} total messages
                  </CardDescription>
                </div>

                <div className="flex items-center gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    className="h-8 text-xs"
                    onClick={() => handleExport(activeConv)}
                  >
                    <Download className="mr-1 h-3.5 w-3.5" />
                    Export
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={isDeleting}
                    className="h-8 text-xs text-red-600 hover:bg-red-50 hover:text-red-700"
                    onClick={() => handleDelete(activeConv.id)}
                    title="Delete conversation"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </CardHeader>

              <CardContent className="flex-1 p-4 space-y-4 overflow-y-auto max-h-[550px]">
                {activeConv.messages.length === 0 ? (
                  <p className="text-xs text-slate-400 text-center py-8">No messages in this conversation session.</p>
                ) : (
                  activeConv.messages.map((m, i) => (
                    <div
                      key={m.id || i}
                      className={`flex gap-3 text-xs ${
                        m.role === "user" ? "justify-end" : "justify-start"
                      }`}
                    >
                      {m.role === "assistant" && (
                        <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-indigo-600 text-white">
                          <Bot className="h-3.5 w-3.5" />
                        </div>
                      )}
                      <div
                        className={`rounded-xl p-3 max-w-md ${
                          m.role === "user"
                            ? "bg-indigo-600 text-white rounded-br-none"
                            : "border border-slate-200 bg-slate-50 text-slate-900 rounded-bl-none"
                        }`}
                      >
                        <p className="leading-relaxed whitespace-pre-wrap">{m.text}</p>

                        <span
                          className={`block text-[9px] mt-1 text-right ${
                            m.role === "user" ? "text-indigo-200" : "text-slate-400"
                          }`}
                        >
                          {m.time}
                          {m.latency_ms ? ` • ${m.latency_ms}ms` : ""}
                        </span>
                      </div>
                      {m.role === "user" && (
                        <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-slate-800 text-white">
                          <User className="h-3.5 w-3.5" />
                        </div>
                      )}
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
          ) : (
            <Card className="flex h-full items-center justify-center p-12 text-center">
              <MessagesSquare className="h-10 w-10 text-slate-300 mb-2" />
              <p className="text-xs text-slate-500">
                Select a conversation on the left to inspect transcripts.
              </p>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
