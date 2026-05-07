"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageHeader } from "@/components/ui/page-header";
import { Badge } from "@/components/ui/badge";
import { DataTable } from "@/components/ui/data-table";
import { ScopeToggle } from "@/components/ui/scope-toggle";
import { showToast } from "@/components/ui/toast";
import { humanize } from "@/lib/utils";
import { Plus, ClipboardList } from "lucide-react";

interface Indent {
  id: string;
  indent_no: string;
  indent_date: string | null;
  department_name: string | null;
  priority: string;
  status: string;
  total_req_qty: string | null;
  indenter_name: string | null;
  created_at: string | null;
}

const STATUSES = ["all", "draft", "submitted", "pending_approval", "approved", "converted_to_po", "rejected"];

const STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  draft: "default",
  submitted: "info",
  pending_approval: "warning",
  approved: "success",
  rejected: "error",
  converted_to_po: "success",
};

const PRIORITY_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  low: "default",
  normal: "info",
  high: "warning",
  urgent: "error",
};

export default function IndentsListPage() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const initialStatus = searchParams.get("status") || "all";

  const { user } = useAuth();
  const [indents, setIndents] = useState<Indent[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState(initialStatus);
  const [scope, setScope] = useState("team");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      setLoading(true);
      try {
        const params = new URLSearchParams({ page: String(page), page_size: "25" });
        if (status !== "all") params.set("status", status);
        params.set("scope", scope);
        const resp = await api.get(`/api/procurement/indents?${params}`);
        if (resp.ok) {
          const data = await resp.json();
          setIndents(data.items || []);
          setTotal(data.total || 0);
        }
      } catch {
        showToast("Failed to load indents", "error");
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [page, status, scope]);

  const columns = [
    {
      key: "indent_no",
      label: "Indent No.",
      sortable: true,
      render: (row: Record<string, unknown>) => (
        <Link href={`/procurement/indents/${row.id}`} className="transition-colors hover:underline" style={{ color: "var(--accent)" }}>
          {row.indent_no as string}
        </Link>
      ),
    },
    {
      key: "indent_date",
      label: "Date",
      sortable: true,
      render: (row: Record<string, unknown>) => (row.indent_date as string) || (row.created_at as string)?.slice(0, 10) || "\u2014",
    },
    { key: "department_name", label: "Department", sortable: true },
    { key: "indenter_name", label: "Indenter" },
    {
      key: "priority",
      label: "Priority",
      sortable: true,
      render: (row: Record<string, unknown>) => (
        <Badge variant={PRIORITY_VARIANT[row.priority as string] || "default"}>
          {humanize(row.priority as string)}
        </Badge>
      ),
    },
    {
      key: "status",
      label: "Status",
      sortable: true,
      render: (row: Record<string, unknown>) => (
        <Badge variant={STATUS_VARIANT[row.status as string] || "default"}>
          {humanize(row.status as string)}
        </Badge>
      ),
    },
    { key: "total_req_qty", label: "Total Qty", sortable: true },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Indents"
        subtitle="Material indent requests across departments."
        breadcrumbs={[
          { label: "Procurement", href: "/procurement" },
          { label: "Indents" },
        ]}
        actions={
          <Link
            href="/procurement/indents/new"
            className="flex items-center gap-1.5 px-3 py-2 text-sm font-medium rounded-lg transition-colors"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Plus size={14} /> New Indent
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
        data={indents}
        loading={loading}
        emptyMessage="No indents found"
        emptyIcon={ClipboardList}
        onRowClick={(row) => router.push(`/procurement/indents/${row.id}`)}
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
