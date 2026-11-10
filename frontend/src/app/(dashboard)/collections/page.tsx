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
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Dialog,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
import {
  FolderKanban,
  Plus,
  RefreshCw,
  FileText,
  MessageSquare,
  ArrowRight,
  ShieldCheck,
} from "lucide-react";
import { kbService } from "@/services/kb.service";
import { documentService } from "@/services/document.service";
import { KnowledgeBase } from "@/types/kb";
import { formatDate } from "@/lib/utils";
import { toast } from "sonner";

export default function CollectionsPage() {
  const [knowledgeBases, setKnowledgeBases] = useState<KnowledgeBase[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  // Create Modal
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [kbName, setKbName] = useState("");
  const [isCreating, setIsCreating] = useState(false);

  const loadData = async () => {
    setIsLoading(true);
    try {
      const res = await kbService.listKnowledgeBases();
      setKnowledgeBases(res.items || []);
    } catch {
      toast.error("Failed to load knowledge bases");
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleCreateSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!kbName.trim()) return;

    setIsCreating(true);
    try {
      await kbService.createKnowledgeBase(kbName.trim());
      toast.success("Collection created successfully");
      setIsCreateOpen(false);
      setKbName("");
      loadData();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Failed to create";
      toast.error("Error creating collection", { description: msg });
    } finally {
      setIsCreating(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">
            Knowledge Base Collections
          </h2>
          <p className="text-xs text-slate-500 sm:text-sm">
            Logical partitions for isolating documents within your tenant.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={loadData}
            disabled={isLoading}
          >
            <RefreshCw className={`h-4 w-4 mr-1.5 ${isLoading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
          <Button
            size="sm"
            onClick={() => setIsCreateOpen(true)}
            className="shadow-sm"
          >
            <Plus className="h-4 w-4 mr-1.5" />
            New Collection
          </Button>
        </div>
      </div>

      {/* Grid of Knowledge Bases */}
      {isLoading ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Skeleton className="h-48 w-full rounded-xl" />
          <Skeleton className="h-48 w-full rounded-xl" />
          <Skeleton className="h-48 w-full rounded-xl" />
        </div>
      ) : knowledgeBases.length === 0 ? (
        <Card className="flex flex-col items-center justify-center p-12 text-center">
          <FolderKanban className="h-12 w-12 text-slate-300 mb-3" />
          <h3 className="text-base font-semibold text-slate-900">
            No collections created yet
          </h3>
          <p className="text-xs text-slate-500 max-w-sm mt-1">
            Collections group related documents for targeted retrieval queries.
          </p>
          <Button
            size="sm"
            className="mt-4"
            onClick={() => setIsCreateOpen(true)}
          >
            <Plus className="mr-2 h-4 w-4" />
            Create First Collection
          </Button>
        </Card>
      ) : (
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {knowledgeBases.map((kb) => (
            <Card
              key={kb.id}
              className="flex flex-col justify-between hover:border-indigo-300 hover:shadow-md transition-all duration-200"
            >
              <CardHeader className="pb-3">
                <div className="flex items-start justify-between">
                  <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
                    <FolderKanban className="h-5 w-5" />
                  </div>
                  <Badge variant="success" className="capitalize text-[10px]">
                    {kb.status}
                  </Badge>
                </div>
                <CardTitle className="text-base font-bold text-slate-900 mt-3 truncate">
                  {kb.name}
                </CardTitle>
                <CardDescription className="text-xs text-slate-400 font-mono">
                  ID: {kb.id}
                </CardDescription>
              </CardHeader>

              <CardContent className="space-y-4 pt-0">
                <div className="flex items-center justify-between border-t border-slate-100 pt-3 text-xs text-slate-500">
                  <span>Created</span>
                  <span className="font-medium text-slate-700">
                    {formatDate(kb.created_at)}
                  </span>
                </div>

                <div className="flex items-center gap-2 pt-1">
                  <Link href={`/documents?kb=${kb.id}`} className="flex-1">
                    <Button variant="outline" size="sm" className="w-full text-xs">
                      <FileText className="mr-1.5 h-3.5 w-3.5 text-slate-500" />
                      Documents
                    </Button>
                  </Link>
                  <Link href={`/chat?kb=${kb.id}`} className="flex-1">
                    <Button size="sm" className="w-full text-xs">
                      <MessageSquare className="mr-1.5 h-3.5 w-3.5" />
                      Query
                    </Button>
                  </Link>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {/* Create Collection Dialog */}
      <Dialog open={isCreateOpen} onOpenChange={setIsCreateOpen}>
        <form onSubmit={handleCreateSubmit}>
          <DialogHeader>
            <DialogTitle>Create New Collection</DialogTitle>
            <DialogDescription>
              A collection is a dedicated knowledge partition isolated to your current tenant.
            </DialogDescription>
          </DialogHeader>

          <div className="py-4 space-y-3">
            <label className="text-xs font-semibold text-slate-700">
              Collection Name
            </label>
            <Input
              placeholder="e.g. Hotel Operations or Technical Documentation"
              value={kbName}
              onChange={(e) => setKbName(e.target.value)}
              required
              autoFocus
            />
          </div>

          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => setIsCreateOpen(false)}
              disabled={isCreating}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={isCreating || !kbName.trim()}>
              {isCreating ? "Creating..." : "Create Collection"}
            </Button>
          </DialogFooter>
        </form>
      </Dialog>
    </div>
  );
}

