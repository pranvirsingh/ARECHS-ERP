"use client";

import { useEffect, useState, useCallback } from "react";
import { humanize } from "@/lib/utils";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { ScopeToggle } from "@/components/ui/scope-toggle";
import { TallyBadge } from "@/components/ui/tally-badge";
import { Plus, Search, Filter, ClipboardList, Eye } from "lucide-react";

interface DA {
  id: string;
  da_number: string;
  da_date: string;
  dispatch_to_name: string | null;
  status: string;
  total_value: number | null;
  created_at: string;
  has_tally_link?: boolean;
}

const STATUS_BADGE: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  draft: "default",
  pending_approval: "warning",
  factory_approved: "info",
  dispatched: "success",
  invoiced: "success",
  cancelled: "error",
};

const STATUS_OPTIONS = [
  { value: "", label: "All Statuses" },
  { value: "draft", label: "Draft" },
  { value: "pending_approval", label: "Pending Approval" },
  { value: "factory_approved", label: "Factory Approved" },
  { value: "dispatched", label: "Dispatched" },
  { value: "invoiced", label: "Invoiced" },
  { value: "cancelled", label: "Cancelled" },
];

export default function DAListPage() {
  const router = useRouter();
  const { user } = useAuth();
  const [das, setDas] = useState<DA[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [scope, setScope] = useState("team");
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const pageSize = 25;

  const loadDAs = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams();
      params.set("page", String(page));
      params.set("page_size", String(pageSize));
      if (statusFilter) params.set("status", statusFilter);
      if (search) params.set("search", search);
      params.set("scope", scope);

      const resp = await api.get(`/api/operations/dispatch-advice?${params.toString()}`);
      if (resp.ok) {
        const data = await resp.json();
        setDas(data.items || []);
        setTotal(data.total || 0);
      } else {
        setError("Failed to load dispatch advice records");
      }
    } catch {
      setError("Connection error");
    } finally {
      setLoading(false);
    }
  }, [page, statusFilter, search, scope]);

  useEffect(() => {
    loadDAs();
  }, [loadDAs]);

  const columns = [
    {
      key: "da_number",
      label: "DA No.",
      sortable: true,
      render: (row: DA) => (
        <Link
          href={`/operations/dispatch-advice/${row.id}`}
          className="font-medium transition-colors duration-150"
          style={{ color: "var(--accent)" }}
          onMouseEnter={(e) => (e.currentTarget.style.opacity = "0.8")}
          onMouseLeave={(e) => (e.currentTarget.style.opacity = "1")}
        >
          {row.da_number}
        </Link>
      ),
    },
    {
      key: "da_date",
      label: "Date",
      sortable: true,
      render: (row: DA) =>
        row.da_date ? new Date(row.da_date).toLocaleDateString() : "\u2014",
    },
    { key: "dispatch_to_name", label: "Customer", sortable: true },
    {
      key: "tally",
      label: "Tally",
      render: (row: DA) => <TallyBadge linked={row.has_tally_link} />,
    },
    {
      key: "status",
      label: "Status",
      render: (row: DA) => (
        <Badge variant={STATUS_BADGE[row.status] || "default"}>
          {humanize(row.status)}
        </Badge>
      ),
    },
    {
      key: "total_value",
      label: "Total Value",
      className: "text-right",
      sortable: true,
      render: (row: DA) =>
        row.total_value != null ? Number(row.total_value).toLocaleString() : "\u2014",
    },
    {
      key: "_actions",
      label: "Actions",
      render: (row: DA) => (
        <Link
          href={`/operations/dispatch-advice/${row.id}`}
          className="inline-flex items-center gap-1.5 transition-colors duration-150"
          style={{ color: "var(--text-muted)" }}
          onMouseEnter={(e) => (e.currentTarget.style.color = "var(--accent)")}
          onMouseLeave={(e) => (e.currentTarget.style.color = "var(--text-muted)")}
        >
          <Eye size={14} />
          View
        </Link>
      ),
    },
  ];

  const inputStyle: React.CSSProperties = {
    background: "var(--bg-card)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Dispatch Advice"
        subtitle="Manage dispatch advice records and workflow."
        breadcrumbs={[
          { label: "Operations", href: "/operations" },
          { label: "Dispatch Advice" },
        ]}
        actions={
          <Link
            href="/operations/dispatch-advice/new"
            className="inline-flex items-center gap-2 text-white text-sm font-medium px-4 py-2 rounded-lg transition-colors duration-150"
            style={{ background: "var(--accent)" }}
            onMouseEnter={(e) => (e.currentTarget.style.opacity = "0.9")}
            onMouseLeave={(e) => (e.currentTarget.style.opacity = "1")}
          >
            <Plus size={16} />
            New DA
          </Link>
        }
      />

      <div className="flex gap-3 items-center">
        <ScopeToggle value={scope} onChange={(s) => { setScope(s); setPage(1); }} showAll={user?.is_superadmin} />
        <div className="relative flex-1">
          <Search
            size={16}
            className="absolute left-3 top-1/2 -translate-y-1/2"
            style={{ color: "var(--text-faint)" }}
          />
          <input
            type="text"
            placeholder="Search by DA number..."
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            className="w-full rounded-lg border pl-10 pr-3 py-2 text-sm outline-none transition-colors duration-150"
            style={inputStyle}
          />
        </div>
        <div className="relative">
          <Filter
            size={16}
            className="absolute left-3 top-1/2 -translate-y-1/2"
            style={{ color: "var(--text-faint)" }}
          />
          <select
            value={statusFilter}
            onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
            className="rounded-lg border pl-10 pr-8 py-2 text-sm outline-none appearance-none transition-colors duration-150"
            style={inputStyle}
          >
            {STATUS_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>{opt.label}</option>
            ))}
          </select>
        </div>
      </div>

      {error && (
        <p className="text-sm" style={{ color: "var(--error)" }}>{error}</p>
      )}

      <DataTable
        columns={columns}
        data={das}
        loading={loading}
        emptyMessage="No dispatch advice records found"
        emptyIcon={ClipboardList}
        onRowClick={(row) => router.push(`/operations/dispatch-advice/${(row as unknown as DA).id}`)}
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
