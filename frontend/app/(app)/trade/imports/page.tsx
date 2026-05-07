"use client";

import { useEffect, useState } from "react";
import { humanize } from "@/lib/utils";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Download, Plus } from "lucide-react";
import Link from "next/link";

interface ImportShipment {
  id: string;
  po_number: string;
  po_date: string;
  vendor_name: string;
  product_description: string;
  quantity: number;
  quantity_unit: string | null;
  value: number;
  currency: string;
  status: string;
  current_step: number;
  created_at: string;
}

const STATUS_MAP: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  draft: "default",
  in_progress: "info",
  completed: "success",
  cancelled: "error",
};

export default function ImportShipmentListPage() {
  const router = useRouter();
  const [items, setItems] = useState<ImportShipment[]>([]);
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
      .get(`/api/trade/imports?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) {
          const data = await resp.json();
          setItems(data.items);
          setTotal(data.total);
        } else setError("Failed to load import shipments");
      })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, [page, statusFilter]);

  const columns: Column[] = [
    {
      key: "po_number",
      label: "PO Number",
      sortable: true,
      render: (row) => (
        <Link
          href={`/trade/imports/${row.id}`}
          className="font-medium hover:underline"
          style={{ color: "var(--accent)" }}
        >
          {row.po_number}
        </Link>
      ),
    },
    {
      key: "po_date",
      label: "Date",
      sortable: true,
      render: (row) => new Date(row.po_date).toLocaleDateString(),
    },
    { key: "vendor_name", label: "Vendor", sortable: true },
    {
      key: "product_description",
      label: "Product",
      className: "max-w-[200px] truncate",
    },
    {
      key: "value",
      label: "Value",
      render: (row) => `${row.currency} ${Number(row.value).toLocaleString()}`,
    },
    {
      key: "current_step",
      label: "Step",
      render: (row) => (
        <span style={{ color: "var(--text-muted)" }}>{row.current_step}/16</span>
      ),
    },
    {
      key: "status",
      label: "Status",
      render: (row) => (
        <Badge variant={STATUS_MAP[row.status] || "default"}>
          {row.status?.replace(/_/g, " ")}
        </Badge>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Import Shipments"
        breadcrumbs={[
          { label: "Trade", href: "/trade" },
          { label: "Imports" },
        ]}
        actions={
          <Link
            href="/trade/imports/new"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors duration-150"
            style={{ background: "var(--accent)", color: "#ffffff" }}
          >
            <Plus size={16} />
            New Import
          </Link>
        }
      />

      {error && (
        <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>
          {error}
        </p>
      )}

      <div className="flex gap-3 mb-4">
        <select
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          className="px-3 py-2 rounded-lg text-sm outline-none"
          style={{
            background: "var(--bg-card)",
            border: "1px solid var(--border-primary)",
            color: "var(--text-primary)",
          }}
        >
          <option value="">All Statuses</option>
          <option value="draft">Draft</option>
          <option value="in_progress">In Progress</option>
          <option value="completed">Completed</option>
          <option value="cancelled">Cancelled</option>
        </select>
      </div>

      <DataTable
        columns={columns}
        data={items}
        loading={loading}
        emptyMessage="No import shipments found"
        emptyIcon={Download}
        onRowClick={(row) => router.push(`/trade/imports/${row.id}`)}
        pagination={{
          page,
          pageSize: 25,
          total,
          onPageChange: setPage,
        }}
      />
    </div>
  );
}
