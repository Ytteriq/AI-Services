"use client";

import React from "react";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  History,
  MessageSquare,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import { CurrentUsage, MonthlyUsageHistoryItem } from "@/types/usage";

interface MonthlyUsageCardProps {
  usage: CurrentUsage | null;
  history?: MonthlyUsageHistoryItem[];
  isLoading: boolean;
  error?: string | null;
}

function formatUtcPeriodLabel(billingPeriod: string): string {
  const parts = billingPeriod.split("-");
  if (parts.length !== 2) return `${billingPeriod} (UTC)`;
  const year = Number(parts[0]);
  const month = Number(parts[1]);
  if (!year || !month) return `${billingPeriod} (UTC)`;
  const date = new Date(Date.UTC(year, month - 1, 1));
  return `${date.toLocaleDateString("en-US", {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  })} (UTC)`;
}

function formatUtcDate(isoString: string): string {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return isoString;
  return (
    date.toLocaleDateString("en-US", {
      month: "short",
      day: "numeric",
      year: "numeric",
      timeZone: "UTC",
    }) + " • 00:00 UTC"
  );
}

export function MonthlyUsageCard({
  usage,
  history = [],
  isLoading,
  error,
}: MonthlyUsageCardProps) {
  if (isLoading) {
    return (
      <Card>
        <CardHeader>
          <Skeleton className="h-5 w-48" />
          <Skeleton className="h-4 w-72 mt-1" />
        </CardHeader>
        <CardContent className="space-y-4">
          <Skeleton className="h-4 w-full" />
          <Skeleton className="h-16 w-full" />
        </CardContent>
      </Card>
    );
  }

  if (error || !usage) {
    return (
      <Card>
        <CardHeader>
          <CardTitle className="text-base font-semibold flex items-center gap-2">
            <MessageSquare className="h-4 w-4 text-indigo-600" />
            Monthly Message Usage
          </CardTitle>
          <CardDescription>
            {error || "Unable to load monthly message usage right now."}
          </CardDescription>
        </CardHeader>
      </Card>
    );
  }

  const pct = usage.usage_percentage;
  const pctFormatted = Number.isInteger(pct) ? `${pct}` : pct.toFixed(1);

  let indicatorClass = "bg-indigo-600";
  let statusBadgeVariant: "success" | "warning" | "destructive" = "success";
  let statusLabel = "Healthy";

  if (usage.is_limit_reached || usage.warning_level === "exceeded") {
    indicatorClass = "bg-red-600";
    statusBadgeVariant = "destructive";
    statusLabel = "Allowance Exhausted";
  } else if (usage.warning_level === "critical") {
    indicatorClass = "bg-orange-500";
    statusBadgeVariant = "destructive";
    statusLabel = "Critical (90%+)";
  } else if (usage.warning_level === "warning") {
    indicatorClass = "bg-amber-500";
    statusBadgeVariant = "warning";
    statusLabel = "Approaching Limit (80%+)";
  }

  return (
    <Card className="border-slate-200/90">
      <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between pb-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <CardTitle className="text-base font-semibold flex items-center gap-2">
              <MessageSquare className="h-4 w-4 text-indigo-600" />
              Monthly Message Usage
            </CardTitle>
            <Badge variant="outline" className="capitalize text-[11px]">
              {usage.plan_tier} Plan
            </Badge>
            <Badge variant={statusBadgeVariant} className="text-[11px]">
              {statusLabel}
            </Badge>
          </div>
          <CardDescription className="mt-1">
            Shared visitor chatbot allowance across all websites and widgets for this tenant.
          </CardDescription>
        </div>

        <div className="text-left sm:text-right">
          <div className="text-2xl font-bold tracking-tight text-slate-900">
            {usage.messages_used.toLocaleString()}{" "}
            <span className="text-sm font-medium text-slate-500">
              / {usage.monthly_limit.toLocaleString()} messages
            </span>
          </div>
          <div className="text-xs text-slate-500 mt-0.5">
            <span className="font-semibold text-slate-700">{pctFormatted}% used</span>
            {" • "}
            <span>
              {usage.remaining_messages.toLocaleString()} messages remaining
            </span>
          </div>
        </div>
      </CardHeader>

      <CardContent className="space-y-5">
        {/* Progress Bar */}
        <div className="space-y-2">
          <Progress
            value={pct}
            className="h-3 bg-slate-100"
            indicatorClassName={indicatorClass}
          />
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
            <div className="flex items-center gap-1.5">
              <Calendar className="h-3.5 w-3.5 text-slate-400" />
              <span>
                Billing Period:{" "}
                <strong className="font-medium text-slate-700">
                  {formatUtcPeriodLabel(usage.billing_period)}
                </strong>
              </span>
            </div>
            <div className="flex items-center gap-1.5">
              <RefreshCw className="h-3.5 w-3.5 text-slate-400" />
              <span>
                Next Reset:{" "}
                <strong className="font-medium text-slate-700">
                  {formatUtcDate(usage.next_reset_date)}
                </strong>
              </span>
            </div>
          </div>
        </div>

        {/* Warning / Exhaustion Alert Banner */}
        {usage.warning_message ? (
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
            {usage.is_limit_reached ? (
              <ShieldAlert className="h-4 w-4 text-red-600 shrink-0 mt-0.5" />
            ) : (
              <AlertTriangle
                className={`h-4 w-4 shrink-0 mt-0.5 ${
                  usage.warning_level === "critical"
                    ? "text-orange-600"
                    : "text-amber-600"
                }`}
              />
            )}
            <div className="space-y-0.5">
              <p className="font-semibold">
                {usage.is_limit_reached
                  ? "Monthly Message Allowance Exhausted"
                  : usage.warning_level === "critical"
                  ? "Critical Usage Warning (90% Threshold)"
                  : "Usage Warning (80% Threshold)"}
              </p>
              <p className="leading-relaxed">{usage.warning_message}</p>
            </div>
          </div>
        ) : (
          <div className="flex items-center gap-2 rounded-lg border border-slate-100 bg-slate-50/80 px-3 py-2 text-xs text-slate-600">
            <CheckCircle2 className="h-4 w-4 text-emerald-500 shrink-0" />
            <span>
              Your embedded website widgets are active and within your monthly allowance.
            </span>
          </div>
        )}

        {/* Historical Monthly Usage Summary */}
        {history.length > 0 && (
          <div className="pt-2 border-t border-slate-100">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-700 mb-2.5">
              <History className="h-3.5 w-3.5 text-slate-400" />
              <span>Monthly Usage History</span>
            </div>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              {history.slice(0, 3).map((item) => (
                <div
                  key={item.id}
                  className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 px-3 py-2 text-xs"
                >
                  <div>
                    <p className="font-semibold text-slate-800">
                      {formatUtcPeriodLabel(item.billing_period)}
                    </p>
                    <p className="text-[11px] text-slate-500">
                      {item.usage_percentage.toFixed(1)}% of{" "}
                      {item.monthly_limit.toLocaleString()}
                    </p>
                  </div>
                  <div className="text-right font-semibold text-slate-900">
                    {item.messages_used.toLocaleString()}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
