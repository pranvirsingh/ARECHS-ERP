"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { KpiCard } from "@/components/ui/kpi-card";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/loading";
import {
  BarChart3,
  TrendingUp,
  Table,
  Settings,
  RefreshCw,
} from "lucide-react";
import Link from "next/link";

interface Widget {
  id: string;
  title: string;
  type: "number" | "chart" | "table" | "progress";
  value: string | number | null;
  change_pct: number | null;
  data: Record<string, unknown> | null;
}

interface DashboardConfig {
  widgets: Widget[];
  last_updated: string;
}

export default function UnifiedDashboardPage() {
  const [config, setConfig] = useState<DashboardConfig | null>(null);
  const [loading, setLoading] = useState(true);

  const loadDashboard = () => {
    setLoading(true);
    api
      .get("/api/reporting/dashboard")
      .then(async (resp) => {
        if (resp.ok) setConfig(await resp.json());
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadDashboard();
  }, []);

  const formatValue = (val: string | number | null) => {
    if (val === null) return "-";
    if (typeof val === "number") return new Intl.NumberFormat("en-IN").format(val);
    return val;
  };

  return (
    <div>
      <PageHeader
        title="Reports Dashboard"
        subtitle={config?.last_updated ? `Last updated: ${config.last_updated}` : undefined}
        breadcrumbs={[{ label: "Reporting" }, { label: "Dashboard" }]}
        actions={
          <div className="flex items-center gap-2">
            <button
              onClick={loadDashboard}
              className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-sm font-medium transition-colors duration-150"
              style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
            >
              <RefreshCw size={14} />
              Refresh
            </button>
            <Link
              href="/reporting/builder"
              className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-sm font-medium transition-colors duration-150"
              style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
            >
              <Settings size={14} />
              Customize
            </Link>
          </div>
        }
      />

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Card key={i}>
              <CardContent className="p-4 space-y-3">
                <Skeleton className="h-3 w-20" />
                <Skeleton className="h-8 w-24" />
                <Skeleton className="h-3 w-16" />
              </CardContent>
            </Card>
          ))}
        </div>
      ) : !config || config.widgets.length === 0 ? (
        <Card>
          <CardContent className="p-0">
            <EmptyState
              icon={BarChart3}
              title="No widgets configured"
              description="Set up your dashboard with custom KPI widgets."
              action={
                <Link
                  href="/reporting/builder"
                  className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium"
                  style={{ background: "var(--accent)", color: "#ffffff" }}
                >
                  <Settings size={14} />
                  Set Up Dashboard
                </Link>
              }
            />
          </CardContent>
        </Card>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {config.widgets.map((w) => {
            if (w.type === "number") {
              return (
                <KpiCard
                  key={w.id}
                  title={w.title}
                  value={formatValue(w.value)}
                  icon={TrendingUp}
                  trend={
                    w.change_pct !== null
                      ? { value: w.change_pct, label: "vs last period" }
                      : undefined
                  }
                />
              );
            }

            if (w.type === "progress") {
              return (
                <Card key={w.id}>
                  <CardContent className="p-4">
                    <p
                      className="text-[11px] font-medium uppercase tracking-wider mb-1"
                      style={{ color: "var(--text-muted)" }}
                    >
                      {w.title}
                    </p>
                    <p
                      className="text-2xl font-bold mb-2"
                      style={{ color: "var(--text-primary)" }}
                    >
                      {formatValue(w.value)}%
                    </p>
                    <div
                      className="w-full h-2 rounded-full"
                      style={{ background: "var(--bg-elevated)" }}
                    >
                      <div
                        className="h-2 rounded-full transition-all duration-500"
                        style={{
                          width: `${Math.min(Number(w.value) || 0, 100)}%`,
                          background: "var(--accent)",
                        }}
                      />
                    </div>
                  </CardContent>
                </Card>
              );
            }

            return (
              <Card key={w.id}>
                <CardContent className="p-4">
                  <p
                    className="text-[11px] font-medium uppercase tracking-wider mb-2"
                    style={{ color: "var(--text-muted)" }}
                  >
                    {w.title}
                  </p>
                  <div
                    className="h-24 flex items-center justify-center rounded"
                    style={{ background: "var(--bg-elevated)" }}
                  >
                    {w.type === "chart" ? (
                      <BarChart3 size={24} style={{ color: "var(--text-faint)" }} />
                    ) : (
                      <Table size={24} style={{ color: "var(--text-faint)" }} />
                    )}
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
