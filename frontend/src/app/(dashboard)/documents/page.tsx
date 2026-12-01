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
  Globe,
  SlidersHorizontal,
  ChevronDown,
  ChevronUp,
  Layers,
  Sparkles,
  Loader2,
  Clock,
} from "lucide-react";
import { documentService } from "@/services/document.service";
import { kbService } from "@/services/kb.service";
import {
  DataSource,
  SourcePageSummary,
  WebsiteCrawlStatusResponse,
} from "@/types/document";
import { KnowledgeBase } from "@/types/kb";
import { formatDate } from "@/lib/utils";
import { toast } from "sonner";

export default function DocumentsPage() {
  const [sources, setSources] = useState<DataSource[]>([]);
  const [knowledgeBases, setKnowledgeBases] = useState<KnowledgeBase[]>([]);
  const [selectedKbId, setSelectedKbId] = useState<string>("");
  const [searchQuery, setSearchQuery] = useState("");
  const [isLoading, setIsLoading] = useState(true);

  // Ingestion Modal State (Tab: "upload" | "website")
  const [isIngestOpen, setIsIngestOpen] = useState(false);
  const [activeTab, setActiveTab] = useState<"upload" | "website">("upload");
  const [targetKbId, setTargetKbId] = useState<string>("");

  // Upload Tab State
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Website Tab State
  const [websiteUrl, setWebsiteUrl] = useState("");
  const [crawlEntireWebsite, setCrawlEntireWebsite] = useState(false);
  const [maxPages, setMaxPages] = useState<number>(7);
  const [maxDepth, setMaxDepth] = useState<number>(2);
  const [includeSubpages, setIncludeSubpages] = useState(true);
  const [respectRobotsTxt, setRespectRobotsTxt] = useState(true);
  const [showAdvancedSettings, setShowAdvancedSettings] = useState(false);
  const [isScraping, setIsScraping] = useState(false);
  const [activeCrawlSourceId, setActiveCrawlSourceId] = useState<string | null>(null);
  const [crawlStatus, setCrawlStatus] = useState<WebsiteCrawlStatusResponse | null>(null);

  // Document details drawer/modal
  const [selectedSource, setSelectedSource] = useState<DataSource | null>(null);

  // Website pages view modal
  const [pagesSource, setPagesSource] = useState<DataSource | null>(null);
  const [pagesList, setPagesList] = useState<SourcePageSummary[]>([]);
  const [isLoadingPages, setIsLoadingPages] = useState(false);

  // Delete modal state
  const [sourceToDelete, setSourceToDelete] = useState<DataSource | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  // Refreshing website state
  const [refreshingSourceId, setRefreshingSourceId] = useState<string | null>(null);
  const [isCreatingDefaultKb, setIsCreatingDefaultKb] = useState(false);

  const handleQuickCreateKb = async () => {
    setIsCreatingDefaultKb(true);
    try {
      const created = await kbService.createKnowledgeBase("Default Knowledge Base");
      setKnowledgeBases((prev) => [created, ...prev]);
      setTargetKbId(created.id);
      toast.success("Created 'Default Knowledge Base'");
    } catch {
      toast.error("Failed to create knowledge base");
    } finally {
      setIsCreatingDefaultKb(false);
    }
  };

  const loadData = async () => {
    setIsLoading(true);
    try {
      const [kbs, srcs] = await Promise.all([
        kbService.listKnowledgeBases(),
        documentService.listSources(selectedKbId || undefined),
      ]);
      setKnowledgeBases(kbs.items || []);
      setSources(srcs.items || []);
      if (!targetKbId && kbs.items && kbs.items.length > 0) {
        setTargetKbId(kbs.items[0].id);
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

  // Polling for active website scraping progress
  useEffect(() => {
    if (!activeCrawlSourceId) return;

    let isSubscribed = true;
    const interval = setInterval(async () => {
      try {
        const statusRes = await documentService.getCrawlStatus(activeCrawlSourceId);
        if (!isSubscribed) return;
        setCrawlStatus(statusRes);

        if (statusRes.status === "completed" || statusRes.status === "failed") {
          setIsScraping(false);
          loadData();
          if (statusRes.status === "completed") {
            toast.success("Website scraping completed!", {
              description: `Successfully ingested ${statusRes.pages_completed} pages into vector store.`,
            });
          } else {
            toast.error("Website scraping finished with errors", {
              description: statusRes.error_message || "Could not scrape pages.",
            });
          }
        }
      } catch (err) {
        logger_error("Polling crawl status failed", err);
      }
    }, 1500);

    return () => {
      isSubscribed = false;
      clearInterval(interval);
    };
  }, [activeCrawlSourceId]);

  function logger_error(msg: string, err: unknown) {
    console.error(msg, err);
  }

  // File drag handlers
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

  // Submit file upload
  const handleUploadSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile) {
      toast.error("Please choose a file to upload.");
      return;
    }
    if (!targetKbId) {
      toast.error("Please select a target Knowledge Base.");
      return;
    }

    setIsUploading(true);
    setUploadProgress(10);
    try {
      await documentService.uploadDocument(
        targetKbId,
        selectedFile,
        (progress) => setUploadProgress(progress)
      );
      toast.success("Document uploaded successfully!", {
        description: "Extraction and embedding pipeline triggered.",
      });
      setIsIngestOpen(false);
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

  // Submit website scraping
  const handleWebsiteSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!websiteUrl) {
      toast.error("Please enter a valid website URL.");
      return;
    }
    if (!targetKbId) {
      toast.error("Please select a target Knowledge Base.");
      return;
    }

    setIsScraping(true);
    setCrawlStatus(null);
    try {
      const res = await documentService.scrapeWebsite(targetKbId, {
        url: websiteUrl.trim(),
        crawl_entire_website: crawlEntireWebsite,
        max_pages: maxPages,
        max_depth: maxDepth,
        include_subpages: includeSubpages,
        respect_robots_txt: respectRobotsTxt,
      });

      setActiveCrawlSourceId(res.source_id);
      toast.info("Website scraping started", {
        description: "Crawler launched in background. Monitoring progress...",
      });
      loadData();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Scraping failed";
      toast.error("Scraping error", { description: msg });
      setIsScraping(false);
    }
  };

  // Trigger rescrape / refresh
  const handleRefreshWebsite = async (sourceId: string) => {
    setRefreshingSourceId(sourceId);
    try {
      await documentService.refreshWebsite(sourceId);
      toast.success("Website rescrape queued", {
        description: "Updating changed pages and refreshing vector store.",
      });
      loadData();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Refresh failed";
      toast.error("Refresh error", { description: msg });
    } finally {
      setRefreshingSourceId(null);
    }
  };

  // Open pages modal for a website source
  const handleViewPages = async (source: DataSource) => {
    const sId = source.id || source.source_id;
    if (!sId) return;
    setPagesSource(source);
    setIsLoadingPages(true);
    try {
      const res = await documentService.listPages(sId);
      setPagesList(res.items || []);
    } catch {
      toast.error("Failed to load website pages");
    } finally {
      setIsLoadingPages(false);
    }
  };

  // Delete an individual page
  const handleDeletePage = async (pageId: string) => {
    if (!pagesSource) return;
    const sId = pagesSource.id || pagesSource.source_id;
    if (!sId) return;
    try {
      await documentService.deletePage(sId, pageId);
      setPagesList((prev) => prev.filter((p) => p.id !== pageId));
      toast.success("Page removed from knowledge base");
    } catch {
      toast.error("Failed to remove page");
    }
  };

  // Delete entire source
  const handleDeleteSource = async () => {
    if (!sourceToDelete) return;
    const targetId = sourceToDelete.id || sourceToDelete.source_id;
    if (!targetId) return;
    setIsDeleting(true);
    try {
      await documentService.deleteSource(targetId);
      toast.success("Source deleted successfully");
      setSourceToDelete(null);
      loadData();
    } catch {
      toast.error("Failed to delete source");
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
            Knowledge Documents & Websites
          </h2>
          <p className="text-xs text-slate-500 sm:text-sm">
            Ingest and manage tenant-isolated files and website URLs for hybrid semantic retrieval.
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
            variant="outline"
            size="sm"
            onClick={() => {
              setActiveTab("website");
              setIsIngestOpen(true);
            }}
            className="shadow-sm border-indigo-200 text-indigo-700 hover:bg-indigo-50"
          >
            <Globe className="h-4 w-4 mr-1.5 text-indigo-600" />
            Add Website URL
          </Button>

          <Button
            size="sm"
            onClick={() => {
              setActiveTab("upload");
              setIsIngestOpen(true);
            }}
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
                placeholder="Search by filename or website URL..."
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

      {/* Sources Table */}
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
              <Layers className="h-12 w-12 text-slate-300 mb-3" />
              <h3 className="text-sm font-semibold text-slate-900">
                No knowledge sources found
              </h3>
              <p className="text-xs text-slate-500 max-w-sm mt-1">
                {searchQuery
                  ? "No sources match your search criteria."
                  : "Add website URLs or upload PDF, DOCX, or TXT documents to populate this knowledge base."}
              </p>
              {!searchQuery && (
                <div className="flex gap-2 mt-4">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      setActiveTab("website");
                      setIsIngestOpen(true);
                    }}
                  >
                    <Globe className="mr-1.5 h-4 w-4 text-indigo-600" />
                    Add Website URL
                  </Button>
                  <Button
                    size="sm"
                    onClick={() => {
                      setActiveTab("upload");
                      setIsIngestOpen(true);
                    }}
                  >
                    <Upload className="mr-1.5 h-4 w-4" />
                    Upload Document
                  </Button>
                </div>
              )}
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200/80">
                  <tr className="text-slate-600 font-semibold">
                    <th className="py-3 px-4">Source Name / URL</th>
                    <th className="py-3 px-4">Type</th>
                    <th className="py-3 px-4">Status</th>
                    <th className="py-3 px-4">Created Date</th>
                    <th className="py-3 px-4 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-slate-700">
                  {filteredSources.map((source) => {
                    const docId = source.id || source.source_id || "";
                    const isWebsite = source.source_type === "website";

                    return (
                      <tr
                        key={docId || Math.random().toString()}
                        className="hover:bg-slate-50/60 transition-colors"
                      >
                        <td className="py-3.5 px-4 font-medium text-slate-900">
                          <div className="flex items-center gap-2.5">
                            <div
                              className={`flex h-8 w-8 items-center justify-center rounded-lg ${
                                isWebsite
                                  ? "bg-sky-50 text-sky-600"
                                  : "bg-indigo-50 text-indigo-600"
                              }`}
                            >
                              {isWebsite ? (
                                <Globe className="h-4 w-4" />
                              ) : (
                                <FileText className="h-4 w-4" />
                              )}
                            </div>
                            <div className="overflow-hidden">
                              <div className="flex items-center gap-1.5">
                                <p className="truncate font-medium text-slate-900 max-w-xs sm:max-w-md">
                                  {source.original_filename ||
                                    source.source_url ||
                                    "Document"}
                                </p>
                                {isWebsite && source.source_url && (
                                  <a
                                    href={source.source_url}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="text-slate-400 hover:text-indigo-600"
                                    title="Open website"
                                  >
                                    <ExternalLink className="h-3 w-3" />
                                  </a>
                                )}
                              </div>
                              <p className="text-[10px] text-slate-400 font-mono">
                                ID: {docId ? docId.slice(0, 8) + "..." : "—"}
                              </p>
                            </div>
                          </div>
                        </td>
                        <td className="py-3.5 px-4">
                          <span
                            className={`inline-flex items-center px-2 py-0.5 rounded text-[10px] font-semibold uppercase tracking-wider ${
                              isWebsite
                                ? "bg-sky-100 text-sky-800"
                                : "bg-slate-100 text-slate-700"
                            }`}
                          >
                            {source.source_type}
                          </span>
                        </td>
                        <td className="py-3.5 px-4">
                          <Badge
                            variant={
                              source.status === "ready" || source.status === "completed"
                                ? "success"
                                : source.status === "failed"
                                ? "destructive"
                                : "warning"
                            }
                            className="capitalize text-[10px]"
                          >
                            {source.status === "completed" ? "ready" : source.status}
                          </Badge>
                        </td>
                        <td className="py-3.5 px-4 text-slate-400">
                          {formatDate(source.created_at)}
                        </td>
                        <td className="py-3.5 px-4 text-right">
                          <div className="flex items-center justify-end gap-1">
                            {isWebsite && (
                              <>
                                <Button
                                  variant="outline"
                                  size="sm"
                                  className="h-7 px-2 text-[11px] text-slate-600 hover:text-indigo-600 border-slate-200"
                                  onClick={() => handleViewPages(source)}
                                  title="View crawled pages"
                                >
                                  <Layers className="h-3.5 w-3.5 mr-1" />
                                  Pages
                                </Button>
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  className="h-8 w-8 p-0 text-slate-500 hover:text-indigo-600"
                                  onClick={() => handleRefreshWebsite(docId)}
                                  disabled={refreshingSourceId === docId}
                                  title="Rescrape / Refresh"
                                >
                                  <RefreshCw
                                    className={`h-4 w-4 ${
                                      refreshingSourceId === docId ? "animate-spin" : ""
                                    }`}
                                  />
                                </Button>
                              </>
                            )}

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
                              title="Delete source"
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

      {/* Unified Ingestion Dialog (Upload Documents OR Add Website URL) */}
      <Dialog open={isIngestOpen} onOpenChange={setIsIngestOpen}>
        <div className="space-y-4">
          <DialogHeader>
            <DialogTitle>Add Knowledge Source</DialogTitle>
            <DialogDescription>
              Feed verified information into your multi-tenant RAG chatbot.
            </DialogDescription>
          </DialogHeader>

          {/* Tab Selector */}
          <div className="flex rounded-lg bg-slate-100 p-1">
            <button
              type="button"
              onClick={() => setActiveTab("upload")}
              className={`flex-1 flex items-center justify-center gap-2 rounded-md py-1.5 text-xs font-semibold transition-all ${
                activeTab === "upload"
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <FileUp className="h-4 w-4 text-indigo-600" />
              Upload Documents
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("website")}
              className={`flex-1 flex items-center justify-center gap-2 rounded-md py-1.5 text-xs font-semibold transition-all ${
                activeTab === "website"
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <Globe className="h-4 w-4 text-sky-600" />
              Add Website URL
            </button>
          </div>

          {/* TAB 1: UPLOAD DOCUMENTS */}
          {activeTab === "upload" && (
            <form onSubmit={handleUploadSubmit} className="space-y-4">
              <div className="space-y-1.5">
                <label className="text-xs font-semibold text-slate-700">
                  Target Knowledge Base
                </label>
                {knowledgeBases.length === 0 ? (
                  <div className="flex items-center justify-between gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
                    <span>No knowledge bases exist in this workspace yet.</span>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={handleQuickCreateKb}
                      disabled={isCreatingDefaultKb}
                      className="h-7 text-xs bg-white"
                    >
                      {isCreatingDefaultKb ? "Creating..." : "Create Default KB"}
                    </Button>
                  </div>
                ) : (
                  <select
                    value={targetKbId}
                    onChange={(e) => setTargetKbId(e.target.value)}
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
                    <span>Uploading and vectorizing...</span>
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

              <DialogFooter>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setIsIngestOpen(false)}
                  disabled={isUploading}
                >
                  Cancel
                </Button>
                <Button
                  type="submit"
                  disabled={isUploading || !selectedFile || !targetKbId}
                >
                  {isUploading ? "Uploading..." : "Upload & Ingest"}
                </Button>
              </DialogFooter>
            </form>
          )}

          {/* TAB 2: ADD WEBSITE URL */}
          {activeTab === "website" && (
            <div className="space-y-4">
              {!activeCrawlSourceId || (!isScraping && !crawlStatus) ? (
                <form onSubmit={handleWebsiteSubmit} className="space-y-4">
                  <div className="space-y-1.5">
                    <label className="text-xs font-semibold text-slate-700">
                      Target Knowledge Base
                    </label>
                    {knowledgeBases.length === 0 ? (
                      <div className="flex items-center justify-between gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
                        <span>No knowledge bases exist in this workspace yet.</span>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          onClick={handleQuickCreateKb}
                          disabled={isCreatingDefaultKb}
                          className="h-7 text-xs bg-white"
                        >
                          {isCreatingDefaultKb ? "Creating..." : "Create Default KB"}
                        </Button>
                      </div>
                    ) : (
                      <select
                        value={targetKbId}
                        onChange={(e) => setTargetKbId(e.target.value)}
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

                  <div className="space-y-1.5">
                    <label className="text-xs font-semibold text-slate-700">
                      Website URL <span className="text-red-500">*</span>
                    </label>
                    <div className="relative">
                      <Globe className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                      <Input
                        type="url"
                        placeholder="https://example.com"
                        value={websiteUrl}
                        onChange={(e) => setWebsiteUrl(e.target.value)}
                        className="pl-9 text-xs"
                        required
                      />
                    </div>
                    <p className="text-[11px] text-slate-500">
                      SSRF-protected: only public HTTP/HTTPS URLs are allowed.
                    </p>
                  </div>

                  {/* Collapsible Crawl Settings */}
                  <div className="rounded-lg border border-slate-200 bg-slate-50/50 p-3">
                    <button
                      type="button"
                      onClick={() => setShowAdvancedSettings(!showAdvancedSettings)}
                      className="flex w-full items-center justify-between text-xs font-semibold text-slate-700"
                    >
                      <span className="flex items-center gap-1.5">
                        <SlidersHorizontal className="h-3.5 w-3.5 text-indigo-600" />
                        Crawling Settings
                      </span>
                      {showAdvancedSettings ? (
                        <ChevronUp className="h-4 w-4 text-slate-400" />
                      ) : (
                        <ChevronDown className="h-4 w-4 text-slate-400" />
                      )}
                    </button>

                    {showAdvancedSettings && (
                      <div className="mt-3 space-y-3 pt-2 border-t border-slate-200/60 text-xs">
                        <label className="flex items-center gap-2 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={crawlEntireWebsite}
                            onChange={(e) => setCrawlEntireWebsite(e.target.checked)}
                            className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                          />
                          <span className="text-slate-800 font-medium">
                            Crawl entire website (follow internal links)
                          </span>
                        </label>

                        <div className="grid grid-cols-2 gap-3">
                          <div className="space-y-1">
                            <div className="flex items-center justify-between">
                              <label className="text-[11px] font-semibold text-slate-600">
                                Max pages to crawl
                              </label>
                              <span className="text-[10px] text-slate-400">Max limit: 7</span>
                            </div>
                            <Input
                              type="number"
                              min={1}
                              max={7}
                              value={maxPages}
                              onChange={(e) => {
                                const val = parseInt(e.target.value);
                                if (isNaN(val)) {
                                  setMaxPages(1);
                                } else {
                                  setMaxPages(Math.min(Math.max(val, 1), 7));
                                }
                              }}
                              className="text-xs"
                            />
                          </div>

                          <div className="space-y-1">
                            <div className="flex items-center justify-between">
                              <label className="text-[11px] font-semibold text-slate-600">
                                Max crawl depth
                              </label>
                              <span className="text-[10px] text-slate-400">Max limit: 2</span>
                            </div>
                            <Input
                              type="number"
                              min={0}
                              max={2}
                              value={maxDepth}
                              onChange={(e) => {
                                const val = parseInt(e.target.value);
                                if (isNaN(val)) {
                                  setMaxDepth(0);
                                } else {
                                  setMaxDepth(Math.min(Math.max(val, 0), 2));
                                }
                              }}
                              className="text-xs"
                            />
                          </div>
                        </div>

                        <div className="flex flex-col gap-2 pt-1">
                          <label className="flex items-center gap-2 cursor-pointer">
                            <input
                              type="checkbox"
                              checked={includeSubpages}
                              onChange={(e) => setIncludeSubpages(e.target.checked)}
                              className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                            />
                            <span className="text-slate-700">Include subpages and sub-paths</span>
                          </label>

                          <label className="flex items-center gap-2 cursor-pointer">
                            <input
                              type="checkbox"
                              checked={respectRobotsTxt}
                              onChange={(e) => setRespectRobotsTxt(e.target.checked)}
                              className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                            />
                            <span className="text-slate-700">Respect robots.txt restrictions</span>
                          </label>
                        </div>
                      </div>
                    )}
                  </div>

                  <DialogFooter>
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => setIsIngestOpen(false)}
                    >
                      Cancel
                    </Button>
                    <Button
                      type="submit"
                      disabled={isScraping || !websiteUrl || !targetKbId}
                      className="bg-indigo-600 hover:bg-indigo-700"
                    >
                      <Sparkles className="h-4 w-4 mr-1.5" />
                      Start Scraping
                    </Button>
                  </DialogFooter>
                </form>
              ) : (
                /* LIVE SCRAPING PROGRESS AND PAGES VIEW */
                <div className="space-y-4">
                  <div className="rounded-xl border border-indigo-100 bg-indigo-50/40 p-4 space-y-3">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        {isScraping ? (
                          <Loader2 className="h-4 w-4 animate-spin text-indigo-600" />
                        ) : crawlStatus?.status === "completed" ? (
                          <CheckCircle className="h-4 w-4 text-emerald-600" />
                        ) : (
                          <AlertCircle className="h-4 w-4 text-red-600" />
                        )}
                        <span className="font-semibold text-xs text-slate-800">
                          {isScraping ? "Scraping & Indexing in progress..." : "Scraping Process Completed"}
                        </span>
                      </div>
                      <Badge
                        variant={
                          crawlStatus?.status === "completed"
                            ? "success"
                            : crawlStatus?.status === "failed"
                            ? "destructive"
                            : "warning"
                        }
                        className="capitalize text-[10px]"
                      >
                        {crawlStatus?.status || "processing"}
                      </Badge>
                    </div>

                    <p className="text-xs text-slate-600 font-mono break-all">
                      {crawlStatus?.source_url || websiteUrl}
                    </p>

                    {/* Progress Stats */}
                    <div className="grid grid-cols-4 gap-2 pt-1 text-center">
                      <div className="rounded-lg bg-white p-2 border border-slate-200">
                        <span className="text-[10px] text-slate-400 block">Discovered</span>
                        <span className="text-sm font-bold text-slate-800">
                          {crawlStatus?.pages_discovered ?? 0}
                        </span>
                      </div>
                      <div className="rounded-lg bg-white p-2 border border-slate-200">
                        <span className="text-[10px] text-emerald-600 block">Scraped</span>
                        <span className="text-sm font-bold text-emerald-700">
                          {crawlStatus?.pages_completed ?? 0}
                        </span>
                      </div>
                      <div className="rounded-lg bg-white p-2 border border-slate-200">
                        <span className="text-[10px] text-red-500 block">Failed</span>
                        <span className="text-sm font-bold text-red-600">
                          {crawlStatus?.pages_failed ?? 0}
                        </span>
                      </div>
                      <div className="rounded-lg bg-white p-2 border border-slate-200">
                        <span className="text-[10px] text-amber-500 block">Skipped</span>
                        <span className="text-sm font-bold text-amber-600">
                          {crawlStatus?.pages_skipped ?? 0}
                        </span>
                      </div>
                    </div>
                  </div>

                  {/* Discovered Pages List */}
                  <div className="space-y-2">
                    <h4 className="text-xs font-semibold text-slate-700 flex items-center justify-between">
                      <span>Discovered Pages ({crawlStatus?.pages?.length ?? 0})</span>
                      <span className="text-[10px] text-slate-400 font-normal">
                        Inspect or delete pages
                      </span>
                    </h4>

                    <div className="max-h-56 overflow-y-auto space-y-1.5 rounded-lg border border-slate-200 p-2">
                      {!crawlStatus?.pages || crawlStatus.pages.length === 0 ? (
                        <div className="py-6 text-center text-xs text-slate-400">
                          {isScraping ? "Discovering internal pages..." : "No pages crawled."}
                        </div>
                      ) : (
                        crawlStatus.pages.map((p) => (
                          <div
                            key={p.id}
                            className="flex items-center justify-between gap-2 rounded-md bg-slate-50 p-2 text-xs border border-slate-100"
                          >
                            <div className="overflow-hidden flex-1">
                              <p className="font-medium text-slate-800 truncate">
                                {p.title || "Webpage"}
                              </p>
                              <a
                                href={p.page_url}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="text-[10px] text-slate-500 hover:text-indigo-600 truncate block"
                              >
                                {p.page_url}
                              </a>
                            </div>

                            <div className="flex items-center gap-1.5">
                              <Badge
                                variant={
                                  p.status === "completed"
                                    ? "success"
                                    : p.status === "failed"
                                    ? "destructive"
                                    : "warning"
                                }
                                className="text-[9px] uppercase px-1.5"
                              >
                                {p.status}
                              </Badge>

                              <button
                                type="button"
                                onClick={async () => {
                                  if (!activeCrawlSourceId) return;
                                  try {
                                    await documentService.deletePage(activeCrawlSourceId, p.id);
                                    setCrawlStatus((prev) =>
                                      prev
                                        ? {
                                            ...prev,
                                            pages: prev.pages.filter((item) => item.id !== p.id),
                                            pages_discovered: prev.pages_discovered - 1,
                                          }
                                        : null
                                    );
                                    toast.success("Page removed");
                                  } catch {
                                    toast.error("Could not remove page");
                                  }
                                }}
                                className="text-slate-400 hover:text-red-600 p-1"
                                title="Remove page"
                              >
                                <Trash2 className="h-3 w-3" />
                              </button>
                            </div>
                          </div>
                        ))
                      )}
                    </div>
                  </div>

                  <DialogFooter className="pt-2">
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => {
                        setActiveCrawlSourceId(null);
                        setCrawlStatus(null);
                        setIsScraping(false);
                      }}
                    >
                      Scrape Another
                    </Button>
                    <Button
                      type="button"
                      onClick={() => {
                        setIsIngestOpen(false);
                        setActiveCrawlSourceId(null);
                        setCrawlStatus(null);
                        loadData();
                      }}
                    >
                      Done & View Documents
                    </Button>
                  </DialogFooter>
                </div>
              )}
            </div>
          )}
        </div>
      </Dialog>

      {/* Website Discovered Pages Viewer Dialog */}
      <Dialog
        open={!!pagesSource}
        onOpenChange={(open) => !open && setPagesSource(null)}
      >
        <DialogHeader>
          <div className="flex items-center gap-2">
            <Globe className="h-5 w-5 text-indigo-600" />
            <DialogTitle>Website Pages</DialogTitle>
          </div>
          <DialogDescription className="break-all font-mono text-[11px]">
            {pagesSource?.source_url}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3 py-2 text-xs">
          {isLoadingPages ? (
            <div className="space-y-2 py-4">
              <Skeleton className="h-8 w-full" />
              <Skeleton className="h-8 w-full" />
              <Skeleton className="h-8 w-full" />
            </div>
          ) : pagesList.length === 0 ? (
            <p className="text-center text-slate-400 py-6">
              No crawled pages recorded for this website.
            </p>
          ) : (
            <div className="max-h-72 overflow-y-auto space-y-2 rounded-lg border border-slate-200 p-2">
              {pagesList.map((page) => (
                <div
                  key={page.id}
                  className="flex items-center justify-between gap-3 rounded-lg bg-slate-50 p-2.5 border border-slate-100"
                >
                  <div className="overflow-hidden flex-1">
                    <p className="font-semibold text-slate-800 truncate">
                      {page.title || "Page Title"}
                    </p>
                    <a
                      href={page.page_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-[10px] text-slate-500 hover:text-indigo-600 truncate block"
                    >
                      {page.page_url}
                    </a>
                    {page.error_message && (
                      <p className="text-[10px] text-red-600 mt-0.5 truncate">
                        Error: {page.error_message}
                      </p>
                    )}
                  </div>

                  <div className="flex items-center gap-2">
                    <Badge
                      variant={
                        page.status === "completed"
                          ? "success"
                          : page.status === "failed"
                          ? "destructive"
                          : "warning"
                      }
                      className="text-[10px] capitalize"
                    >
                      {page.status}
                    </Badge>

                    <Button
                      variant="ghost"
                      size="sm"
                      className="h-7 w-7 p-0 text-slate-400 hover:text-red-600"
                      onClick={() => handleDeletePage(page.id)}
                      title="Remove page"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <DialogFooter>
          <Button onClick={() => setPagesSource(null)}>Close</Button>
        </DialogFooter>
      </Dialog>

      {/* Delete Confirmation Dialog */}
      <Dialog
        open={!!sourceToDelete}
        onOpenChange={(open) => !open && setSourceToDelete(null)}
      >
        <DialogHeader>
          <div className="flex items-center gap-2 text-red-600 mb-1">
            <AlertCircle className="h-5 w-5" />
            <DialogTitle>Delete Knowledge Source</DialogTitle>
          </div>
          <DialogDescription>
            Are you sure you want to delete &ldquo;
            {sourceToDelete?.original_filename || sourceToDelete?.source_url}&rdquo;?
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
            {isDeleting ? "Deleting..." : "Delete Source"}
          </Button>
        </DialogFooter>
      </Dialog>

      {/* Metadata Detail Dialog */}
      <Dialog
        open={!!selectedSource}
        onOpenChange={(open) => !open && setSelectedSource(null)}
      >
        <DialogHeader>
          <DialogTitle>Source Metadata</DialogTitle>
          <DialogDescription>
            Internal storage & ingestion details for this data source.
          </DialogDescription>
        </DialogHeader>
        {selectedSource && (
          <div className="space-y-3 py-2 text-xs">
            <div className="rounded-lg bg-slate-50 p-3 space-y-2 border border-slate-100">
              <div className="flex justify-between">
                <span className="text-slate-500 font-medium">Source ID:</span>
                <span className="font-mono text-slate-800">
                  {selectedSource.id || selectedSource.source_id}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500 font-medium">Type:</span>
                <span className="text-slate-800 font-semibold capitalize">
                  {selectedSource.source_type}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500 font-medium">Name / URL:</span>
                <span className="text-slate-800 font-medium truncate max-w-xs">
                  {selectedSource.original_filename || selectedSource.source_url}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500 font-medium">Status:</span>
                <Badge
                  variant={
                    selectedSource.status === "ready" || selectedSource.status === "completed"
                      ? "success"
                      : "warning"
                  }
                >
                  {selectedSource.status}
                </Badge>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500 font-medium">Created:</span>
                <span className="text-slate-700">{formatDate(selectedSource.created_at)}</span>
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
