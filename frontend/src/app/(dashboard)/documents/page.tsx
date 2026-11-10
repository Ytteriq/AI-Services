"use client";

import React, { useEffect, useState, useRef } from "react";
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
  FileText,
  Upload,
  Trash2,
  Search,
  RefreshCw,
  FolderKanban,
  FileUp,
  AlertCircle,
  CheckCircle,
  ExternalLink,
  Info,
} from "lucide-react";
import { documentService } from "@/services/document.service";
import { kbService } from "@/services/kb.service";
import { DataSource } from "@/types/document";
import { KnowledgeBase } from "@/types/kb";
import { formatDate } from "@/lib/utils";
import { toast } from "sonner";

export default function DocumentsPage() {
  const [sources, setSources] = useState<DataSource[]>([]);
  const [knowledgeBases, setKnowledgeBases] = useState<KnowledgeBase[]>([]);
  const [selectedKbId, setSelectedKbId] = useState<string>("");
  const [searchQuery, setSearchQuery] = useState("");
  const [isLoading, setIsLoading] = useState(true);

  // Upload modal state
  const [isUploadOpen, setIsUploadOpen] = useState(false);
  const [uploadKbId, setUploadKbId] = useState<string>("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Document details drawer/modal
  const [selectedSource, setSelectedSource] = useState<DataSource | null>(null);

  // Delete modal state
  const [sourceToDelete, setSourceToDelete] = useState<DataSource | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  const loadData = async () => {
    setIsLoading(true);
    try {
      const [kbs, srcs] = await Promise.all([
        kbService.listKnowledgeBases(),
        documentService.listSources(selectedKbId || undefined),
      ]);
      setKnowledgeBases(kbs.items || []);
      setSources(srcs.items || []);
      if (!uploadKbId && kbs.items && kbs.items.length > 0) {
        setUploadKbId(kbs.items[0].id);
      }
    } catch {
      toast.error("Failed to load documents");
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [selectedKbId]);

  const handleDrag = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === "dragenter" || e.type === "dragover") {
      setDragActive(true);
    } else if (e.type === "dragleave") {
      setDragActive(false);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      setSelectedFile(e.dataTransfer.files[0]);
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      setSelectedFile(e.target.files[0]);
    }
  };

  const handleUploadSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile) {
      toast.error("Please choose a file to upload.");
      return;
    }
    if (!uploadKbId) {
      toast.error("Please select a target Knowledge Base.");
      return;
    }

    setIsUploading(true);
    setUploadProgress(10);
    try {
      await documentService.uploadDocument(
        uploadKbId,
        selectedFile,
        (progress) => {
          setUploadProgress(progress);
        }
      );
      toast.success("Document uploaded successfully!", {
        description: "Extraction and embedding pipeline triggered.",
      });
      setIsUploadOpen(false);
      setSelectedFile(null);
      setUploadProgress(null);
      loadData();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Upload failed";
      toast.error("Upload error", { description: msg });
    } finally {
      setIsUploading(false);
    }
  };

  const handleDeleteSource = async () => {
    if (!sourceToDelete) return;
    const targetId = sourceToDelete.id || sourceToDelete.source_id;
    if (!targetId) return;
    setIsDeleting(true);
    try {
      await documentService.deleteSource(targetId);
      toast.success("Document deleted");
      setSourceToDelete(null);
      loadData();
    } catch {
      toast.error("Failed to delete document");
    } finally {
      setIsDeleting(false);
    }
  };

  const filteredSources = sources.filter((s) => {
    const name = s.original_filename || s.source_url || "";
    return name.toLowerCase().includes(searchQuery.toLowerCase());
  });

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">
            Knowledge Documents
          </h2>
          <p className="text-xs text-slate-500 sm:text-sm">
            Upload and manage tenant-isolated documents for hybrid semantic retrieval.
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
            onClick={() => setIsUploadOpen(true)}
            className="shadow-sm"
          >
            <Upload className="h-4 w-4 mr-1.5" />
            Upload Document
          </Button>
        </div>
      </div>

      {/* Filter and Search Bar */}
      <Card>
        <CardContent className="p-4">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="relative flex-1 max-w-md">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <Input
                placeholder="Search documents by filename..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="pl-9 text-xs"
              />
            </div>

            <div className="flex items-center gap-2">
              <label className="text-xs font-semibold text-slate-500">
                Collection:
              </label>
              <select
                value={selectedKbId}
                onChange={(e) => setSelectedKbId(e.target.value)}
                className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-700 shadow-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="">All Collections</option>
                {knowledgeBases.map((kb) => (
                  <option key={kb.id} value={kb.id}>
                    {kb.name}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Documents Table */}
      <Card>
        <CardContent className="p-0">
          {isLoading ? (
            <div className="p-6 space-y-4">
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
            </div>
          ) : filteredSources.length === 0 ? (
            <div className="flex flex-col items-center justify-center p-12 text-center">
              <FileText className="h-12 w-12 text-slate-300 mb-3" />
              <h3 className="text-sm font-semibold text-slate-900">
                No documents found
              </h3>
              <p className="text-xs text-slate-500 max-w-sm mt-1">
                {searchQuery
                  ? "No documents match your search criteria."
                  : "Upload PDF, DOCX, or TXT files to populate this knowledge base."}
              </p>
              {!searchQuery && (
                <Button
                  size="sm"
                  className="mt-4"
                  onClick={() => setIsUploadOpen(true)}
                >
                  <Upload className="mr-2 h-4 w-4" />
                  Upload Document
                </Button>
              )}
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200/80">
                  <tr className="text-slate-600 font-semibold">
                    <th className="py-3 px-4">Document Name</th>
                    <th className="py-3 px-4">Type</th>
                    <th className="py-3 px-4">Status</th>
                    <th className="py-3 px-4">Created Date</th>
                    <th className="py-3 px-4 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-slate-700">
                  {filteredSources.map((source) => {
                    const docId = source.id || source.source_id || "";
                    return (
                    <tr
                      key={docId || Math.random().toString()}
                      className="hover:bg-slate-50/60 transition-colors"
                    >
                      <td className="py-3.5 px-4 font-medium text-slate-900">
                        <div className="flex items-center gap-2.5">
                          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
                            <FileText className="h-4 w-4" />
                          </div>
                          <div className="overflow-hidden">
                            <p className="truncate font-medium text-slate-900 max-w-xs sm:max-w-md">
                              {source.original_filename ||
                                source.source_url ||
                                "Document"}
                            </p>
                            <p className="text-[10px] text-slate-400 font-mono">
                              ID: {docId ? docId.slice(0, 8) + "..." : "—"}
                            </p>
                          </div>
                        </div>
                      </td>
                      <td className="py-3.5 px-4 capitalize text-slate-600">
                        {source.source_type}
                      </td>
                      <td className="py-3.5 px-4">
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
                      <td className="py-3.5 px-4 text-slate-400">
                        {formatDate(source.created_at)}
                      </td>
                      <td className="py-3.5 px-4 text-right">
                        <div className="flex items-center justify-end gap-1">
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-8 w-8 p-0 text-slate-500 hover:text-indigo-600"
                            onClick={() => setSelectedSource(source)}
                            title="Inspect metadata"
                          >
                            <Info className="h-4 w-4" />
                          </Button>
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-8 w-8 p-0 text-slate-500 hover:text-red-600"
                            onClick={() => setSourceToDelete(source)}
                            title="Delete document"
                          >
                            <Trash2 className="h-4 w-4" />
                          </Button>
                        </div>
                      </td>
                    </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Upload Dialog */}
      <Dialog open={isUploadOpen} onOpenChange={setIsUploadOpen}>
        <form onSubmit={handleUploadSubmit}>
          <DialogHeader>
            <DialogTitle>Upload Knowledge Document</DialogTitle>
            <DialogDescription>
              Supported formats: PDF, DOCX, TXT, MD. The file will be chunked, embedded with Sentence-Transformers, and stored in Qdrant.
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-4 py-2">
            <div className="space-y-1.5">
              <label className="text-xs font-semibold text-slate-700">
                Target Knowledge Base
              </label>
              {knowledgeBases.length === 0 ? (
                <p className="text-xs text-amber-600">
                  No knowledge bases found. Please create one in Collections first.
                </p>
              ) : (
                <select
                  value={uploadKbId}
                  onChange={(e) => setUploadKbId(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-800 shadow-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  required
                >
                  {knowledgeBases.map((kb) => (
                    <option key={kb.id} value={kb.id}>
                      {kb.name}
                    </option>
                  ))}
                </select>
              )}
            </div>

            {/* Drop Zone */}
            <div
              onDragEnter={handleDrag}
              onDragLeave={handleDrag}
              onDragOver={handleDrag}
              onDrop={handleDrop}
              onClick={() => fileInputRef.current?.click()}
              className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed p-6 text-center cursor-pointer transition-colors ${
                dragActive
                  ? "border-indigo-600 bg-indigo-50/50"
                  : selectedFile
                  ? "border-emerald-500 bg-emerald-50/30"
                  : "border-slate-200 hover:border-indigo-400 bg-slate-50/50"
              }`}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,.docx,.txt,.md,.markdown"
                onChange={handleFileChange}
                className="hidden"
              />
              {selectedFile ? (
                <div className="space-y-1">
                  <CheckCircle className="mx-auto h-8 w-8 text-emerald-600" />
                  <p className="text-xs font-semibold text-slate-800">
                    {selectedFile.name}
                  </p>
                  <p className="text-[11px] text-slate-500">
                    {(selectedFile.size / 1024).toFixed(1)} KB — Ready to upload
                  </p>
                </div>
              ) : (
                <div className="space-y-1">
                  <FileUp className="mx-auto h-8 w-8 text-slate-400" />
                  <p className="text-xs font-medium text-slate-700">
                    Drag and drop your file here, or{" "}
                    <span className="text-indigo-600 font-semibold">browse</span>
                  </p>
                  <p className="text-[10px] text-slate-400">
                    PDF, DOCX, TXT, or MD up to 25 MB
                  </p>
                </div>
              )}
            </div>

            {/* Progress indicator */}
            {uploadProgress !== null && (
              <div className="space-y-1.5">
                <div className="flex justify-between text-xs text-slate-600">
                  <span>Uploading to Cloudflare R2...</span>
                  <span>{uploadProgress}%</span>
                </div>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                  <div
                    className="h-full bg-indigo-600 transition-all duration-300"
                    style={{ width: `${uploadProgress}%` }}
                  />
                </div>
              </div>
            )}
          </div>

          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => setIsUploadOpen(false)}
              disabled={isUploading}
            >
              Cancel
            </Button>
            <Button
              type="submit"
              disabled={isUploading || !selectedFile || !uploadKbId}
            >
              {isUploading ? "Uploading..." : "Upload & Ingest"}
            </Button>
          </DialogFooter>
        </form>
      </Dialog>

      {/* Delete Confirmation Dialog */}
      <Dialog
        open={!!sourceToDelete}
        onOpenChange={(open) => !open && setSourceToDelete(null)}
      >
        <DialogHeader>
          <div className="flex items-center gap-2 text-red-600 mb-1">
            <AlertCircle className="h-5 w-5" />
            <DialogTitle>Delete Knowledge Document</DialogTitle>
          </div>
          <DialogDescription>
            Are you sure you want to delete &ldquo;{sourceToDelete?.original_filename}&rdquo;?
            This will purge its dense vectors from Qdrant and remove R2 storage objects. This action cannot be undone.
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button
            variant="outline"
            onClick={() => setSourceToDelete(null)}
            disabled={isDeleting}
          >
            Cancel
          </Button>
          <Button
            variant="destructive"
            onClick={handleDeleteSource}
            disabled={isDeleting}
          >
            {isDeleting ? "Deleting..." : "Delete Document"}
          </Button>
        </DialogFooter>
      </Dialog>

      {/* Metadata Detail Dialog */}
      <Dialog
        open={!!selectedSource}
        onOpenChange={(open) => !open && setSelectedSource(null)}
      >
        <DialogHeader>
          <DialogTitle>Document Metadata</DialogTitle>
          <DialogDescription>
            Internal storage & ingestion details for this data source.
          </DialogDescription>
        </DialogHeader>
        {selectedSource && (
          <div className="space-y-3 py-2 text-xs">
            <div className="rounded-lg bg-slate-50 p-3 space-y-2 border border-slate-100">
              <div className="flex justify-between">
                <span className="text-slate-500 font-medium">Source ID:</span>
                <span className="font-mono text-slate-800">{selectedSource.id || selectedSource.source_id}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500 font-medium">Filename:</span>
                <span className="text-slate-800 font-semibold">{selectedSource.original_filename}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500 font-medium">Status:</span>
                <Badge variant={selectedSource.status === "ready" ? "success" : "warning"}>
                  {selectedSource.status}
                </Badge>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500 font-medium">Created:</span>
                <span className="text-slate-700">{formatDate(selectedSource.created_at)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500 font-medium">SHA-256 Hash:</span>
                <span className="font-mono text-[10px] text-slate-600 truncate max-w-xs">
                  {selectedSource.content_hash || "Calculated"}
                </span>
              </div>
            </div>
          </div>
        )}
        <DialogFooter>
          <Button onClick={() => setSelectedSource(null)}>Close</Button>
        </DialogFooter>
      </Dialog>
    </div>
  );
}

