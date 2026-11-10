"use client";

import React, { useState } from "react";
import { Sidebar } from "@/components/layout/sidebar";
import { Header } from "@/components/layout/header";
import { MobileNav } from "@/components/layout/mobile-nav";
import { useAuth } from "@/contexts/auth-context";
import { Dialog, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Building2, Plus } from "lucide-react";

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const { tenant, createOrganization, isLoading } = useAuth();
  const [newOrgName, setNewOrgName] = useState("");
  const [isCreatingOrg, setIsCreatingOrg] = useState(false);

  const handleCreateOrg = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newOrgName.trim()) return;
    setIsCreatingOrg(true);
    try {
      await createOrganization(newOrgName.trim());
      setNewOrgName("");
    } catch {
      // error handled in context
    } finally {
      setIsCreatingOrg(false);
    }
  };

  const showOrgSetupModal = !isLoading && !tenant;

  return (
    <div className="flex h-screen overflow-hidden bg-slate-50">
      {/* Desktop Sidebar */}
      <Sidebar className="hidden lg:flex" />

      {/* Mobile Drawer */}
      <MobileNav
        open={mobileNavOpen}
        onClose={() => setMobileNavOpen(false)}
      />

      {/* Main Content Area */}
      <div className="flex flex-1 flex-col overflow-y-auto">
        <Header onMobileMenuToggle={() => setMobileNavOpen(true)} />

        <main className="flex-1 p-4 sm:p-6 lg:p-8">
          <div className="mx-auto max-w-7xl">{children}</div>
        </main>
      </div>

      {/* Organization Setup Modal if user has no tenant */}
      <Dialog open={showOrgSetupModal} onOpenChange={() => {}}>
        <form onSubmit={handleCreateOrg}>
          <DialogHeader>
            <div className="flex items-center gap-2 text-indigo-600 mb-2">
              <Building2 className="h-6 w-6" />
            </div>
            <DialogTitle>Setup your Organization</DialogTitle>
            <DialogDescription>
              Create your organization or workspace to begin managing isolated knowledge bases, vector indexes, and AI assistant chats.
            </DialogDescription>
          </DialogHeader>

          <div className="py-4 space-y-3">
            <label className="text-xs font-semibold text-slate-700">
              Organization Name
            </label>
            <Input
              placeholder="e.g. Acme Corp or Grand Palace Hotel"
              value={newOrgName}
              onChange={(e) => setNewOrgName(e.target.value)}
              required
              autoFocus
            />
          </div>

          <DialogFooter>
            <Button type="submit" disabled={isCreatingOrg || !newOrgName.trim()}>
              <Plus className="mr-2 h-4 w-4" />
              {isCreatingOrg ? "Creating..." : "Create Organization"}
            </Button>
          </DialogFooter>
        </form>
      </Dialog>
    </div>
  );
}

