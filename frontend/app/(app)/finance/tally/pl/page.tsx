"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { KpiCard } from "@/components/ui/kpi-card";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { DataTable, Column } from "@/components/ui/data-table";
import { TrendingUp, TrendingDown, DollarSign } from "lucide-react";

interface PLLine {
  group: string;
  ledger: string;
  amount: number;
}

interface PLData {
  income: PLLine[];
  expenses: PLLine[];
  total_income: number;
  total_expenses: number;
  net_profit: number;
  as_of: string;
  company: string;
}

export default function TallyPLPage() {
  const [data, setData] = useState<PLData | null>(null);
  const [loading, setLoading] = useState(true);
  const [company, setCompany] = useState("all");

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams();
    if (company !== "all") params.set("company", company);
    api
      .get(`/api/finance/tally/pl?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) setData(await resp.json());
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [company]);

  const formatCurrency = (val: number) =>
    new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(val);

  const incomeColumns: Column[] = [
    { key: "ledger", label: "Ledger", sortable: true },
    { key: "group", label: "Group", className: "text-xs" },
    { key: "amount", label: "Amount", className: "text-right", sortable: true, render: (r: PLLine) => formatCurrency(r.amount) },
  ];

  const expenseColumns: Column[] = [
    { key: "ledger", label: "Ledger", sortable: true },
    { key: "group", label: "Group", className: "text-xs" },
    { key: "amount", label: "Amount", className: "text-right", sortable: true, render: (r: PLLine) => formatCurrency(r.amount) },
  ];

  return (
    <div>
      <PageHeader
        title="Profit & Loss (Tally)"
        breadcrumbs={[
          { label: "Finance", href: "/finance" },
          { label: "Tally P&L" },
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
        <p style={{ color: "var(--text-muted)" }}>Fetching P&L from Tally...</p>
      ) : data ? (
        <>
          <p className="text-xs mb-4" style={{ color: "var(--text-faint)" }}>
            Data as of: {data.as_of}
          </p>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
            <KpiCard title="Total Income" value={formatCurrency(data.total_income)} icon={TrendingUp} />
            <KpiCard title="Total Expenses" value={formatCurrency(data.total_expenses)} icon={TrendingDown} />
            <KpiCard
              title="Net Profit"
              value={formatCurrency(data.net_profit)}
              icon={DollarSign}
              trend={{ value: data.net_profit >= 0 ? 1 : -1, label: data.net_profit >= 0 ? "profit" : "loss" }}
            />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card>
              <CardHeader>
                <CardTitle>Income</CardTitle>
              </CardHeader>
              <CardContent className="p-0">
                <DataTable columns={incomeColumns} data={data.income || []} emptyMessage="No income data" />
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Expenses</CardTitle>
              </CardHeader>
              <CardContent className="p-0">
                <DataTable columns={expenseColumns} data={data.expenses || []} emptyMessage="No expense data" />
              </CardContent>
            </Card>
          </div>
        </>
      ) : (
        <p style={{ color: "var(--error)" }}>Failed to load P&L data</p>
      )}
    </div>
  );
}
