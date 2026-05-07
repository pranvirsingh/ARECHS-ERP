"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Warehouse } from "lucide-react";

interface Godown {
  id: string;
  godown_name: string;
  godown_code: string | null;
  godown_type: string | null;
  parent_godown_id: string | null;
  location: string | null;
  capacity: number | null;
  is_active: boolean;
  tally_guid: string | null;
  created_at: string;
}

const GODOWN_TYPES = [
  { value: "main", label: "Main" },
  { value: "sub", label: "Sub" },
  { value: "bonded", label: "Bonded" },
  { value: "cold_storage", label: "Cold Storage" },
  { value: "open_yard", label: "Open Yard" },
  { value: "engineering", label: "Engineering" },
] as const;

function formatGodownType(type: string | null): string {
  if (!type) return "\u2014";
  const match = GODOWN_TYPES.find((t) => t.value === type);
  return match ? match.label : type.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export default function GodownListPage() {
  const [items, setItems] = useState<Godown[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [typeFilter, setTypeFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams({ page: String(page), page_size: "25" });
    if (typeFilter) params.set("godown_type", typeFilter);
    api.get(`/api/inventory/godowns?${params}`)
      .then(async (resp) => { if (resp.ok) { const d = await resp.json(); const arr = Array.isArray(d) ? d : d.items ?? []; setItems(arr); setTotal(Array.isArray(d) ? arr.length : d.total ?? arr.length); } else setError("Failed to load godowns"); })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, [page, typeFilter]);

  const columns: Column[] = [
    { key: "godown_name", label: "Godown Name", sortable: true },
    { key: "godown_code", label: "Code", render: (row) => row.godown_code || "\u2014" },
    { key: "godown_type", label: "Type", render: (row) => formatGodownType(row.godown_type) },
    { key: "location", label: "Location", render: (row) => row.location || "\u2014" },
    { key: "capacity", label: "Capacity", className: "text-right", render: (row) => row.capacity != null ? Number(row.capacity).toLocaleString() : "\u2014" },
    {
      key: "tally_guid", label: "Tally",
      render: (row) => row.tally_guid ? (
        <span className="inline-flex items-center gap-1">
          <span className="w-2 h-2 rounded-full" style={{ background: "var(--success)" }} />
          <span className="text-xs" style={{ color: "var(--text-muted)" }}>Synced</span>
        </span>
      ) : <span className="text-xs" style={{ color: "var(--text-faint)" }}>Not synced</span>,
    },
    { key: "is_active", label: "Status", render: (row) => <Badge variant={row.is_active ? "success" : "default"}>{row.is_active ? "Active" : "Inactive"}</Badge> },
  ];

  return (
    <div>
      <PageHeader title="Godowns / Warehouses" breadcrumbs={[{ label: "Inventory", href: "/inventory" }, { label: "Godowns" }]} />
      <div className="mb-4 flex items-center gap-3">
        <select
          value={typeFilter}
          onChange={(e) => { setTypeFilter(e.target.value); setPage(1); }}
          className="rounded border px-3 py-1.5 text-sm"
          style={{ background: "var(--surface)", borderColor: "var(--border)", color: "var(--text)" }}
        >
          <option value="">All Types</option>
          {GODOWN_TYPES.map((t) => (
            <option key={t.value} value={t.value}>{t.label}</option>
          ))}
        </select>
      </div>
      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}
      <DataTable columns={columns} data={items} loading={loading} emptyMessage="No godowns found" emptyIcon={Warehouse}
        pagination={{ page, pageSize: 25, total, onPageChange: setPage }} />
    </div>
  );
}
