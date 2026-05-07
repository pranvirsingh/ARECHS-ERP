"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { ScopeToggle } from "@/components/ui/scope-toggle";
import { Plus, Search, Layers } from "lucide-react";

interface Batch {
  id: string;
  batch_no: string;
  product_name: string | null;
  reactor_id: string | null;
  status: string;
  planned_qty: string | null;
  actual_produced: string | null;
  production_date: string | null;
}

interface BatchListResponse {
  items: Batch[];
  total: number;
  page: number;
  page_size: number;
}

const STATUS_BADGE: Record<string, "info" | "warning" | "success" | "default"> = {
  planned: "info",
  in_progress: "warning",
  produced: "success",
  sent_to_qc: "default",
};

const STATUS_OPTIONS = [
  { value: "", label: "All Statuses" },
  { value: "planned", label: "Planned" },
  { value: "in_progress", label: "In Progress" },
  { value: "produced", label: "Produced" },
  { value: "sent_to_qc", label: "Sent to QC" },
];

export default function BatchesListPage() {
  const router = useRouter();
  const { user } = useAuth();
  const [data, setData] = useState<BatchListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [scope, setScope] = useState("team");
  const [page, setPage] = useState(1);
  const pageSize = 25;

  const fetchBatches = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      params.set("page", String(page));
      params.set("page_size", String(pageSize));
      if (statusFilter) params.set("status", statusFilter);
      params.set("scope", scope);
      const res = await api.get(`/api/production/batches?${params.toString()}`);
      const json = await res.json();
      setData(json);
    } catch {
      // handle silently
    } finally {
      setLoading(false);
    }
  }, [page, statusFilter, scope]);

  useEffect(() => {
    fetchBatches();
  }, [fetchBatches]);

  const filteredItems = data?.items?.filter((b) => {
    if (!search) return true;
    return b.batch_no.toLowerCase().includes(search.toLowerCase());
  }) || [];

  const columns = [
    {
      key: "batch_no",
      label: "Batch No.",
      sortable: true,
      render: (row: Record<string, unknown>) => (
        <span className="font-medium" style={{ color: "var(--accent)" }}>
          {row.batch_no as string}
        </span>
      ),
    },
    { key: "product_name", label: "Product", sortable: true },
    {
      key: "status",
      label: "Status",
      render: (row: Record<string, unknown>) => (
        <Badge variant={STATUS_BADGE[row.status as string] || "default"}>
          {(row.status as string).replace(/_/g, " ")}
        </Badge>
      ),
    },
    { key: "planned_qty", label: "Planned Qty", sortable: true },
    { key: "actual_produced", label: "Actual Produced", sortable: true },
    { key: "production_date", label: "Date", sortable: true },
  ];

  return (
    <div>
      <PageHeader
        title="Batches"
        subtitle="View and manage production batches."
        breadcrumbs={[
          { label: "Production", href: "/production" },
          { label: "Batches" },
        ]}
        actions={
          <Link
            href="/production/batches/new"
            className="inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium text-white transition-colors duration-150"
            style={{ background: "var(--accent)" }}
            onMouseEnter={(e) => (e.currentTarget.style.opacity = "0.9")}
            onMouseLeave={(e) => (e.currentTarget.style.opacity = "1")}
          >
            <Plus size={16} />
            New Batch
          </Link>
        }
      />

      <div className="flex items-center gap-3 mb-4">
        <ScopeToggle value={scope} onChange={(s) => { setScope(s); setPage(1); }} showAll={user?.is_superadmin} />
        <div className="relative">
          <Search
            size={16}
            className="absolute left-3 top-1/2 -translate-y-1/2"
            style={{ color: "var(--text-faint)" }}
          />
          <input
            type="text"
            placeholder="Search by batch number..."
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            className="w-64 rounded-lg border pl-9 pr-3 py-2 text-sm outline-none transition-colors duration-150"
            style={{
              background: "var(--bg-card)",
              borderColor: "var(--border-primary)",
              color: "var(--text-primary)",
            }}
            onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
            onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-lg border px-3 py-2 text-sm outline-none transition-colors duration-150"
          style={{
            background: "var(--bg-card)",
            borderColor: "var(--border-primary)",
            color: "var(--text-primary)",
          }}
          onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
          onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
        >
          {STATUS_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
      </div>

      <DataTable
        columns={columns}
        data={filteredItems}
        loading={loading}
        emptyMessage="No batches found"
        emptyIcon={Layers}
        onRowClick={(row) => router.push(`/production/batches/${row.id}`)}
        pagination={{
          page,
          pageSize,
          total: data?.total || 0,
          onPageChange: setPage,
        }}
      />
    </div>
  );
}
