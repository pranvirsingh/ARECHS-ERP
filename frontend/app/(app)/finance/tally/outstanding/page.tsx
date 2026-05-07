"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { KpiCard } from "@/components/ui/kpi-card";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { ArrowDownRight, ArrowUpRight, Banknote } from "lucide-react";

interface OutstandingEntry {
  party_name: string;
  amount: number;
  due_date: string | null;
  days_overdue: number;
  bill_number: string | null;
}

interface OutstandingData {
  receivables: OutstandingEntry[];
  payables: OutstandingEntry[];
  total_receivable: number;
  total_payable: number;
  as_of: string;
}

export default function TallyOutstandingPage() {
  const [data, setData] = useState<OutstandingData | null>(null);
  const [loading, setLoading] = useState(true);
  const [company, setCompany] = useState("all");
  const [view, setView] = useState<"receivables" | "payables">("receivables");

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams();
    if (company !== "all") params.set("company", company);
    api
      .get(`/api/finance/tally/outstanding?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) setData(await resp.json());
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [company]);

  const formatCurrency = (val: number) =>
    new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(val);

  const entries = data ? (view === "receivables" ? data.receivables : data.payables) : [];

  const overdueVariant = (days: number): "success" | "warning" | "error" | "default" => {
    if (days > 90) return "error";
    if (days > 60) return "warning";
    if (days > 30) return "warning";
    return "default";
  };

  const columns: Column[] = [
    { key: "party_name", label: "Party", sortable: true },
    { key: "bill_number", label: "Bill #" },
    {
      key: "amount",
      label: "Amount",
      className: "text-right font-medium",
      sortable: true,
      render: (row: OutstandingEntry) => formatCurrency(row.amount),
    },
    {
      key: "due_date",
      label: "Due Date",
      sortable: true,
      render: (row: OutstandingEntry) =>
        row.due_date ? new Date(row.due_date).toLocaleDateString() : null,
    },
    {
      key: "days_overdue",
      label: "Overdue",
      sortable: true,
      render: (row: OutstandingEntry) =>
        row.days_overdue > 0 ? (
          <Badge variant={overdueVariant(row.days_overdue)}>
            {row.days_overdue} days
          </Badge>
        ) : (
          <span className="text-xs" style={{ color: "var(--text-faint)" }}>Current</span>
        ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Outstanding (Tally)"
        breadcrumbs={[
          { label: "Finance", href: "/finance" },
          { label: "Tally Outstanding" },
        ]}
        actions={
          <select
            value={company}
            onChange={(e) => setCompany(e.target.value)}
            className="px-3 py-2 rounded-lg border text-sm outline-none"
            style={{
              background: "var(--bg-card)",
              borderColor: "var(--border-primary)",
              color: "var(--text-primary)",
            }}
          >
            <option value="all">All Companies</option>
            <option value="rmcpl">RMCPL</option>
            <option value="scpl">SCPL</option>
            <option value="rrepl">RREPL</option>
            <option value="cetl">CETL</option>
          </select>
        }
      />

      {loading ? (
        <p style={{ color: "var(--text-muted)" }}>Fetching outstanding from Tally...</p>
      ) : data ? (
        <>
          <p className="text-xs mb-4" style={{ color: "var(--text-faint)" }}>
            Data as of: {data.as_of}
          </p>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
            <div
              onClick={() => setView("receivables")}
              className="cursor-pointer"
            >
              <KpiCard
                title="Total Receivables"
                value={formatCurrency(data.total_receivable)}
                subtitle={`${data.receivables.length} parties`}
                icon={ArrowDownRight}
                className={view === "receivables" ? "ring-2" : ""}
              />
            </div>
            <div
              onClick={() => setView("payables")}
              className="cursor-pointer"
            >
              <KpiCard
                title="Total Payables"
                value={formatCurrency(data.total_payable)}
                subtitle={`${data.payables.length} parties`}
                icon={ArrowUpRight}
                className={view === "payables" ? "ring-2" : ""}
              />
            </div>
          </div>

          <DataTable
            columns={columns}
            data={entries}
            emptyMessage={`No ${view} found`}
            emptyIcon={Banknote}
          />
        </>
      ) : (
        <p style={{ color: "var(--error)" }}>Failed to load outstanding data</p>
      )}
    </div>
  );
}
