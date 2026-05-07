"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { ClipboardCheck, Plus } from "lucide-react";
import Link from "next/link";

interface Specification {
  id: string;
  spec_name: string;
  spec_type: string;
  product_name: string | null;
  version: number;
  is_active: boolean;
  created_at: string;
}

const SPEC_TYPE_MAP: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  product: "info", factory: "success", marketing: "default", raw_material: "warning",
};

export default function SpecificationListPage() {
  const [items, setItems] = useState<Specification[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [typeFilter, setTypeFilter] = useState("");

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams({ page: String(page), page_size: "25" });
    if (typeFilter) params.set("spec_type", typeFilter);
    api.get(`/api/quality/specifications?${params.toString()}`)
      .then(async (resp) => { if (resp.ok) { const d = await resp.json(); setItems(d.items); setTotal(d.total); } else setError("Failed to load specifications"); })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, [page, typeFilter]);

  const columns: Column[] = [
    { key: "spec_name", label: "Specification Name", sortable: true },
    { key: "spec_type", label: "Type", render: (row) => <Badge variant={SPEC_TYPE_MAP[row.spec_type] || "default"}>{row.spec_type?.replace(/_/g, " ")}</Badge> },
    { key: "product_name", label: "Product", render: (row) => row.product_name || "\u2014" },
    { key: "version", label: "Version", render: (row) => `v${row.version}` },
    { key: "is_active", label: "Active", render: (row) => <Badge variant={row.is_active ? "success" : "default"}>{row.is_active ? "Active" : "Inactive"}</Badge> },
    { key: "created_at", label: "Created", render: (row) => new Date(row.created_at).toLocaleDateString() },
  ];

  return (
    <div>
      <PageHeader title="Specifications" breadcrumbs={[{ label: "Quality", href: "/quality" }, { label: "Specifications" }]}
        actions={
          <Link href="/quality/specifications/new" className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium" style={{ background: "var(--accent)", color: "#ffffff" }}>
            <Plus size={16} /> New Specification
          </Link>
        }
      />
      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <div className="flex gap-3 mb-4">
        <select value={typeFilter} onChange={(e) => { setTypeFilter(e.target.value); setPage(1); }}
          className="px-3 py-2 rounded-lg text-sm outline-none" style={{ background: "var(--bg-card)", border: "1px solid var(--border-primary)", color: "var(--text-primary)" }}>
          <option value="">All Types</option>
          <option value="product">Product</option>
          <option value="factory">Factory</option>
          <option value="marketing">Marketing</option>
          <option value="raw_material">Raw Material</option>
        </select>
      </div>

      <DataTable columns={columns} data={items} loading={loading} emptyMessage="No specifications found" emptyIcon={ClipboardCheck}
        pagination={{ page, pageSize: 25, total, onPageChange: setPage }} />
    </div>
  );
}
