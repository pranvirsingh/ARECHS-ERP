"use client";

import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { KpiCard } from "@/components/ui/kpi-card";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/loading";
import {
  Plug,
  CheckCircle,
  AlertTriangle,
  XCircle,
  Clock,
  RefreshCw,
} from "lucide-react";

interface ModuleStatus {
  id: string;
  module_key: string;
  module_label: string;
  status: "connected" | "pending" | "error" | "not_started";
  last_check_at: string | null;
  notes: string | null;
}

const STATUS_BADGE: Record<string, { variant: "success" | "warning" | "error" | "default"; icon: typeof CheckCircle }> = {
  connected: { variant: "success", icon: CheckCircle },
  pending: { variant: "warning", icon: Clock },
  error: { variant: "error", icon: XCircle },
  not_started: { variant: "default", icon: AlertTriangle },
};

export default function IntegrationPage() {
  const [modules, setModules] = useState<ModuleStatus[]>([]);
  const [loading, setLoading] = useState(true);

  const loadData = () => {
    setLoading(true);
    api
      .get("/api/admin/integration-status")
      .then(async (resp) => {
        if (resp.ok) setModules(unwrapList<ModuleStatus>(await resp.json()));
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadData();
  }, []);

  const connected = modules.filter((m) => m.status === "connected").length;
  const errors = modules.filter((m) => m.status === "error").length;
  const pending = modules.filter((m) => m.status === "pending").length;

  return (
    <div>
      <PageHeader
        title="Integration Status"
        subtitle="Monitor module connectivity and integration health"
        breadcrumbs={[
          { label: "Admin", href: "/admin" },
          { label: "Integration" },
        ]}
        actions={
          <button
            onClick={loadData}
            className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-sm font-medium transition-colors duration-150"
            style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
          >
            <RefreshCw size={14} />
            Refresh
          </button>
        }
      />

      {/* KPI Cards */}
      {!loading && (
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-6">
          <KpiCard title="Total Modules" value={modules.length} icon={Plug} />
          <KpiCard title="Connected" value={connected} icon={CheckCircle} />
          <KpiCard title="Pending" value={pending} icon={Clock} />
          <KpiCard title="Errors" value={errors} icon={XCircle} />
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {Array.from({ length: 6 }).map((_, i) => (
            <Card key={i}>
              <CardContent className="p-5 space-y-3">
                <Skeleton className="h-4 w-32" />
                <Skeleton className="h-3 w-24" />
                <Skeleton className="h-3 w-48" />
              </CardContent>
            </Card>
          ))}
        </div>
      ) : modules.length === 0 ? (
        <Card>
          <CardContent className="p-0">
            <EmptyState icon={Plug} title="No integration data" description="Integration status will appear here once modules are configured." />
          </CardContent>
        </Card>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {modules.map((m) => {
            const statusInfo = STATUS_BADGE[m.status] || STATUS_BADGE.not_started;
            const StatusIcon = statusInfo.icon;
            return (
              <Card key={m.id}>
                <CardContent className="p-5">
                  <div className="flex items-start justify-between mb-3">
                    <div>
                      <h3 className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                        {m.module_label}
                      </h3>
                      <p className="text-xs font-mono mt-0.5" style={{ color: "var(--text-faint)" }}>
                        {m.module_key}
                      </p>
                    </div>
                    <Badge variant={statusInfo.variant}>
                      <StatusIcon size={10} className="mr-1" />
                      {m.status}
                    </Badge>
                  </div>
                  {m.notes && (
                    <p className="text-xs mb-2" style={{ color: "var(--text-muted)" }}>
                      {m.notes}
                    </p>
                  )}
                  <p className="text-xs" style={{ color: "var(--text-faint)" }}>
                    Last check: {m.last_check_at ? new Date(m.last_check_at).toLocaleString() : "Never"}
                  </p>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
