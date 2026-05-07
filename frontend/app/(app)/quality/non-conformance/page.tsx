"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { humanize } from "@/lib/utils";
import { ShieldAlert } from "lucide-react";

interface NonConformance {
  id: string;
  nc_number: string;
  description: string;
  source: string | null;
  severity: string | null;
  status: string;
  capa_status: string | null;
  assigned_to: string | null;
  batch_number: string | null;
  product_name: string | null;
  root_cause: string | null;
  corrective_action: string | null;
  preventive_action: string | null;
  created_at: string;
  closed_at: string | null;
}

const STATUS_MAP: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  open: "warning", under_review: "info", capa_in_progress: "info", closed: "success", cancelled: "default",
};

const CAPA_MAP: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  not_started: "default", in_progress: "warning", completed: "success", verified: "success",
};

export default function NonConformancePage() {
  const [items, setItems] = useState<NonConformance[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams({ page: String(page), page_size: "25" });
    if (statusFilter) params.set("status", statusFilter);
    api.get(`/api/quality/non-conformances?${params.toString()}`)
      .then(async (resp) => { if (resp.ok) { const d = await resp.json(); setItems(d.items); setTotal(d.total); } else setError("Failed to load non-conformances"); })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, [page, statusFilter]);

  const columns: Column[] = [
    { key: "nc_number", label: "NC Number", sortable: true },
    { key: "description", label: "Description", className: "max-w-[250px] truncate" },
    { key: "product_name", label: "Product", render: (row) => row.product_name || "\u2014" },
    { key: "batch_number", label: "Batch", render: (row) => row.batch_number || "\u2014" },
    { key: "source", label: "Source", render: (row) => row.source ? <Badge variant="outline">{humanize(row.source)}</Badge> : "\u2014" },
    { key: "severity", label: "Severity", render: (row) => row.severity ? <Badge variant={row.severity === "critical" || row.severity === "high" ? "error" : row.severity === "medium" ? "warning" : "success"}>{humanize(row.severity)}</Badge> : "\u2014" },
    { key: "status", label: "Status", render: (row) => <Badge variant={STATUS_MAP[row.status] || "default"}>{humanize(row.status)}</Badge> },
    { key: "capa_status", label: "CAPA", render: (row) => row.capa_status ? <Badge variant={CAPA_MAP[row.capa_status] || "default"}>{humanize(row.capa_status)}</Badge> : "\u2014" },
    { key: "assigned_to", label: "Assigned To", render: (row) => row.assigned_to || "\u2014" },
    { key: "created_at", label: "Date", render: (row) => new Date(row.created_at).toLocaleDateString() },
  ];

  return (
    <div>
      <PageHeader title="Non-Conformance" subtitle="Track non-conformances and CAPA status"
        breadcrumbs={[{ label: "Quality", href: "/quality" }, { label: "Non-Conformance" }]} />
      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <div className="flex gap-3 mb-4">
        <select value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
          className="px-3 py-2 rounded-lg text-sm outline-none" style={{ background: "var(--bg-card)", border: "1px solid var(--border-primary)", color: "var(--text-primary)" }}>
          <option value="">All Statuses</option>
          <option value="open">Open</option>
          <option value="under_review">Under Review</option>
          <option value="capa_in_progress">CAPA In Progress</option>
          <option value="closed">Closed</option>
        </select>
      </div>

      <DataTable columns={columns} data={items} loading={loading} emptyMessage="No non-conformances found" emptyIcon={ShieldAlert}
        pagination={{ page, pageSize: 25, total, onPageChange: setPage }} />
    </div>
  );
}
