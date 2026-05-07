"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { AlertTriangle } from "lucide-react";

interface StockAlert {
  id: string;
  item_name: string;
  item_code: string | null;
  alert_type: string;
  current_level: number;
  threshold_level: number;
  uom: string | null;
  godown_name: string | null;
  is_acknowledged: boolean;
  created_at: string;
}

const ALERT_TYPE_MAP: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  below_min: "error", above_max: "warning", below_reorder: "warning",
};

const ALERT_TYPE_LABELS: Record<string, string> = {
  below_min: "Below Minimum", above_max: "Above Maximum", below_reorder: "Below Reorder",
};

export default function StockAlertsPage() {
  const [items, setItems] = useState<StockAlert[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [typeFilter, setTypeFilter] = useState("");

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams({ page: String(page), page_size: "25" });
    if (typeFilter) params.set("alert_type", typeFilter);
    api.get(`/api/inventory/alerts?${params.toString()}`)
      .then(async (resp) => { if (resp.ok) { const d = await resp.json(); setItems(d.items); setTotal(d.total); } else setError("Failed to load stock alerts"); })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, [page, typeFilter]);

  const columns: Column[] = [
    { key: "item_name", label: "Item", sortable: true },
    { key: "item_code", label: "Code", render: (row) => row.item_code || "\u2014" },
    { key: "alert_type", label: "Alert Type", render: (row) => <Badge variant={ALERT_TYPE_MAP[row.alert_type] || "default"}>{ALERT_TYPE_LABELS[row.alert_type] || row.alert_type}</Badge> },
    {
      key: "current_level", label: "Current Level", className: "text-right",
      render: (row) => <span className="font-mono font-bold" style={{ color: "var(--error)" }}>{Number(row.current_level).toLocaleString()} {row.uom || ""}</span>,
    },
    {
      key: "threshold_level", label: "Threshold", className: "text-right",
      render: (row) => <span className="font-mono" style={{ color: "var(--text-muted)" }}>{Number(row.threshold_level).toLocaleString()} {row.uom || ""}</span>,
    },
    { key: "godown_name", label: "Godown", render: (row) => row.godown_name || "\u2014" },
    { key: "created_at", label: "Date", render: (row) => new Date(row.created_at).toLocaleDateString() },
  ];

  return (
    <div>
      <PageHeader
        title={`Stock Alerts${total > 0 ? ` (${total})` : ""}`}
        breadcrumbs={[{ label: "Inventory", href: "/inventory" }, { label: "Alerts" }]}
      />
      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <div className="flex gap-3 mb-4">
        <select value={typeFilter} onChange={(e) => { setTypeFilter(e.target.value); setPage(1); }}
          className="px-3 py-2 rounded-lg text-sm outline-none" style={{ background: "var(--bg-card)", border: "1px solid var(--border-primary)", color: "var(--text-primary)" }}>
          <option value="">All Types</option>
          <option value="below_min">Below Minimum</option>
          <option value="above_max">Above Maximum</option>
          <option value="below_reorder">Below Reorder</option>
        </select>
      </div>

      <DataTable columns={columns} data={items} loading={loading} emptyMessage="No alerts found" emptyIcon={AlertTriangle}
        pagination={{ page, pageSize: 25, total, onPageChange: setPage }} />
    </div>
  );
}
