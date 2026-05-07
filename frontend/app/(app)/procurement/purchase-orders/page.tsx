"use client";

import { useEffect, useState } from "react";
import { humanize } from "@/lib/utils";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageHeader } from "@/components/ui/page-header";
import { Badge } from "@/components/ui/badge";
import { DataTable } from "@/components/ui/data-table";
import { ScopeToggle } from "@/components/ui/scope-toggle";
import { showToast } from "@/components/ui/toast";
import { Plus, ShoppingCart } from "lucide-react";

interface PO {
  id: string;
  po_number: string;
  po_date: string;
  vendor_id: string;
  total_amount: string | null;
  status: string;
  department: string | null;
  category: string | null;
  doer_name: string | null;
}

const STATUSES = ["all", "draft", "submitted", "pending_approval", "approved", "partially_received", "completed"];

const STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  draft: "default",
  submitted: "info",
  pending_approval: "warning",
  approved: "success",
  partially_received: "warning",
  completed: "success",
  cancelled: "error",
};

export default function PurchaseOrdersListPage() {
  const router = useRouter();
  const { user } = useAuth();
  const [pos, setPOs] = useState<PO[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState("all");
  const [scope, setScope] = useState("team");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      setLoading(true);
      try {
        const params = new URLSearchParams({ page: String(page), page_size: "25" });
        if (status !== "all") params.set("status", status);
        params.set("scope", scope);
        const resp = await api.get(`/api/procurement/purchase-orders?${params}`);
        if (resp.ok) {
          const data = await resp.json();
          setPOs(data.items || []);
          setTotal(data.total || 0);
        }
      } catch {
        showToast("Failed to load purchase orders", "error");
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [page, status, scope]);

  const columns = [
    {
      key: "po_number",
      label: "PO No.",
      sortable: true,
      render: (row: Record<string, unknown>) => (
        <Link href={`/procurement/purchase-orders/${row.id}`} className="transition-colors hover:underline" style={{ color: "var(--accent)" }}>
          {row.po_number as string}
        </Link>
      ),
    },
    { key: "po_date", label: "Date", sortable: true },
    { key: "department", label: "Department", sortable: true },
    { key: "category", label: "Category" },
    {
      key: "total_amount",
      label: "Total Amount",
      sortable: true,
      render: (row: Record<string, unknown>) =>
        row.total_amount ? `INR ${Number(row.total_amount).toLocaleString()}` : "\u2014",
    },
    {
      key: "status",
      label: "Status",
      sortable: true,
      render: (row: Record<string, unknown>) => (
        <Badge variant={STATUS_VARIANT[row.status as string] || "default"}>
          {(row.status as string).replace(/_/g, " ")}
        </Badge>
      ),
    },
    { key: "doer_name", label: "Doer" },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Purchase Orders"
        subtitle="Manage purchase orders for approved indents."
        breadcrumbs={[
          { label: "Procurement", href: "/procurement" },
          { label: "Purchase Orders" },
        ]}
        actions={
          <Link
            href="/procurement/purchase-orders/new"
            className="flex items-center gap-1.5 px-3 py-2 text-sm font-medium rounded-lg transition-colors"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Plus size={14} /> New PO
          </Link>
        }
      />

      {/* Scope + Status Filters */}
      <div className="flex items-center gap-3 flex-wrap">
        <ScopeToggle value={scope} onChange={(s) => { setScope(s); setPage(1); }} showAll={user?.is_superadmin} />
        {STATUSES.map((s) => (
          <button
            key={s}
            onClick={() => { setStatus(s); setPage(1); }}
            className="px-3 py-1.5 text-sm rounded-lg border transition-colors"
            style={{
              background: status === s ? "var(--accent)" : "var(--bg-elevated)",
              color: status === s ? "#fff" : "var(--text-muted)",
              borderColor: status === s ? "var(--accent)" : "var(--border-primary)",
            }}
          >
            {s === "all" ? "All" : s.replace(/_/g, " ")}
          </button>
        ))}
      </div>

      <DataTable
        columns={columns}
        data={pos}
        loading={loading}
        emptyMessage="No purchase orders found"
        emptyIcon={ShoppingCart}
        onRowClick={(row) => router.push(`/procurement/purchase-orders/${row.id}`)}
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
