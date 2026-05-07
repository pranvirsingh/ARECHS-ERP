"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { ClipboardCheck } from "lucide-react";

interface RawMaterialSpec {
  id: string;
  spec_name: string;
  material_name: string;
  supplier_name: string | null;
  version: number;
  is_active: boolean;
  parameter_count: number;
  created_at: string;
  updated_at: string | null;
}

export default function RawMaterialSpecsPage() {
  const [items, setItems] = useState<RawMaterialSpec[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams({ page: String(page), page_size: "25" });
    if (search) params.set("search", search);
    api.get(`/api/quality/raw-material-specs?${params.toString()}`)
      .then(async (resp) => { if (resp.ok) { const d = await resp.json(); setItems(d.items); setTotal(d.total); } else setError("Failed to load raw material specs"); })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, [page, search]);

  const columns: Column[] = [
    { key: "spec_name", label: "Specification Name", sortable: true },
    { key: "material_name", label: "Material", sortable: true },
    { key: "supplier_name", label: "Supplier", render: (row) => row.supplier_name || "\u2014" },
    { key: "version", label: "Version", render: (row) => `v${row.version}` },
    { key: "parameter_count", label: "Parameters", render: (row) => <Badge variant="outline">{row.parameter_count}</Badge> },
    { key: "is_active", label: "Status", render: (row) => <Badge variant={row.is_active ? "success" : "default"}>{row.is_active ? "Active" : "Inactive"}</Badge> },
    { key: "created_at", label: "Created", render: (row) => new Date(row.created_at).toLocaleDateString() },
  ];

  return (
    <div>
      <PageHeader title="Raw Material Specifications" subtitle="Incoming raw material quality specifications"
        breadcrumbs={[{ label: "Quality", href: "/quality" }, { label: "Raw Material Specs" }]} />
      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <div className="flex gap-3 mb-4">
        <input type="text" placeholder="Search materials..." value={search}
          onChange={(e) => { setSearch(e.target.value); setPage(1); }}
          className="flex-1 max-w-md px-3 py-2 rounded-lg text-sm outline-none"
          style={{ background: "var(--bg-card)", border: "1px solid var(--border-primary)", color: "var(--text-primary)" }} />
      </div>

      <DataTable columns={columns} data={items} loading={loading} emptyMessage="No raw material specifications found" emptyIcon={ClipboardCheck}
        pagination={{ page, pageSize: 25, total, onPageChange: setPage }} />
    </div>
  );
}
