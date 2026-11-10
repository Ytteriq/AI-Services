"use client";

import React, { useState } from "react";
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
} from "lucide-react";
import { toast } from "sonner";

interface SavedConversation {
  id: string;
  title: string;
  lastMessage: string;
  queryCount: number;
  updatedAt: string;
  kbName: string;
  messages: Array<{ role: "user" | "assistant"; text: string; time: string }>;
}

const mockConversations: SavedConversation[] = [
  {
    id: "conv-101",
    title: "Hotel Check-In Policies & Pet Amenities",
    lastMessage: "Check-in begins at 2:00 PM. Pets are welcome with a deposit.",
    queryCount: 4,
    updatedAt: "2026-11-06T10:15:00Z",
    kbName: "Hotel Information",
    messages: [
      { role: "user", text: "What time is check-in?", time: "10:12 AM" },
      { role: "assistant", text: "Check-in begins at 2:00 PM every afternoon.", time: "10:12 AM" },
      { role: "user", text: "Are pets allowed in standard suites?", time: "10:14 AM" },
      { role: "assistant", text: "Yes, well-behaved pets under 40 lbs are permitted in standard rooms with a $50 refundable deposit.", time: "10:15 AM" },
    ],
  },
  {
    id: "conv-102",
    title: "Wi-Fi Access & Conference Room Booking",
    lastMessage: "The guest network is Aurora-Guest with no password required.",
    queryCount: 2,
    updatedAt: "2026-11-05T16:30:00Z",
    kbName: "Hotel Information",
    messages: [
      { role: "user", text: "What is the Wi-Fi network?", time: "04:29 PM" },
      { role: "assistant", text: "Connect to 'Aurora-Guest'. No password is required, simply accept the terms in your browser.", time: "04:30 PM" },
    ],
  },
  {
    id: "conv-103",
    title: "Product Return Window & Restocking Fee",
    lastMessage: "Items may be returned within 30 days in original packaging.",
    queryCount: 3,
    updatedAt: "2026-11-04T12:00:00Z",
    kbName: "Retail Store Policies",
    messages: [
      { role: "user", text: "What is your return policy?", time: "11:58 AM" },
      { role: "assistant", text: "Unopened merchandise can be returned within 30 days for a full refund.", time: "12:00 PM" },
    ],
  },
];

export default function ConversationsPage() {
  const [conversations, setConversations] = useState<SavedConversation[]>(mockConversations);
  const [search, setSearch] = useState("");
  const [activeConv, setActiveConv] = useState<SavedConversation | null>(mockConversations[0]);

  const filtered = conversations.filter(
    (c) =>
      c.title.toLowerCase().includes(search.toLowerCase()) ||
      c.lastMessage.toLowerCase().includes(search.toLowerCase())
  );

  const handleExport = (conv: SavedConversation) => {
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

  const handleDelete = (id: string) => {
    setConversations((prev) => prev.filter((c) => c.id !== id));
    if (activeConv?.id === id) {
      setActiveConv(null);
    }
    toast.success("Conversation deleted");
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

        <Link href="/chat">
          <Button size="sm">
            <MessageSquare className="mr-1.5 h-4 w-4" />
            New Chat Session
          </Button>
        </Link>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left Conversation List */}
        <div className="lg:col-span-5 space-y-4">
          <div className="relative">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <Input
              placeholder="Search conversations..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9 text-xs"
            />
          </div>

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
                    <span className="text-[10px] text-slate-400">
                      {new Date(conv.updatedAt).toLocaleDateString()}
                    </span>
                  </div>

                  <p className="text-[11px] text-slate-500 line-clamp-1 mt-1">
                    {conv.lastMessage}
                  </p>

                  <div className="flex items-center justify-between pt-2 mt-2 border-t border-slate-100 text-[10px]">
                    <span className="text-indigo-600 font-medium">
                      {conv.kbName}
                    </span>
                    <span className="text-slate-400">
                      {conv.queryCount} messages
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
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
                    Partition: {activeConv.kbName} • {activeConv.queryCount} exchanges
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
                    className="h-8 text-xs text-red-600 hover:bg-red-50"
                    onClick={() => handleDelete(activeConv.id)}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </CardHeader>

              <CardContent className="flex-1 p-4 space-y-4 overflow-y-auto max-h-[500px]">
                {activeConv.messages.map((m, i) => (
                  <div
                    key={i}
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
                      <p className="leading-relaxed">{m.text}</p>
                      <span className={`block text-[9px] mt-1 text-right ${
                        m.role === "user" ? "text-indigo-200" : "text-slate-400"
                      }`}>
                        {m.time}
                      </span>
                    </div>
                    {m.role === "user" && (
                      <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-slate-800 text-white">
                        <User className="h-3.5 w-3.5" />
                      </div>
                    )}
                  </div>
                ))}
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

