"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { KpiCard } from "@/components/ui/kpi-card";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { humanize } from "@/lib/utils";
import { IndianRupee, Plus, Wallet, TrendingDown } from "lucide-react";
import Link from "next/link";

interface PayrollRun {
  id: string;
  month: number;
  year: number;
  status: string;
  total_gross: number;
  total_deductions: number;
  total_net: number;
  employee_count: number;
  run_by: string | null;
  run_at: string | null;
  created_at: string;
}

const MONTHS = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];

const STATUS_VARIANT: Record<string, "success" | "warning" | "error" | "default"> = {
  draft: "default",
  processing: "warning",
  completed: "success",
  cancelled: "error",
};

export default function PayrollPage() {
  const router = useRouter();
  const [runs, setRuns] = useState<PayrollRun[]>([]);
  const [loading, setLoading] = useState(true);
  const now = new Date();
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [year, setYear] = useState(now.getFullYear());

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams({ month: String(month), year: String(year) });
    api
      .get(`/api/hr/payroll-runs?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) setRuns(unwrapList<PayrollRun>(await resp.json()));
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [month, year]);

  const formatCurrency = (val: number) =>
    new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency: "INR",
      maximumFractionDigits: 0,
    }).format(val);

  const totalGross = runs.reduce((s, r) => s + r.total_gross, 0);
  const totalDeductions = runs.reduce((s, r) => s + r.total_deductions, 0);
  const totalNet = runs.reduce((s, r) => s + r.total_net, 0);

  const columns: Column[] = [
    {
      key: "period",
      label: "Period",
      sortable: true,
      render: (row: PayrollRun) => (
        <Link
          href={`/hr/payroll/${row.id}`}
          className="font-medium hover:underline"
          style={{ color: "var(--accent)" }}
        >
          {MONTHS[row.month - 1]} {row.year}
        </Link>
      ),
    },
    { key: "employee_count", label: "Employees" },
    {
      key: "total_gross",
      label: "Gross",
      className: "text-right",
      render: (row: PayrollRun) => formatCurrency(row.total_gross),
    },
    {
      key: "total_deductions",
      label: "Deductions",
      className: "text-right",
      render: (row: PayrollRun) => formatCurrency(row.total_deductions),
    },
    {
      key: "total_net",
      label: "Net Pay",
      className: "text-right font-medium",
      render: (row: PayrollRun) => formatCurrency(row.total_net),
    },
    {
      key: "status",
      label: "Status",
      render: (row: PayrollRun) => (
        <Badge variant={STATUS_VARIANT[row.status] || "default"}>
          {humanize(row.status)}
        </Badge>
      ),
    },
    {
      key: "run_at",
      label: "Run At",
      render: (row: PayrollRun) =>
        row.run_at ? new Date(row.run_at).toLocaleString() : null,
    },
  ];

  return (
    <div>
      <PageHeader
        title="Payroll"
        breadcrumbs={[
          { label: "HR", href: "/hr" },
          { label: "Payroll" },
        ]}
        actions={
          <Link
            href="/hr/payroll/new"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors duration-150"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Plus size={16} />
            New Payroll Run
          </Link>
        }
      />

      <div className="flex gap-3 mb-4">
        <select
          value={month}
          onChange={(e) => setMonth(Number(e.target.value))}
          className="px-3 py-2 rounded-lg border text-sm outline-none"
          style={{
            background: "var(--bg-card)",
            borderColor: "var(--border-primary)",
            color: "var(--text-primary)",
          }}
        >
          {MONTHS.map((m, i) => (
            <option key={i} value={i + 1}>{m}</option>
          ))}
        </select>
        <select
          value={year}
          onChange={(e) => setYear(Number(e.target.value))}
          className="px-3 py-2 rounded-lg border text-sm outline-none"
          style={{
            background: "var(--bg-card)",
            borderColor: "var(--border-primary)",
            color: "var(--text-primary)",
          }}
        >
          {Array.from({ length: 5 }, (_, i) => now.getFullYear() - 2 + i).map((y) => (
            <option key={y} value={y}>{y}</option>
          ))}
        </select>
      </div>

      {runs.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
          <KpiCard title="Total Gross" value={formatCurrency(totalGross)} icon={IndianRupee} />
          <KpiCard title="Total Deductions" value={formatCurrency(totalDeductions)} icon={TrendingDown} />
          <KpiCard title="Total Net Pay" value={formatCurrency(totalNet)} icon={Wallet} />
        </div>
      )}

      <DataTable
        columns={columns}
        data={runs}
        loading={loading}
        emptyMessage="No payroll runs for this period"
        emptyIcon={IndianRupee}
      />
    </div>
  );
}
