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
import {
  Dialog,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
import {
  Cpu,
  Building2,
  User,
  Users,
  CheckCircle,
  Save,
  UserPlus,
  Crown,
  Trash2,
  AlertTriangle,
} from "lucide-react";
import { useAuth } from "@/contexts/auth-context";
import { authService } from "@/services/auth.service";
import { getErrorMessage } from "@/services/api-client";
import { WorkspaceMember } from "@/types/auth";
import { toast } from "sonner";

export default function SettingsPage() {
  const { tenant, user, refreshUser } = useAuth();
  const [tenantName, setTenantName] = useState(tenant?.name || "");
  const [isSaving, setIsSaving] = useState(false);

  // Members & ownership state
  const [members, setMembers] = useState<WorkspaceMember[]>([]);
  const [inviteEmail, setInviteEmail] = useState("");
  const [isInviting, setIsInviting] = useState(false);

  // Ownership transfer & deletion modals
  const [transferTarget, setTransferTarget] = useState<WorkspaceMember | null>(null);
  const [isTransferring, setIsTransferring] = useState(false);
  const [isDeleteOpen, setIsDeleteOpen] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);

  useEffect(() => {
    if (tenant?.name) {
      setTenantName(tenant.name);
    }
  }, [tenant?.name]);

  const loadMembers = async () => {
    if (!tenant) return;
    try {
      const res = await authService.listMembers();
      setMembers(res.items || []);
    } catch {
      // Ignore silent load errors
    }
  };

  useEffect(() => {
    loadMembers();
  }, [tenant?.id]);

  const handleSaveTenant = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!tenantName.trim()) return;
    setIsSaving(true);
    try {
      await authService.updateWorkspace(tenantName.trim());
      await refreshUser();
      toast.success("Workspace settings updated successfully");
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setIsSaving(false);
    }
  };

  const handleInviteMember = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inviteEmail.trim()) return;
    setIsInviting(true);
    try {
      await authService.addMember(inviteEmail.trim());
      setInviteEmail("");
      toast.success("User added to workspace with full workspace permissions");
      await loadMembers();
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setIsInviting(false);
    }
  };

  const handleTransferOwnership = async () => {
    if (!tenant || !transferTarget) return;
    setIsTransferring(true);
    try {
      await authService.transferOwnership(tenant.id, {
        new_owner_id: transferTarget.user_id,
      });
      setTransferTarget(null);
      await refreshUser();
      await loadMembers();
      toast.success(`Ownership transferred to ${transferTarget.email}`);
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setIsTransferring(false);
    }
  };

  const handleDeleteWorkspace = async () => {
    if (!tenant) return;
    setIsDeleting(true);
    try {
      await authService.deleteWorkspace(tenant.id);
      setIsDeleteOpen(false);
      await refreshUser();
      toast.success("Workspace deleted");
    } catch (err) {
      toast.error(getErrorMessage(err));
    } finally {
      setIsDeleting(false);
    }
  };

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">
          Platform Settings
        </h2>
        <p className="text-xs text-slate-500 sm:text-sm">
          Manage workspace configuration, members, AI pipeline parameters, and ownership.
        </p>
      </div>

      {/* Workspace Details */}
      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <Building2 className="h-5 w-5 text-indigo-600" />
            <CardTitle className="text-base font-semibold">
              Workspace Profile
            </CardTitle>
          </div>
          <CardDescription>
            All workspace members share equal access to manage knowledge bases, widgets, and settings.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSaveTenant} className="space-y-4">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label className="text-xs font-semibold text-slate-700">
                  Workspace Name
                </label>
                <Input
                  value={tenantName}
                  onChange={(e) => setTenantName(e.target.value)}
                  placeholder="Workspace name"
                  required
                />
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-semibold text-slate-700">
                  Slug / Namespace
                </label>
                <Input
                  value={tenant?.slug || ""}
                  disabled
                  className="bg-slate-50 text-slate-500"
                />
              </div>
            </div>

            <div className="rounded-lg bg-slate-50 p-3 text-xs space-y-1.5 border border-slate-100">
              <div className="flex justify-between">
                <span className="text-slate-500">Workspace ID:</span>
                <span className="font-mono text-slate-800">{tenant?.id || "—"}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Permission Model:</span>
                <Badge variant="default" className="text-[10px]">
                  {tenant?.is_owner ? "Workspace Owner" : "Workspace User"}
                </Badge>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Isolation Boundary:</span>
                <span className="text-emerald-600 font-medium flex items-center gap-1">
                  <CheckCircle className="h-3 w-3" /> Enforced Server-Side
                </span>
              </div>
            </div>

            <Button type="submit" disabled={isSaving || !tenantName.trim()} size="sm">
              <Save className="mr-1.5 h-3.5 w-3.5" />
              {isSaving ? "Saving..." : "Save Changes"}
            </Button>
          </form>
        </CardContent>
      </Card>

      {/* Workspace Members & Ownership */}
      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <Users className="h-5 w-5 text-indigo-600" />
            <CardTitle className="text-base font-semibold">
              Workspace Members &amp; Ownership
            </CardTitle>
          </div>
          <CardDescription>
            Every user added to this workspace has full workspace access. Only the workspace owner can transfer ownership or delete the workspace.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <form onSubmit={handleInviteMember} className="flex gap-2">
            <Input
              type="email"
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              placeholder="Add registered user by email..."
              className="text-xs"
            />
            <Button type="submit" size="sm" disabled={isInviting || !inviteEmail.trim()}>
              <UserPlus className="mr-1.5 h-3.5 w-3.5" />
              {isInviting ? "Adding..." : "Add Member"}
            </Button>
          </form>

          <div className="divide-y divide-slate-100 rounded-lg border border-slate-100">
            {members.map((m) => (
              <div
                key={m.user_id}
                className="flex items-center justify-between px-3 py-2.5 text-xs"
              >
                <div className="flex items-center gap-2">
                  <span className="font-medium text-slate-800">{m.email}</span>
                  {m.is_owner && (
                    <Badge variant="default" className="text-[10px]">
                      <Crown className="mr-1 h-2.5 w-2.5" />
                      Owner
                    </Badge>
                  )}
                </div>

                {tenant?.is_owner && !m.is_owner && (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="h-7 text-[11px]"
                    onClick={() => setTransferTarget(m)}
                  >
                    Transfer Ownership
                  </Button>
                )}
              </div>
            ))}
            {members.length === 0 && (
              <div className="px-3 py-4 text-center text-xs text-slate-400">
                No workspace members found.
              </div>
            )}
          </div>

          {tenant?.is_owner && (
            <div className="flex items-center justify-between rounded-lg border border-red-200 bg-red-50/70 p-3 text-xs">
              <div>
                <p className="font-semibold text-red-900">Delete Workspace</p>
                <p className="text-red-700 mt-0.5">
                  Permanently delete this workspace, its knowledge bases, documents, and widget settings. Only the workspace owner can perform this action.
                </p>
              </div>
              <Button
                type="button"
                variant="destructive"
                size="sm"
                onClick={() => setIsDeleteOpen(true)}
              >
                <Trash2 className="mr-1.5 h-3.5 w-3.5" />
                Delete
              </Button>
            </div>
          )}
        </CardContent>
      </Card>

      {/* AI Pipeline Architecture Configuration */}
      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <Cpu className="h-5 w-5 text-indigo-600" />
            <CardTitle className="text-base font-semibold">
              RAG &amp; Retrieval Infrastructure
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
            <Badge variant="outline">
              HttpOnly Cookie Session (15m access / 7d refresh rotation)
            </Badge>
          </div>
        </CardContent>
      </Card>

      {/* Transfer Ownership Confirmation */}
      <Dialog open={!!transferTarget} onOpenChange={(open) => !open && setTransferTarget(null)}>
        <DialogHeader>
          <DialogTitle>Transfer Workspace Ownership</DialogTitle>
          <DialogDescription>
            Transfer ownership of <strong>{tenant?.name}</strong> to{" "}
            <strong>{transferTarget?.email}</strong>? You will remain a workspace user with access to workspace features, but only the new owner will be able to delete the workspace or transfer ownership again.
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button variant="outline" onClick={() => setTransferTarget(null)} disabled={isTransferring}>
            Cancel
          </Button>
          <Button onClick={handleTransferOwnership} disabled={isTransferring}>
            {isTransferring ? "Transferring..." : "Confirm Transfer"}
          </Button>
        </DialogFooter>
      </Dialog>

      {/* Delete Workspace Confirmation */}
      <Dialog open={isDeleteOpen} onOpenChange={setIsDeleteOpen}>
        <DialogHeader>
          <div className="flex items-center gap-2 text-red-600 mb-1">
            <AlertTriangle className="h-5 w-5" />
            <DialogTitle>Delete Workspace</DialogTitle>
          </div>
          <DialogDescription>
            Are you sure you want to permanently delete <strong>{tenant?.name}</strong>? This action cannot be undone.
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button variant="outline" onClick={() => setIsDeleteOpen(false)} disabled={isDeleting}>
            Cancel
          </Button>
          <Button variant="destructive" onClick={handleDeleteWorkspace} disabled={isDeleting}>
            {isDeleting ? "Deleting..." : "Yes, Delete Workspace"}
          </Button>
        </DialogFooter>
      </Dialog>
    </div>
  );
}
