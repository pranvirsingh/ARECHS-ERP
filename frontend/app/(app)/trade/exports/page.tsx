"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Upload, Plus } from "lucide-react";
import Link from "next/link";

interface ExportShipment {
  id: string;
  export_number: string;
  export_date: string;
  buyer_name: string;
  buyer_country: string | null;
  product_description: string;
  quantity: number;
  value: number;
  currency: string;
  status: string;
  shipping_bill_number: string | null;
  created_at: string;
}

const STATUS_MAP: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  draft: "default",
  in_progress: "info",
  shipped: "info",
  completed: "success",
  cancelled: "error",
};

export default function ExportShipmentListPage() {
  const router = useRouter();
  const [items, setItems] = useState<ExportShipment[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams({ page: String(page), page_size: "25" });
    if (statusFilter) params.set("status", statusFilter);

    api
      .get(`/api/trade/exports?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) {
          const data = await resp.json();
          setItems(data.items);
          setTotal(data.total);
        } else setError("Failed to load export shipments");
      })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, [page, statusFilter]);

  const columns: Column[] = [
    {
      key: "export_number",
      label: "Export No.",
      sortable: true,
      render: (row) => (
        <Link href={`/trade/exports/${row.id}`} className="font-medium hover:underline" style={{ color: "var(--accent)" }}>
          {row.export_number}
        </Link>
      ),
    },
    { key: "export_date", label: "Date", sortable: true, render: (row) => new Date(row.export_date).toLocaleDateString() },
    { key: "buyer_name", label: "Buyer", sortable: true },
    { key: "buyer_country", label: "Country", render: (row) => row.buyer_country || "\u2014" },
    { key: "product_description", label: "Product", className: "max-w-[200px] truncate" },
    { key: "value", label: "Value", render: (row) => `${row.currency} ${Number(row.value).toLocaleString()}` },
    { key: "shipping_bill_number", label: "Shipping Bill", render: (row) => row.shipping_bill_number || "\u2014" },
    { key: "status", label: "Status", render: (row) => <Badge variant={STATUS_MAP[row.status] || "default"}>{row.status?.replace(/_/g, " ")}</Badge> },
  ];

  return (
    <div>
      <PageHeader
        title="Export Shipments"
        breadcrumbs={[{ label: "Trade", href: "/trade" }, { label: "Exports" }]}
        actions={
          <Link href="/trade/exports/new" className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium" style={{ background: "var(--accent)", color: "#ffffff" }}>
            <Plus size={16} /> New Export
          </Link>
        }
      />

      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <div className="flex gap-3 mb-4">
        <select value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
          className="px-3 py-2 rounded-lg text-sm outline-none" style={{ background: "var(--bg-card)", border: "1px solid var(--border-primary)", color: "var(--text-primary)" }}>
          <option value="">All Statuses</option>
          <option value="draft">Draft</option>
          <option value="in_progress">In Progress</option>
          <option value="shipped">Shipped</option>
          <option value="completed">Completed</option>
          <option value="cancelled">Cancelled</option>
        </select>
      </div>

      <DataTable
        columns={columns}
        data={items}
        loading={loading}
        emptyMessage="No export shipments found"
        emptyIcon={Upload}
        onRowClick={(row) => router.push(`/trade/exports/${row.id}`)}
        pagination={{ page, pageSize: 25, total, onPageChange: setPage }}
      />
    </div>
  );
}
