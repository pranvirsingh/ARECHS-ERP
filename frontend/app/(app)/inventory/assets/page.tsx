"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Building2, Search } from "lucide-react";

interface Asset {
  id: string;
  asset_name: string;
  asset_code: string | null;
  asset_type: string | null;
  category: string | null;
  location: string | null;
  purchase_date: string | null;
  purchase_value: number | null;
  currency: string | null;
  current_value: number | null;
  depreciation_method: string | null;
  useful_life_years: number | null;
  assigned_to: string | null;
  status: string;
  is_active: boolean;
  created_at: string;
}

const STATUS_MAP: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  in_use: "success", in_storage: "info", under_repair: "warning", disposed: "default", written_off: "error",
};

export default function AssetManagementPage() {
  const [items, setItems] = useState<Asset[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams({ page: String(page), page_size: "25" });
    if (search) params.set("search", search);
    if (statusFilter) params.set("status", statusFilter);
    api.get(`/api/inventory/assets?${params.toString()}`)
      .then(async (resp) => { if (resp.ok) { const d = await resp.json(); setItems(d.items); setTotal(d.total); } else setError("Failed to load assets"); })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, [page, search, statusFilter]);

  const columns: Column[] = [
    { key: "asset_name", label: "Asset Name", sortable: true },
    { key: "asset_code", label: "Code", render: (row) => row.asset_code || "\u2014" },
    { key: "asset_type", label: "Type", render: (row) => row.asset_type ? <Badge variant="outline">{row.asset_type}</Badge> : "\u2014" },
    { key: "category", label: "Category", render: (row) => row.category || "\u2014" },
    { key: "location", label: "Location", render: (row) => row.location || "\u2014" },
    {
      key: "purchase_value", label: "Purchase Value", className: "text-right",
      render: (row) => row.purchase_value != null ? <span className="font-mono">{row.currency || ""} {Number(row.purchase_value).toLocaleString()}</span> : "\u2014",
    },
    {
      key: "current_value", label: "Current Value", className: "text-right",
      render: (row) => row.current_value != null ? <span className="font-mono">{row.currency || ""} {Number(row.current_value).toLocaleString()}</span> : "\u2014",
    },
    { key: "assigned_to", label: "Assigned To", render: (row) => row.assigned_to || "\u2014" },
    { key: "status", label: "Status", render: (row) => <Badge variant={STATUS_MAP[row.status] || "default"}>{row.status?.replace(/_/g, " ")}</Badge> },
  ];

  return (
    <div>
      <PageHeader title="Asset Management" subtitle="Track company assets, depreciation, and assignments"
        breadcrumbs={[{ label: "Inventory", href: "/inventory" }, { label: "Assets" }]} />
      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <div className="flex gap-3 mb-4">
        <div className="relative flex-1 max-w-md">
          <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: "var(--text-muted)" }} />
          <input type="text" placeholder="Search assets..." value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            className="w-full pl-9 pr-3 py-2 rounded-lg text-sm outline-none"
            style={{ background: "var(--bg-card)", border: "1px solid var(--border-primary)", color: "var(--text-primary)" }} />
        </div>
        <select value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
          className="px-3 py-2 rounded-lg text-sm outline-none" style={{ background: "var(--bg-card)", border: "1px solid var(--border-primary)", color: "var(--text-primary)" }}>
          <option value="">All Statuses</option>
          <option value="in_use">In Use</option>
          <option value="in_storage">In Storage</option>
          <option value="under_repair">Under Repair</option>
          <option value="disposed">Disposed</option>
          <option value="written_off">Written Off</option>
        </select>
      </div>

      <DataTable columns={columns} data={items} loading={loading} emptyMessage="No assets found" emptyIcon={Building2}
        pagination={{ page, pageSize: 25, total, onPageChange: setPage }} />
    </div>
  );
}
