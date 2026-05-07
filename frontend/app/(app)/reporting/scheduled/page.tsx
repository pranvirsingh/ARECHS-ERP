"use client";

import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { showToast } from "@/components/ui/toast";
import { humanize } from "@/lib/utils";
import { CalendarClock, Plus } from "lucide-react";
import Link from "next/link";

interface ScheduledReport {
  id: string;
  report_name: string;
  cron_expression: string;
  next_run: string | null;
  last_run: string | null;
  last_status: string | null;
  format: string;
  recipients: string[];
  enabled: boolean;
  created_at: string;
}

const STATUS_VARIANTS: Record<string, "success" | "error" | "warning" | "default"> = {
  success: "success",
  failed: "error",
  running: "warning",
};

export default function ScheduledReportsPage() {
  const [items, setItems] = useState<ScheduledReport[]>([]);
  const [loading, setLoading] = useState(true);

  const fetchReports = () => {
    setLoading(true);
    api
      .get("/api/reporting/scheduled-reports")
      .then(async (resp) => {
        if (resp.ok) setItems(unwrapList<ScheduledReport>(await resp.json()));
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    fetchReports();
  }, []);

  const toggleEnabled = async (id: string, enabled: boolean) => {
    try {
      const resp = await api.patch(`/api/reporting/scheduled-reports/${id}`, { enabled: !enabled });
      if (resp.ok) {
        showToast(`Schedule ${enabled ? "disabled" : "enabled"}`, "success");
        fetchReports();
      }
    } catch {
      showToast("Failed to update schedule", "error");
    }
  };

  const columns: Column[] = [
    {
      key: "report_name",
      label: "Report",
      sortable: true,
      render: (row: ScheduledReport) => (
        <span className="font-medium" style={{ color: "var(--text-primary)" }}>
          {row.report_name}
        </span>
      ),
    },
    {
      key: "cron_expression",
      label: "Schedule",
      render: (row: ScheduledReport) => (
        <span className="font-mono text-xs" style={{ color: "var(--text-muted)" }}>
          {row.cron_expression}
        </span>
      ),
    },
    {
      key: "format",
      label: "Format",
      render: (row: ScheduledReport) => (
        <Badge variant="outline">{row.format.toUpperCase()}</Badge>
      ),
    },
    {
      key: "recipients",
      label: "Recipients",
      render: (row: ScheduledReport) => (
        <span className="text-xs truncate max-w-32 block" style={{ color: "var(--text-muted)" }}>
          {row.recipients.join(", ")}
        </span>
      ),
    },
    {
      key: "next_run",
      label: "Next Run",
      render: (row: ScheduledReport) => (
        <span className="text-xs" style={{ color: "var(--text-secondary)" }}>
          {row.next_run ? new Date(row.next_run).toLocaleString() : "-"}
        </span>
      ),
    },
    {
      key: "last_run",
      label: "Last Run",
      render: (row: ScheduledReport) => (
        <span className="text-xs" style={{ color: "var(--text-faint)" }}>
          {row.last_run ? new Date(row.last_run).toLocaleString() : "Never"}
        </span>
      ),
    },
    {
      key: "last_status",
      label: "Status",
      render: (row: ScheduledReport) =>
        row.last_status ? (
          <Badge variant={STATUS_VARIANTS[row.last_status] || "default"}>
            {humanize(row.last_status)}
          </Badge>
        ) : (
          <span className="text-xs" style={{ color: "var(--text-faint)" }}>-</span>
        ),
    },
    {
      key: "enabled",
      label: "Enabled",
      render: (row: ScheduledReport) => (
        <button
          onClick={(e) => { e.stopPropagation(); toggleEnabled(row.id, row.enabled); }}
          className="w-10 h-5 rounded-full relative transition-colors duration-150"
          style={{
            background: row.enabled ? "var(--accent)" : "var(--bg-elevated)",
          }}
        >
          <span
            className="absolute top-0.5 w-4 h-4 rounded-full transition-transform duration-150"
            style={{
              background: "var(--text-primary)",
              left: row.enabled ? "22px" : "2px",
            }}
          />
        </button>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Scheduled Reports"
        subtitle="Automate report delivery on a schedule"
        breadcrumbs={[
          { label: "Reporting", href: "/reporting/dashboard" },
          { label: "Scheduled" },
        ]}
        actions={
          <Link
            href="/reporting/scheduled/new"
            className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium"
            style={{ background: "var(--accent)", color: "#ffffff" }}
          >
            <Plus size={16} />
            New Schedule
          </Link>
        }
      />

      <DataTable
        columns={columns}
        data={items}
        loading={loading}
        emptyMessage="No scheduled reports"
        emptyIcon={CalendarClock}
      />
    </div>
  );
}
