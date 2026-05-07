"use client";

import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";
import { ErrorLog } from "@/lib/types";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { KpiCard } from "@/components/ui/kpi-card";
import { EmptyState } from "@/components/ui/empty-state";
import { showToast } from "@/components/ui/toast";
import {
  AlertTriangle,
  CheckCircle,
  ChevronDown,
  ChevronRight,
  Bug,
  XCircle,
} from "lucide-react";

export default function ErrorLogPage() {
  const [errors, setErrors] = useState<ErrorLog[]>([]);
  const [loading, setLoading] = useState(true);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [filter, setFilter] = useState<"all" | "unresolved" | "resolved">("unresolved");

  const loadErrors = () => {
    setLoading(true);
    api
      .get(`/api/admin/errors?filter=${filter}`)
      .then(async (resp) => {
        if (resp.ok) setErrors(unwrapList<ErrorLog>(await resp.json()));
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadErrors();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filter]);

  const markResolved = async (errorId: string) => {
    const resp = await api.patch(`/api/admin/errors/${errorId}/resolve`, {});
    if (resp.ok) {
      showToast("Error marked as resolved", "success");
      setErrors((prev) =>
        prev.map((e) =>
          e.id === errorId
            ? { ...e, resolved: true, resolved_at: new Date().toISOString() }
            : e
        )
      );
    } else {
      showToast("Failed to resolve error", "error");
    }
  };

  const openCount = errors.filter((e) => !e.resolved).length;
  const resolvedCount = errors.filter((e) => e.resolved).length;

  const filters = ["all", "unresolved", "resolved"] as const;

  return (
    <div>
      <PageHeader
        title="Error Logs"
        subtitle="Track and resolve application errors"
        breadcrumbs={[
          { label: "Admin", href: "/admin" },
          { label: "Error Logs" },
        ]}
        actions={
          <div className="flex items-center gap-1 rounded-lg border overflow-hidden" style={{ borderColor: "var(--border-primary)" }}>
            {filters.map((f) => (
              <button
                key={f}
                onClick={() => setFilter(f)}
                className="px-3 py-1.5 text-xs font-medium transition-colors duration-150 capitalize"
                style={{
                  background: filter === f ? "var(--accent)" : "transparent",
                  color: filter === f ? "#ffffff" : "var(--text-muted)",
                }}
              >
                {f}
              </button>
            ))}
          </div>
        }
      />

      {/* KPIs */}
      {!loading && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
          <KpiCard title="Total Errors" value={errors.length} icon={Bug} />
          <KpiCard title="Open" value={openCount} icon={XCircle} />
          <KpiCard title="Resolved" value={resolvedCount} icon={CheckCircle} />
        </div>
      )}

      {loading ? (
        <Card>
          <CardContent className="p-6">
            <div className="animate-pulse space-y-3">
              {Array.from({ length: 5 }).map((_, i) => (
                <div key={i} className="h-12 rounded" style={{ background: "var(--bg-elevated)" }} />
              ))}
            </div>
          </CardContent>
        </Card>
      ) : errors.length === 0 ? (
        <Card>
          <CardContent className="p-0">
            <EmptyState
              icon={CheckCircle}
              title="No errors found"
              description={filter === "unresolved" ? "All errors have been resolved." : "No error logs match the current filter."}
            />
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-2">
          {errors.map((err) => (
            <Card key={err.id}>
              <CardContent className="p-0">
                <button
                  onClick={() => setExpandedId(expandedId === err.id ? null : err.id)}
                  className="w-full flex items-center gap-3 px-4 py-3 text-left"
                >
                  {expandedId === err.id ? (
                    <ChevronDown size={14} style={{ color: "var(--text-muted)" }} />
                  ) : (
                    <ChevronRight size={14} style={{ color: "var(--text-muted)" }} />
                  )}
                  <Badge variant="info">{err.module}</Badge>
                  <span className="font-mono text-xs" style={{ color: "var(--text-muted)" }}>
                    {err.error_type}
                  </span>
                  <span
                    className="flex-1 text-sm truncate"
                    style={{ color: "var(--text-primary)" }}
                  >
                    {err.message}
                  </span>
                  <span className="text-xs whitespace-nowrap" style={{ color: "var(--text-faint)" }}>
                    {new Date(err.created_at).toLocaleString()}
                  </span>
                  <Badge variant={err.resolved ? "success" : "error"}>
                    {err.resolved ? "Resolved" : "Open"}
                  </Badge>
                </button>

                {expandedId === err.id && (
                  <div
                    className="border-t px-4 py-3"
                    style={{ borderColor: "var(--border-subtle)" }}
                  >
                    {err.traceback && (
                      <pre
                        className="rounded-lg p-4 text-xs font-mono overflow-x-auto whitespace-pre-wrap max-h-64 overflow-y-auto mb-3"
                        style={{
                          background: "var(--bg-elevated)",
                          color: "var(--text-secondary)",
                        }}
                      >
                        {err.traceback}
                      </pre>
                    )}
                    <div className="flex items-center justify-between">
                      <div className="text-xs" style={{ color: "var(--text-muted)" }}>
                        {err.resolved_at && (
                          <span>
                            Resolved at {new Date(err.resolved_at).toLocaleString()}
                            {err.resolved_by && ` by ${err.resolved_by}`}
                          </span>
                        )}
                      </div>
                      {!err.resolved && (
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            markResolved(err.id);
                          }}
                          className="inline-flex items-center gap-1 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors duration-150"
                          style={{ background: "var(--success-bg)", color: "var(--success)" }}
                        >
                          <CheckCircle size={12} />
                          Mark Resolved
                        </button>
                      )}
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
