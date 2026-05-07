"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Truck } from "lucide-react";

interface DispatchedDA {
  id: string;
  da_number: string;
  dispatch_to_name: string | null;
  dispatched_at: string | null;
  dispatch_date: string | null;
  da_date: string;
  status: string;
  delivery_status: string | null;
  total_value: number | null;
}

const DELIVERY_BADGE: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  in_transit: "info",
  delivered: "success",
  delayed: "warning",
  partially_delivered: "warning",
  returned: "error",
};

const inputCls = "rounded-lg border px-3 py-2 text-sm outline-none transition-colors duration-150";
const inputStyle: React.CSSProperties = {
  background: "var(--bg-card)",
  borderColor: "var(--border-primary)",
  color: "var(--text-primary)",
};

function daysSince(dateStr: string | null): number {
  if (!dateStr) return 0;
  const then = new Date(dateStr);
  const now = new Date();
  return Math.floor((now.getTime() - then.getTime()) / (1000 * 60 * 60 * 24));
}

export default function DispatchedListPage() {
  const router = useRouter();
  const [das, setDas] = useState<DispatchedDA[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const pageSize = 25;

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams();
      params.set("status", "dispatched");
      params.set("page", String(page));
      params.set("page_size", String(pageSize));
      if (dateFrom) params.set("date_from", dateFrom);
      if (dateTo) params.set("date_to", dateTo);

      const resp = await api.get(`/api/operations/dispatch-advice?${params.toString()}`);
      if (resp.ok) {
        const data = await resp.json();
        setDas(data.items || []);
        setTotal(data.total || 0);
      } else {
        setError("Failed to load dispatched records");
      }
    } catch {
      setError("Connection error");
    } finally {
      setLoading(false);
    }
  }, [page, dateFrom, dateTo]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const columns = [
    {
      key: "da_number",
      label: "DA No.",
      sortable: true,
      render: (row: DispatchedDA) => (
        <Link
          href={`/operations/dispatch-advice/${row.id}`}
          className="font-medium transition-colors duration-150"
          style={{ color: "var(--accent)" }}
        >
          {row.da_number}
        </Link>
      ),
    },
    { key: "dispatch_to_name", label: "Customer", sortable: true },
    {
      key: "dispatch_date",
      label: "Dispatch Date",
      sortable: true,
      render: (row: DispatchedDA) => {
        const d = row.dispatched_at || row.dispatch_date || row.da_date;
        return d ? new Date(d).toLocaleDateString() : "\u2014";
      },
    },
    {
      key: "_days_since",
      label: "Days Since",
      render: (row: DispatchedDA) => {
        const d = row.dispatched_at || row.dispatch_date || row.da_date;
        const days = daysSince(d);
        return (
          <span
            style={{
              color: days > 7 ? "var(--warning)" : "var(--text-primary)",
              fontWeight: days > 7 ? 600 : 400,
            }}
          >
            {days}d
          </span>
        );
      },
    },
    {
      key: "delivery_status",
      label: "Delivery Status",
      render: (row: DispatchedDA) => {
        const status = row.delivery_status || "in_transit";
        return (
          <Badge variant={DELIVERY_BADGE[status] || "default"}>
            {status.replace(/_/g, " ")}
          </Badge>
        );
      },
    },
    {
      key: "total_value",
      label: "Total Value",
      className: "text-right",
      sortable: true,
      render: (row: DispatchedDA) =>
        row.total_value != null ? Number(row.total_value).toLocaleString() : "\u2014",
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Dispatched"
        subtitle="All dispatched shipments with delivery tracking."
        breadcrumbs={[
          { label: "Operations", href: "/operations" },
          { label: "Dispatched" },
        ]}
      />

      <div className="flex gap-3 items-end flex-wrap">
        <div>
          <label
            className="block text-xs font-medium uppercase tracking-wider mb-1"
            style={{ color: "var(--text-muted)" }}
          >
            From Date
          </label>
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => { setDateFrom(e.target.value); setPage(1); }}
            className={inputCls}
            style={inputStyle}
          />
        </div>
        <div>
          <label
            className="block text-xs font-medium uppercase tracking-wider mb-1"
            style={{ color: "var(--text-muted)" }}
          >
            To Date
          </label>
          <input
            type="date"
            value={dateTo}
            onChange={(e) => { setDateTo(e.target.value); setPage(1); }}
            className={inputCls}
            style={inputStyle}
          />
        </div>
        {(dateFrom || dateTo) && (
          <button
            onClick={() => { setDateFrom(""); setDateTo(""); setPage(1); }}
            className="text-sm px-3 py-2 rounded-lg transition-colors duration-150"
            style={{ color: "var(--text-muted)" }}
          >
            Clear filters
          </button>
        )}
      </div>

      {error && <p className="text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <DataTable
        columns={columns}
        data={das}
        loading={loading}
        emptyMessage="No dispatched records found"
        emptyIcon={Truck}
        onRowClick={(row) => router.push(`/operations/dispatch-advice/${(row as unknown as DispatchedDA).id}`)}
        pagination={{
          page,
          pageSize,
          total,
          onPageChange: setPage,
        }}
      />
    </div>
  );
}
