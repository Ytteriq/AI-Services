"use client";

import React, { useEffect, useState } from "react";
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
  Tabs,
  TabsList,
  TabsTrigger,
  TabsContent,
} from "@/components/ui/tabs";
import {
  Globe,
  Code2,
  Copy,
  Check,
  RefreshCw,
  Palette,
  Eye,
  BarChart3,
  Sparkles,
  ExternalLink,
  ShieldCheck,
  AlertTriangle,
  Send,
  MessageSquare,
  Bot,
  UserCheck,
} from "lucide-react";
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from "recharts";
import { widgetService } from "@/services/widget.service";
import { kbService } from "@/services/kb.service";
import { usageService } from "@/services/usage.service";
import { WidgetAnalytics, WidgetSettings } from "@/types/widget";
import { KnowledgeBase } from "@/types/kb";
import { CurrentUsage } from "@/types/usage";
import { toast } from "sonner";

const COLOR_PRESETS = [
  { name: "Indigo", value: "#4f46e5" },
  { name: "Sky Blue", value: "#0ea5e9" },
  { name: "Emerald", value: "#10b981" },
  { name: "Violet", value: "#8b5cf6" },
  { name: "Rose", value: "#f43f5e" },
  { name: "Dark Slate", value: "#1e293b" },
];

export default function WidgetPage() {
  const [activeTab, setActiveTab] = useState("installation");
  const [settings, setSettings] = useState<WidgetSettings | null>(null);
  const [analytics, setAnalytics] = useState<WidgetAnalytics | null>(null);
  const [knowledgeBases, setKnowledgeBases] = useState<KnowledgeBase[]>([]);
  const [usage, setUsage] = useState<CurrentUsage | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [copiedKey, setCopiedKey] = useState(false);
  const [copiedSnippet, setCopiedSnippet] = useState(false);

  // Form edit states
  const [websiteName, setWebsiteName] = useState("");
  const [websiteUrl, setWebsiteUrl] = useState("");
  const [domainsInput, setDomainsInput] = useState("");
  const [chatbotName, setChatbotName] = useState("");
  const [businessName, setBusinessName] = useState("");
  const [welcomeMessage, setWelcomeMessage] = useState("");
  const [primaryColor, setPrimaryColor] = useState("#4f46e5");
  const [chatButtonColor, setChatButtonColor] = useState("#4f46e5");
  const [position, setPosition] = useState<"bottom-right" | "bottom-left">("bottom-right");
  const [windowWidth, setWindowWidth] = useState(380);
  const [windowHeight, setWindowHeight] = useState(600);
  const [showSources, setShowSources] = useState(true);
  const [selectedKbId, setSelectedKbId] = useState<string>("");

  // Key regeneration modal
  const [isRegenOpen, setIsRegenOpen] = useState(false);
  const [isRegenerating, setIsRegenerating] = useState(false);

  // Live preview interactive state
  const [previewOpen, setPreviewOpen] = useState(false);
  const [previewMessages, setPreviewMessages] = useState<
    { role: "user" | "assistant"; text: string; sources?: { title?: string }[] }[]
  >([]);
  const [previewInput, setPreviewInput] = useState("");
  const [previewSending, setPreviewSending] = useState(false);

  const loadData = async () => {
    setIsLoading(true);
    setLoadError(null);
    try {
      const [s, a, kbs, u] = await Promise.all([
        widgetService.getSettings(),
        widgetService.getAnalytics().catch(() => null),
        kbService.listKnowledgeBases().catch(() => ({ items: [] })),
        usageService.getCurrentUsage().catch(() => null),
      ]);
      setSettings(s);
      setAnalytics(a);
      setKnowledgeBases(kbs.items || []);
      setUsage(u);

      // Initialize form fields
      setWebsiteName(s.website_name || "");
      setWebsiteUrl(s.website_url || "");
      setDomainsInput((s.authorized_domains || []).join(", "));
      setChatbotName(s.chatbot_name || "Nexus AI Assistant");
      setBusinessName(s.business_name || "NexusRAG");
      setWelcomeMessage(s.welcome_message || "");
      setPrimaryColor(s.primary_color || "#4f46e5");
      setChatButtonColor(s.chat_button_color || "#4f46e5");
      setPosition(s.position || "bottom-right");
      setWindowWidth(s.window_width || 380);
      setWindowHeight(s.window_height || 600);
      setShowSources(s.show_sources ?? true);
      setSelectedKbId(s.knowledge_base_id || "");

      // Setup preview welcome
      setPreviewMessages([
        {
          role: "assistant",
          text: s.welcome_message || "Welcome! How can I help you today?",
        },
      ]);
    } catch (err: unknown) {
      console.error("Failed to load widget configuration:", err);
      setLoadError("Failed to load widget configuration. Please check the backend connection.");
      toast.error("Failed to load widget configuration");
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSaving(true);
    try {
      const domains = domainsInput
        .split(",")
        .map((d) => d.trim())
        .filter(Boolean);

      const updated = await widgetService.updateSettings({
        website_name: websiteName,
        website_url: websiteUrl,
        authorized_domains: domains.length ? domains : ["*"],
        chatbot_name: chatbotName,
        business_name: businessName,
        welcome_message: welcomeMessage,
        primary_color: primaryColor,
        chat_button_color: chatButtonColor,
        position,
        window_width: Number(windowWidth),
        window_height: Number(windowHeight),
        show_sources: showSources,
        knowledge_base_id: selectedKbId || null,
      });

      setSettings(updated);
      toast.success("Widget configuration saved successfully!");
    } catch {
      toast.error("Failed to save widget configuration");
    } finally {
      setIsSaving(false);
    }
  };

  const handleRegenerateKey = async () => {
    setIsRegenerating(true);
    try {
      const res = await widgetService.regenerateKey();
      if (settings) {
        setSettings({ ...settings, widget_key: res.widget_key });
      }
      setIsRegenOpen(false);
      toast.success("Widget key regenerated successfully!", {
        description: "Be sure to update the snippet on your website.",
      });
    } catch {
      toast.error("Failed to regenerate widget key");
    } finally {
      setIsRegenerating(false);
    }
  };

  const copyToClipboard = (text: string, isSnippet = false) => {
    navigator.clipboard.writeText(text);
    if (isSnippet) {
      setCopiedSnippet(true);
      setTimeout(() => setCopiedSnippet(false), 2000);
    } else {
      setCopiedKey(true);
      setTimeout(() => setCopiedKey(false), 2000);
    }
    toast.success("Copied to clipboard!");
  };

  // Construct snippet
  const widgetKeyVal = settings?.widget_key || "";
  const apiDomain =
    process.env.NEXT_PUBLIC_API_URL ||
    (typeof window !== "undefined"
      ? (window.location.port === "3000"
          ? `${window.location.protocol}//${window.location.hostname}:8000`
          : window.location.origin)
      : "https://api.nexusrag.com");

  const widgetScriptUrl =
    typeof window !== "undefined"
      ? `${window.location.origin}/widget.js`
      : "https://yourdomain.com/widget.js";

  const installationSnippet = `<!-- NexusRAG AI Chatbot Widget -->
<script>
  window.NexusRAGConfig = {
    widgetKey: "${widgetKeyVal || "YOUR_PUBLIC_WIDGET_KEY"}",
    apiUrl: "${apiDomain}"
  };
</script>
<script
  src="${widgetScriptUrl}"
  async
></script>`;

  // Handle interactive live preview chat
  const handlePreviewSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!previewInput.trim() || previewSending) return;

    const userText = previewInput.trim();
    setPreviewInput("");
    setPreviewMessages((prev) => [...prev, { role: "user", text: userText }]);
    setPreviewSending(true);

    setTimeout(() => {
      setPreviewMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: `This is a live preview response for "${userText}". In production, your questions are answered via your tenant's hybrid Qdrant + BM25 RAG pipeline.`,
        },
      ]);
      setPreviewSending(false);
    }, 600);
  };

  if (isLoading) {
    return (
      <div className="space-y-6">
        <div className="space-y-2">
          <Skeleton className="h-8 w-64" />
          <Skeleton className="h-4 w-96" />
        </div>
        <Skeleton className="h-96 w-full rounded-xl" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">
              Website Integration
            </h2>
            <Badge className="bg-emerald-50 text-emerald-700 border-emerald-200">
              <ShieldCheck className="h-3 w-3 mr-1" />
              Embeddable Widget
            </Badge>
          </div>
          <p className="text-xs text-slate-500 sm:text-sm mt-0.5">
            Embed an interactive AI chatbot on your website to answer visitor questions using your RAG knowledge base.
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
          <a href="/widget-demo.html" target="_blank" rel="noreferrer">
            <Button size="sm" className="shadow-sm">
              <ExternalLink className="h-4 w-4 mr-1.5" />
              Open HTML Demo
            </Button>
          </a>
        </div>
      </div>

      {/* Quota Warning Banner (80%, 90%, or 100%) */}
      {usage && usage.warning_message && (
        <div
          role="alert"
          className={`flex items-start gap-3 rounded-xl border p-3.5 text-xs ${
            usage.is_limit_reached || usage.warning_level === "exceeded"
              ? "border-red-200 bg-red-50 text-red-900"
              : usage.warning_level === "critical"
              ? "border-orange-200 bg-orange-50 text-orange-900"
              : "border-amber-200 bg-amber-50 text-amber-900"
          }`}
        >
          <AlertTriangle
            className={`h-4 w-4 shrink-0 mt-0.5 ${
              usage.is_limit_reached
                ? "text-red-600"
                : usage.warning_level === "critical"
                ? "text-orange-600"
                : "text-amber-600"
            }`}
          />
          <div className="flex-1">
            <p className="font-semibold">
              {usage.is_limit_reached
                ? "Widget Paused — Monthly Message Limit Reached"
                : "Monthly Message Allowance Notice"}
            </p>
            <p className="mt-0.5">{usage.warning_message}</p>
          </div>
          <Badge variant={usage.is_limit_reached ? "destructive" : "warning"} className="text-[11px] shrink-0">
            {usage.messages_used.toLocaleString()} / {usage.monthly_limit.toLocaleString()}
          </Badge>
        </div>
      )}

      {/* Tabs */}
      <Tabs value={activeTab} onValueChange={setActiveTab}>
        <TabsList className="bg-slate-100 p-1 border border-slate-200/80">
          <TabsTrigger value="installation" className="text-xs">
            <Code2 className="h-3.5 w-3.5 mr-1.5" />
            Installation & Code
          </TabsTrigger>
          <TabsTrigger value="customization" className="text-xs">
            <Palette className="h-3.5 w-3.5 mr-1.5" />
            Appearance & Customization
          </TabsTrigger>
          <TabsTrigger value="preview" className="text-xs">
            <Eye className="h-3.5 w-3.5 mr-1.5" />
            Live Preview
          </TabsTrigger>
          <TabsTrigger value="analytics" className="text-xs">
            <BarChart3 className="h-3.5 w-3.5 mr-1.5" />
            Widget Analytics
          </TabsTrigger>
        </TabsList>

        {/* =================================================================== */}
        {/* TAB 1: INSTALLATION & SNIPPET */}
        {/* =================================================================== */}
        <TabsContent value="installation" className="space-y-6 mt-6">
          {/* Widget Key Card */}
          <Card className="border-indigo-100 bg-gradient-to-r from-indigo-50/50 to-slate-50/50">
            <CardHeader className="pb-3">
              <div className="flex items-center justify-between">
                <div>
                  <CardTitle className="text-base text-slate-900">
                    Public Widget Key
                  </CardTitle>
                  <CardDescription className="text-xs">
                    This public key links your embedded chatbot to your tenant knowledge base. It does not grant admin access.
                  </CardDescription>
                </div>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setIsRegenOpen(true)}
                  disabled={!settings?.widget_key || isRegenerating || isLoading}
                  className="text-xs border-amber-300 text-amber-700 hover:bg-amber-50"
                >
                  <RefreshCw className={`h-3.5 w-3.5 mr-1.5 ${isRegenerating ? "animate-spin" : ""}`} />
                  Regenerate Key
                </Button>
              </div>
            </CardHeader>
            <CardContent>
              {loadError ? (
                <div className="flex items-center justify-between rounded-lg border border-red-200 bg-red-50/70 p-3 text-xs text-red-700">
                  <div className="flex items-center gap-2">
                    <AlertTriangle className="h-4 w-4 text-red-600 flex-shrink-0" />
                    <span>{loadError}</span>
                  </div>
                  <Button size="sm" variant="outline" onClick={loadData} className="h-7 text-xs border-red-300 text-red-700 hover:bg-red-100">
                    Retry
                  </Button>
                </div>
              ) : (
                <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white p-2.5">
                  <code className="flex-1 font-mono text-xs font-semibold text-indigo-700 select-all">
                    {isLoading ? (
                      <span className="flex items-center gap-2 text-slate-400 font-normal">
                        <RefreshCw className="h-3 w-3 animate-spin" />
                        Generating public widget key...
                      </span>
                    ) : (
                      settings?.widget_key || "No key generated"
                    )}
                  </code>
                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={!settings?.widget_key || isLoading}
                    onClick={() => copyToClipboard(settings?.widget_key || "")}
                    className="h-8 px-2.5 text-xs text-slate-600 hover:text-indigo-600"
                  >
                    {copiedKey ? (
                      <Check className="h-4 w-4 text-emerald-600" />
                    ) : (
                      <Copy className="h-4 w-4" />
                    )}
                    <span className="ml-1.5">{copiedKey ? "Copied" : "Copy"}</span>
                  </Button>
                </div>
              )}
            </CardContent>
          </Card>

          {/* Code Snippet Card */}
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between">
                <div>
                  <CardTitle className="text-base text-slate-900">
                    Embed Script Snippet
                  </CardTitle>
                  <CardDescription className="text-xs">
                    Paste this snippet right before the closing &lt;/body&gt; tag of your website HTML or in your layout template.
                  </CardDescription>
                </div>
                <Button
                  size="sm"
                  onClick={() => copyToClipboard(installationSnippet, true)}
                  className="shadow-sm"
                >
                  {copiedSnippet ? (
                    <Check className="h-4 w-4 mr-1.5" />
                  ) : (
                    <Copy className="h-4 w-4 mr-1.5" />
                  )}
                  {copiedSnippet ? "Snippet Copied" : "Copy Snippet"}
                </Button>
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="relative rounded-xl bg-slate-950 p-4 text-xs font-mono text-slate-200 shadow-inner overflow-x-auto">
                <pre>{installationSnippet}</pre>
              </div>

              {/* Multi-platform instructions */}
              <div className="grid grid-cols-1 gap-4 pt-2 md:grid-cols-3">
                <div className="rounded-lg border border-slate-200 bg-slate-50/50 p-3.5 space-y-1.5">
                  <div className="font-semibold text-xs text-slate-800">
                    1. HTML & WordPress
                  </div>
                  <p className="text-[11px] text-slate-500 leading-relaxed">
                    Paste the snippet into your theme footer or using any Header/Footer script plugin. Zero CSS interference with Shadow DOM.
                  </p>
                </div>

                <div className="rounded-lg border border-slate-200 bg-slate-50/50 p-3.5 space-y-1.5">
                  <div className="font-semibold text-xs text-slate-800">
                    2. React & Single Page Apps
                  </div>
                  <p className="text-[11px] text-slate-500 leading-relaxed">
                    Add the script inside your <code className="text-indigo-600">public/index.html</code> or inject dynamically inside a top-level <code className="text-indigo-600">useEffect</code>.
                  </p>
                </div>

                <div className="rounded-lg border border-slate-200 bg-slate-50/50 p-3.5 space-y-1.5">
                  <div className="font-semibold text-xs text-slate-800">
                    3. Next.js App Router
                  </div>
                  <p className="text-[11px] text-slate-500 leading-relaxed">
                    Use Next.js <code className="text-indigo-600">&lt;Script src=&quot;.../widget.js&quot; strategy=&quot;lazyOnload&quot; /&gt;</code> in your root <code className="text-indigo-600">layout.tsx</code>.
                  </p>
                </div>
              </div>
            </CardContent>
          </Card>
        </TabsContent>

        {/* =================================================================== */}
        {/* TAB 2: APPEARANCE & CUSTOMIZATION */}
        {/* =================================================================== */}
        <TabsContent value="customization" className="space-y-6 mt-6">
          <form onSubmit={handleSaveSettings}>
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              {/* Website Registration */}
              <Card>
                <CardHeader>
                  <CardTitle className="text-base text-slate-900">
                    Website Registration & Security
                  </CardTitle>
                  <CardDescription className="text-xs">
                    Specify website details and lock down allowed embedding domains.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="space-y-1.5">
                    <label className="text-xs font-semibold text-slate-700">
                      Website Name
                    </label>
                    <Input
                      value={websiteName}
                      onChange={(e) => setWebsiteName(e.target.value)}
                      placeholder="e.g. Acme Hotel Main Website"
                      className="text-xs"
                      required
                    />
                  </div>

                  <div className="space-y-1.5">
                    <label className="text-xs font-semibold text-slate-700">
                      Website URL
                    </label>
                    <Input
                      value={websiteUrl}
                      onChange={(e) => setWebsiteUrl(e.target.value)}
                      placeholder="e.g. https://demohotel.com"
                      className="text-xs"
                      required
                    />
                  </div>

                  <div className="space-y-1.5">
                    <label className="text-xs font-semibold text-slate-700 flex items-center justify-between">
                      <span>Authorized Domains</span>
                      <span className="text-[10px] text-slate-400 font-normal">
                        Comma-separated (use * to allow all)
                      </span>
                    </label>
                    <Input
                      value={domainsInput}
                      onChange={(e) => setDomainsInput(e.target.value)}
                      placeholder="e.g. demohotel.com, staging.demohotel.com, localhost"
                      className="text-xs font-mono"
                    />
                    <p className="text-[11px] text-slate-400">
                      Requests from unauthorized web origins will be rejected automatically with HTTP 403.
                    </p>
                  </div>

                  <div className="space-y-1.5">
                    <label className="text-xs font-semibold text-slate-700">
                      Target Knowledge Base
                    </label>
                    <select
                      value={selectedKbId}
                      onChange={(e) => setSelectedKbId(e.target.value)}
                      className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-800 shadow-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                    >
                      <option value="">All Collections (Default)</option>
                      {knowledgeBases.map((kb) => (
                        <option key={kb.id} value={kb.id}>
                          {kb.name}
                        </option>
                      ))}
                    </select>
                  </div>
                </CardContent>
              </Card>

              {/* Chatbot Identity & Appearance */}
              <Card>
                <CardHeader>
                  <CardTitle className="text-base text-slate-900">
                    Chatbot Identity & Branding
                  </CardTitle>
                  <CardDescription className="text-xs">
                    Customize titles, greeting messages, and primary accent colors.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="grid grid-cols-2 gap-3">
                    <div className="space-y-1.5">
                      <label className="text-xs font-semibold text-slate-700">
                        Chatbot Name
                      </label>
                      <Input
                        value={chatbotName}
                        onChange={(e) => setChatbotName(e.target.value)}
                        placeholder="e.g. Concierge AI"
                        className="text-xs"
                        required
                      />
                    </div>
                    <div className="space-y-1.5">
                      <label className="text-xs font-semibold text-slate-700">
                        Business Name
                      </label>
                      <Input
                        value={businessName}
                        onChange={(e) => setBusinessName(e.target.value)}
                        placeholder="e.g. Aurora Resort"
                        className="text-xs"
                        required
                      />
                    </div>
                  </div>

                  <div className="space-y-1.5">
                    <label className="text-xs font-semibold text-slate-700">
                      Welcome Greeting Message
                    </label>
                    <textarea
                      value={welcomeMessage}
                      onChange={(e) => setWelcomeMessage(e.target.value)}
                      rows={2}
                      className="w-full rounded-lg border border-slate-200 bg-white p-2.5 text-xs text-slate-800 shadow-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                      placeholder="Welcome! How can I help you today?"
                      required
                    />
                  </div>

                  {/* Color Preset Palette */}
                  <div className="space-y-1.5">
                    <label className="text-xs font-semibold text-slate-700">
                      Primary Brand Color
                    </label>
                    <div className="flex flex-wrap items-center gap-2">
                      {COLOR_PRESETS.map((p) => (
                        <button
                          key={p.value}
                          type="button"
                          onClick={() => {
                            setPrimaryColor(p.value);
                            setChatButtonColor(p.value);
                          }}
                          className={`h-7 w-7 rounded-full border-2 transition-transform ${
                            primaryColor === p.value
                              ? "scale-110 border-slate-900 shadow-sm"
                              : "border-white"
                          }`}
                          style={{ backgroundColor: p.value }}
                          title={p.name}
                        />
                      ))}
                      <Input
                        type="color"
                        value={primaryColor}
                        onChange={(e) => {
                          setPrimaryColor(e.target.value);
                          setChatButtonColor(e.target.value);
                        }}
                        className="h-8 w-10 p-0 border-0 cursor-pointer"
                      />
                      <span className="font-mono text-xs text-slate-500">
                        {primaryColor}
                      </span>
                    </div>
                  </div>

                  {/* Position & Citation Options */}
                  <div className="grid grid-cols-2 gap-3 pt-1">
                    <div className="space-y-1.5">
                      <label className="text-xs font-semibold text-slate-700">
                        Widget Position
                      </label>
                      <select
                        value={position}
                        onChange={(e) =>
                          setPosition(e.target.value as "bottom-right" | "bottom-left")
                        }
                        className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-800 shadow-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                      >
                        <option value="bottom-right">Bottom Right</option>
                        <option value="bottom-left">Bottom Left</option>
                      </select>
                    </div>

                    <div className="space-y-1.5">
                      <label className="text-xs font-semibold text-slate-700">
                        Show Sources Citations
                      </label>
                      <div className="pt-2">
                        <label className="flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={showSources}
                            onChange={(e) => setShowSources(e.target.checked)}
                            className="h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                          />
                          <span>Display cited files to visitors</span>
                        </label>
                      </div>
                    </div>
                  </div>
                </CardContent>
              </Card>
            </div>

            <div className="mt-6 flex justify-end">
              <Button type="submit" disabled={isSaving} className="shadow-sm">
                {isSaving ? "Saving..." : "Save Customization Settings"}
              </Button>
            </div>
          </form>
        </TabsContent>

        {/* =================================================================== */}
        {/* TAB 3: LIVE PREVIEW */}
        {/* =================================================================== */}
        <TabsContent value="preview" className="space-y-6 mt-6">
          <Card>
            <CardHeader className="pb-3">
              <div className="flex items-center justify-between">
                <div>
                  <CardTitle className="text-base text-slate-900">
                    Interactive Widget Sandbox
                  </CardTitle>
                  <CardDescription className="text-xs">
                    Test your customized floating chatbot directly inside this simulated website page.
                  </CardDescription>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant="outline" className="text-xs font-mono">
                    Position: {position}
                  </Badge>
                  <Badge
                    className="text-xs text-white"
                    style={{ backgroundColor: primaryColor }}
                  >
                    Color: {primaryColor}
                  </Badge>
                </div>
              </div>
            </CardHeader>
            <CardContent>
              {/* Mock Browser Frame */}
              <div className="relative h-[650px] w-full rounded-xl border border-slate-200 bg-slate-50 shadow-inner overflow-hidden flex flex-col">
                {/* Browser bar */}
                <div className="flex h-10 items-center gap-2 border-b border-slate-200 bg-white px-4">
                  <div className="flex gap-1.5">
                    <div className="h-3 w-3 rounded-full bg-rose-400" />
                    <div className="h-3 w-3 rounded-full bg-amber-400" />
                    <div className="h-3 w-3 rounded-full bg-emerald-400" />
                  </div>
                  <div className="mx-auto flex h-6 w-3/5 items-center justify-center rounded-md bg-slate-100 text-[11px] font-mono text-slate-500">
                    {websiteUrl || "https://demohotel.com"}
                  </div>
                </div>

                {/* Simulated Webpage Content */}
                <div className="flex-1 p-8 space-y-6 overflow-y-auto">
                  <div className="max-w-2xl space-y-3">
                    <span className="inline-block rounded-full bg-indigo-100 px-3 py-1 text-xs font-semibold text-indigo-700">
                      Sample Customer Website
                    </span>
                    <h1 className="text-3xl font-extrabold text-slate-900 tracking-tight">
                      {websiteName || "Welcome to Our Luxury Hotel & Spa"}
                    </h1>
                    <p className="text-sm text-slate-600 leading-relaxed">
                      Experience the pinnacle of hospitality. Our property features infinity pools, fine dining restaurants, and concierge care. Ask our AI assistant in the corner anything about our amenities, check-in policies, or Wi-Fi.
                    </p>
                  </div>

                  <div className="grid grid-cols-3 gap-4 pt-4">
                    <div className="rounded-lg bg-white p-4 border border-slate-200 shadow-sm space-y-1">
                      <div className="font-semibold text-xs text-slate-800">Check-in Policies</div>
                      <div className="text-[11px] text-slate-500">Check-in at 2:00 PM, Check-out by 11:00 AM</div>
                    </div>
                    <div className="rounded-lg bg-white p-4 border border-slate-200 shadow-sm space-y-1">
                      <div className="font-semibold text-xs text-slate-800">Guest Wi-Fi</div>
                      <div className="text-[11px] text-slate-500">High-speed gigabit Wi-Fi network across all rooms</div>
                    </div>
                    <div className="rounded-lg bg-white p-4 border border-slate-200 shadow-sm space-y-1">
                      <div className="font-semibold text-xs text-slate-800">Breakfast & Dining</div>
                      <div className="text-[11px] text-slate-500">Complimentary buffet breakfast from 6:30 AM</div>
                    </div>
                  </div>
                </div>

                {/* Simulated Floating Chat Launcher */}
                <button
                  type="button"
                  onClick={() => setPreviewOpen(!previewOpen)}
                  className={`absolute bottom-6 z-20 flex h-14 w-14 items-center justify-center rounded-full text-white shadow-xl transition-transform hover:scale-105 active:scale-95 ${
                    position === "bottom-left" ? "left-6" : "right-6"
                  }`}
                  style={{ backgroundColor: chatButtonColor }}
                >
                  {previewOpen ? (
                    <span className="text-xl font-bold">✕</span>
                  ) : (
                    <MessageSquare className="h-6 w-6" />
                  )}
                </button>

                {/* Simulated Chat Window */}
                {previewOpen && (
                  <div
                    className={`absolute bottom-24 z-30 flex flex-col rounded-2xl bg-white shadow-2xl border border-slate-200 overflow-hidden transition-all ${
                      position === "bottom-left" ? "left-6" : "right-6"
                    }`}
                    style={{ width: "360px", height: "480px" }}
                  >
                    {/* Header */}
                    <div
                      className="p-3.5 text-white flex items-center justify-between"
                      style={{ backgroundColor: primaryColor }}
                    >
                      <div className="flex items-center gap-2.5">
                        <div className="h-8 w-8 rounded-full bg-white/20 flex items-center justify-center text-sm">
                          🤖
                        </div>
                        <div>
                          <div className="font-bold text-xs leading-none">
                            {chatbotName}
                          </div>
                          <div className="flex items-center gap-1.5 text-[10px] text-white/80 mt-1">
                            <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 inline-block" />
                            <span>{businessName} • Online</span>
                          </div>
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => setPreviewOpen(false)}
                        className="text-white/80 hover:text-white text-xs p-1"
                      >
                        ✕
                      </button>
                    </div>

                    {/* Messages Body */}
                    <div className="flex-1 p-3 overflow-y-auto space-y-3 bg-slate-50 text-xs">
                      {previewMessages.map((msg, i) => (
                        <div
                          key={i}
                          className={`flex flex-col ${
                            msg.role === "user" ? "items-end" : "items-start"
                          }`}
                        >
                          <div
                            className={`p-2.5 rounded-xl max-w-[85%] text-xs ${
                              msg.role === "user"
                                ? "text-white rounded-br-none"
                                : "bg-white text-slate-800 border border-slate-200 rounded-bl-none shadow-sm"
                            }`}
                            style={
                              msg.role === "user"
                                ? { backgroundColor: primaryColor }
                                : {}
                            }
                          >
                            {msg.text}
                          </div>
                        </div>
                      ))}
                      {previewSending && (
                        <div className="flex items-center gap-1 bg-white p-2 rounded-xl border border-slate-200 w-fit">
                          <span className="h-1.5 w-1.5 rounded-full bg-slate-400 animate-bounce" />
                          <span className="h-1.5 w-1.5 rounded-full bg-slate-400 animate-bounce [animation-delay:0.2s]" />
                          <span className="h-1.5 w-1.5 rounded-full bg-slate-400 animate-bounce [animation-delay:0.4s]" />
                        </div>
                      )}
                    </div>

                    {/* Input */}
                    <form
                      onSubmit={handlePreviewSubmit}
                      className="p-2 border-t border-slate-100 bg-white flex gap-2"
                    >
                      <Input
                        value={previewInput}
                        onChange={(e) => setPreviewInput(e.target.value)}
                        placeholder="Type a message..."
                        className="text-xs h-8"
                      />
                      <Button
                        type="submit"
                        size="sm"
                        disabled={!previewInput.trim() || previewSending}
                        className="h-8 w-8 p-0"
                        style={{ backgroundColor: primaryColor }}
                      >
                        <Send className="h-3.5 w-3.5 text-white" />
                      </Button>
                    </form>
                  </div>
                )}
              </div>
            </CardContent>
          </Card>
        </TabsContent>

        {/* =================================================================== */}
        {/* TAB 4: WIDGET ANALYTICS */}
        {/* =================================================================== */}
        <TabsContent value="analytics" className="space-y-6 mt-6">
          {/* KPI metrics */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-xs font-semibold uppercase text-slate-500">
                  Total Visitor Sessions
                </CardTitle>
              </CardHeader>
              <CardContent>
                <div className="text-2xl font-bold text-slate-900">
                  {analytics?.total_conversations ?? 0}
                </div>
                <p className="text-xs text-slate-500 mt-1">
                  Unique visitor conversations
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-xs font-semibold uppercase text-slate-500">
                  Total Questions Answered
                </CardTitle>
              </CardHeader>
              <CardContent>
                <div className="text-2xl font-bold text-indigo-600">
                  {analytics?.total_questions ?? 0}
                </div>
                <p className="text-xs text-slate-500 mt-1">
                  Visitor queries grounded via RAG
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-xs font-semibold uppercase text-slate-500">
                  Avg. Response Latency
                </CardTitle>
              </CardHeader>
              <CardContent>
                <div className="text-2xl font-bold text-emerald-600">
                  {analytics?.avg_latency_ms ?? 380} ms
                </div>
                <p className="text-xs text-slate-500 mt-1">
                  Hybrid retrieval & Groq LLM generation
                </p>
              </CardContent>
            </Card>
          </div>

          {/* Activity Trend & Top Questions */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader>
                <CardTitle className="text-base text-slate-900">
                  Visitor Activity Trend (Last 7 Days)
                </CardTitle>
                <CardDescription className="text-xs">
                  Daily conversations and visitor questions.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart
                      data={
                        analytics?.activity_trend && analytics.activity_trend.length > 0
                          ? analytics.activity_trend
                          : [
                              { date: "Day 1", conversations: 2, questions: 5 },
                              { date: "Day 2", conversations: 4, questions: 9 },
                              { date: "Day 3", conversations: 6, questions: 14 },
                              { date: "Day 4", conversations: 5, questions: 11 },
                              { date: "Day 5", conversations: 8, questions: 18 },
                              { date: "Day 6", conversations: 10, questions: 22 },
                              { date: "Day 7", conversations: 12, questions: 27 },
                            ]
                      }
                      margin={{ top: 10, right: 10, left: -20, bottom: 0 }}
                    >
                      <defs>
                        <linearGradient id="widgetColor" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#4f46e5" stopOpacity={0.4} />
                          <stop offset="95%" stopColor="#4f46e5" stopOpacity={0} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                      <XAxis dataKey="date" tickLine={false} tick={{ fontSize: 11 }} />
                      <YAxis tickLine={false} tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Area
                        type="monotone"
                        dataKey="questions"
                        stroke="#4f46e5"
                        strokeWidth={2}
                        fillOpacity={1}
                        fill="url(#widgetColor)"
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-base text-slate-900">
                  Most Common Questions
                </CardTitle>
                <CardDescription className="text-xs">
                  Frequently asked topics by website visitors.
                </CardDescription>
              </CardHeader>
              <CardContent>
                {analytics?.top_questions && analytics.top_questions.length > 0 ? (
                  <div className="space-y-3">
                    {analytics.top_questions.map((q, idx) => (
                      <div
                        key={idx}
                        className="flex items-center justify-between rounded-lg bg-slate-50 p-2.5 border border-slate-100 text-xs"
                      >
                        <span className="truncate max-w-[180px] font-medium text-slate-800">
                          {q.question}
                        </span>
                        <Badge variant="outline" className="text-[10px]">
                          {q.count}x
                        </Badge>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="p-8 text-center text-xs text-slate-400">
                    No visitor questions recorded yet. Once visitors ask questions through your embedded widget, top queries will appear here.
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </TabsContent>
      </Tabs>

      {/* Confirmation Dialog for Regenerating Key */}
      <Dialog open={isRegenOpen} onOpenChange={setIsRegenOpen}>
        <DialogHeader>
          <div className="flex items-center gap-2 text-amber-600 mb-1">
            <AlertTriangle className="h-5 w-5" />
            <DialogTitle>Regenerate Public Widget Key</DialogTitle>
          </div>
          <DialogDescription>
            Are you sure you want to regenerate your public widget key? Your previous key will be immediately invalidated and any website using the old snippet will stop answering questions until updated.
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button
            variant="outline"
            onClick={() => setIsRegenOpen(false)}
            disabled={isRegenerating}
          >
            Cancel
          </Button>
          <Button
            variant="destructive"
            onClick={handleRegenerateKey}
            disabled={isRegenerating}
          >
            {isRegenerating ? "Regenerating..." : "Yes, Regenerate Key"}
          </Button>
        </DialogFooter>
      </Dialog>
    </div>
  );
}

