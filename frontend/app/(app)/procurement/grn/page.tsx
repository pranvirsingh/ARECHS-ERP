"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Badge } from "@/components/ui/badge";
import { DataTable } from "@/components/ui/data-table";
import { showToast } from "@/components/ui/toast";
import { Plus, Package } from "lucide-react";

interface GRN {
  id: string;
  grn_number: string;
  purchase_order_id: string;
  receipt_date: string;
  inspection_status: string;
  quantity: string;
  transporter_name: string | null;
  vehicle_no: string | null;
  invoice_number: string | null;
  stores_person: string | null;
  material_category: string | null;
}

const INSPECTION_STATUSES = ["all", "pending", "inspected", "accepted", "rejected"];

const STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  pending: "warning",
  inspected: "info",
  accepted: "success",
  rejected: "error",
};

export default function GRNListPage() {
  const router = useRouter();
  const [grns, setGrns] = useState<GRN[]>([]);
  const [filter, setFilter] = useState("all");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      setLoading(true);
      try {
        const resp = await api.get("/api/procurement/grn");
        if (resp.ok) {
          setGrns(unwrapList<GRN>(await resp.json()));
        }
      } catch {
        showToast("Failed to load GRNs", "error");
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  const filtered = filter === "all" ? grns : grns.filter((g) => g.inspection_status === filter);

  const columns = [
    {
      key: "grn_number",
      label: "GRN No.",
      sortable: true,
      render: (row: Record<string, unknown>) => (
        <Link href={`/procurement/grn/${row.id}`} className="transition-colors hover:underline" style={{ color: "var(--accent)" }}>
          {row.grn_number as string}
        </Link>
      ),
    },
    { key: "receipt_date", label: "Date", sortable: true },
    { key: "invoice_number", label: "Invoice No." },
    { key: "transporter_name", label: "Transporter" },
    { key: "quantity", label: "Received Qty", sortable: true },
    {
      key: "inspection_status",
      label: "Status",
      render: (row: Record<string, unknown>) => (
        <Badge variant={STATUS_VARIANT[row.inspection_status as string] || "default"}>
          {row.inspection_status as string}
        </Badge>
      ),
    },
    { key: "stores_person", label: "Stores Person" },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Goods Receipt Notes"
        subtitle="Track material receipts against purchase orders."
        breadcrumbs={[
          { label: "Procurement", href: "/procurement" },
          { label: "GRN" },
        ]}
        actions={
          <Link
            href="/procurement/grn/new"
            className="flex items-center gap-1.5 px-3 py-2 text-sm font-medium rounded-lg transition-colors"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Plus size={14} /> New GRN
          </Link>
        }
      />

      {/* Filters */}
      <div className="flex items-center gap-2">
        {INSPECTION_STATUSES.map((s) => (
          <button
            key={s}
            onClick={() => setFilter(s)}
            className="px-3 py-1.5 text-sm rounded-lg border transition-colors"
            style={{
              background: filter === s ? "var(--accent)" : "var(--bg-elevated)",
              color: filter === s ? "#fff" : "var(--text-muted)",
              borderColor: filter === s ? "var(--accent)" : "var(--border-primary)",
            }}
          >
            {s === "all" ? "All" : s}
          </button>
        ))}
      </div>

      <DataTable
        columns={columns}
        data={filtered}
        loading={loading}
        emptyMessage="No GRNs found"
        emptyIcon={Package}
        onRowClick={(row) => router.push(`/procurement/grn/${row.id}`)}
      />
    </div>
  );
}
