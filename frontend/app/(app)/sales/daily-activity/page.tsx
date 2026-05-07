"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api, unwrapList } from "@/lib/api";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { ScopeToggle } from "@/components/ui/scope-toggle";
import { Activity, Plus } from "lucide-react";

interface DailyReport {
  id: string;
  salesperson_name: string;
  report_date: string;
  total_calls: number;
  total_visits: number;
  total_orders: number;
  total_collections: number;
  summary: string | null;
  submitted_at: string;
}

export default function DailyActivityPage() {
  const { user } = useAuth();
  const [reports, setReports] = useState<DailyReport[]>([]);
  const [loading, setLoading] = useState(true);
  const [dateFilter, setDateFilter] = useState("");
  const [scope, setScope] = useState("team");
  const [page, setPage] = useState(1);
  const pageSize = 25;

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams();
    if (dateFilter) params.set("date", dateFilter);
    params.set("scope", scope);
    api
      .get(`/api/sales/daily-activity?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) setReports(unwrapList<DailyReport>(await resp.json()));
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [dateFilter, scope]);

  const columns: Column[] = [
    { key: "salesperson_name", label: "Salesperson", sortable: true },
    {
      key: "report_date",
      label: "Date",
      sortable: true,
      render: (row: DailyReport) => new Date(row.report_date).toLocaleDateString(),
    },
    { key: "total_calls", label: "Calls", sortable: true },
    { key: "total_visits", label: "Visits", sortable: true },
    { key: "total_orders", label: "Orders", sortable: true },
    {
      key: "total_collections",
      label: "Collections",
      sortable: true,
      render: (row: DailyReport) =>
        row.total_collections > 0
          ? row.total_collections.toLocaleString("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 })
          : "\u2014",
    },
    {
      key: "summary",
      label: "Summary",
      render: (row: DailyReport) =>
        row.summary ? (
          <span className="text-xs truncate block max-w-[200px]" style={{ color: "var(--text-muted)" }}>
            {row.summary}
          </span>
        ) : null,
    },
  ];

  const paged = reports.slice((page - 1) * pageSize, page * pageSize);

  return (
    <div>
      <PageHeader
        title="Daily Activity Reports"
        breadcrumbs={[{ label: "Sales", href: "/sales" }, { label: "Daily Activity" }]}
        actions={
          <Link
            href="/sales/daily-activity/new"
            className="inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium text-white transition-colors duration-150"
            style={{ background: "var(--accent)" }}
          >
            <Plus size={16} /> Submit Report
          </Link>
        }
      />

      <div className="flex gap-3 mb-4 items-center">
        <ScopeToggle value={scope} onChange={(s) => { setScope(s); setPage(1); }} showAll={user?.is_superadmin} />
        <input
          type="date"
          value={dateFilter}
          onChange={(e) => { setDateFilter(e.target.value); setPage(1); }}
          className="px-3 py-2 rounded-lg border text-sm outline-none"
          style={{ borderColor: "var(--border-primary)", background: "var(--bg-card)", color: "var(--text-primary)" }}
        />
        {dateFilter && (
          <button
            onClick={() => setDateFilter("")}
            className="text-sm"
            style={{ color: "var(--text-muted)" }}
          >
            Clear filter
          </button>
        )}
      </div>

      <DataTable
        columns={columns}
        data={paged}
        loading={loading}
        emptyMessage="No reports found"
        emptyIcon={Activity}
        pagination={{ page, pageSize, total: reports.length, onPageChange: setPage }}
      />
    </div>
  );
}
