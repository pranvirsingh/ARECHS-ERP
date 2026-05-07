"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { humanize } from "@/lib/utils";
import { PackageOpen, Plus } from "lucide-react";
import Link from "next/link";

interface InwardReceipt {
  id: string;
  receipt_number: string;
  receipt_date: string;
  supplier_name: string | null;
  item_name: string;
  quantity: number;
  uom: string | null;
  godown_name: string | null;
  po_reference: string | null;
  quality_status: string | null;
  status: string;
  created_at: string;
}

const STATUS_MAP: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  pending: "warning", inspected: "info", accepted: "success", rejected: "error", partial: "warning",
};

export default function InwardReceiptsPage() {
  const [items, setItems] = useState<InwardReceipt[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams({ page: String(page), page_size: "25" });
    if (statusFilter) params.set("status", statusFilter);
    api.get(`/api/inventory/inward?${params.toString()}`)
      .then(async (resp) => { if (resp.ok) { const d = await resp.json(); setItems(d.items); setTotal(d.total); } else setError("Failed to load inward receipts"); })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, [page, statusFilter]);

  const columns: Column[] = [
    { key: "receipt_number", label: "Receipt No.", sortable: true },
    { key: "receipt_date", label: "Date", sortable: true, render: (row) => new Date(row.receipt_date).toLocaleDateString() },
    { key: "supplier_name", label: "Supplier", render: (row) => row.supplier_name || "\u2014" },
    { key: "item_name", label: "Item", sortable: true },
    { key: "quantity", label: "Quantity", className: "text-right", render: (row) => <span className="font-mono">{Number(row.quantity).toLocaleString()} {row.uom || ""}</span> },
    { key: "godown_name", label: "Godown", render: (row) => row.godown_name || "\u2014" },
    { key: "po_reference", label: "PO Ref", render: (row) => row.po_reference || "\u2014" },
    { key: "quality_status", label: "QC", render: (row) => row.quality_status ? <Badge variant={row.quality_status === "approved" ? "success" : row.quality_status === "rejected" ? "error" : "warning"}>{humanize(row.quality_status)}</Badge> : "\u2014" },
    { key: "status", label: "Status", render: (row) => <Badge variant={STATUS_MAP[row.status] || "default"}>{humanize(row.status)}</Badge> },
  ];

  return (
    <div>
      <PageHeader title="Inward Receipts" breadcrumbs={[{ label: "Inventory", href: "/inventory" }, { label: "Inward Receipts" }]}
        actions={
          <Link href="/inventory/inward/new" className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium" style={{ background: "var(--accent)", color: "#ffffff" }}>
            <Plus size={16} /> New Receipt
          </Link>
        }
      />
      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <div className="flex gap-3 mb-4">
        <select value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
          className="px-3 py-2 rounded-lg text-sm outline-none" style={{ background: "var(--bg-card)", border: "1px solid var(--border-primary)", color: "var(--text-primary)" }}>
          <option value="">All Statuses</option>
          <option value="pending">Pending</option>
          <option value="inspected">Inspected</option>
          <option value="accepted">Accepted</option>
          <option value="rejected">Rejected</option>
        </select>
      </div>

      <DataTable columns={columns} data={items} loading={loading} emptyMessage="No inward receipts found" emptyIcon={PackageOpen}
        pagination={{ page, pageSize: 25, total, onPageChange: setPage }} />
    </div>
  );
}
