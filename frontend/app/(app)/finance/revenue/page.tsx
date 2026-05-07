"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { humanize } from "@/lib/utils";
import { TrendingUp, Plus } from "lucide-react";
import Link from "next/link";

interface RevenueForecast {
  id: string;
  name: string;
  period: string;
  source: string;
  forecast_amount: number;
  actual_amount: number | null;
  variance_pct: number | null;
  status: string;
  created_at: string;
}

const STATUS_VARIANT: Record<string, "success" | "warning" | "error" | "default"> = {
  draft: "default",
  active: "success",
  closed: "info" as any,
};

export default function RevenueListPage() {
  const router = useRouter();
  const [items, setItems] = useState<RevenueForecast[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get("/api/finance/revenue-forecasts")
      .then(async (resp) => {
        if (resp.ok) setItems(unwrapList<RevenueForecast>(await resp.json()));
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const formatCurrency = (val: number) =>
    new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(val);

  const columns: Column[] = [
    {
      key: "name",
      label: "Forecast",
      sortable: true,
      render: (row: RevenueForecast) => (
        <span className="font-medium" style={{ color: "var(--text-primary)" }}>{row.name}</span>
      ),
    },
    { key: "period", label: "Period", sortable: true },
    { key: "source", label: "Source" },
    {
      key: "forecast_amount",
      label: "Forecast",
      className: "text-right",
      sortable: true,
      render: (row: RevenueForecast) => formatCurrency(row.forecast_amount),
    },
    {
      key: "actual_amount",
      label: "Actual",
      className: "text-right",
      render: (row: RevenueForecast) =>
        row.actual_amount != null ? formatCurrency(row.actual_amount) : null,
    },
    {
      key: "variance_pct",
      label: "Variance",
      render: (row: RevenueForecast) =>
        row.variance_pct != null ? (
          <span
            className="text-xs font-medium"
            style={{
              color: row.variance_pct >= 0 ? "var(--success)" : "var(--error)",
            }}
          >
            {row.variance_pct >= 0 ? "+" : ""}{row.variance_pct.toFixed(1)}%
          </span>
        ) : null,
    },
    {
      key: "status",
      label: "Status",
      render: (row: RevenueForecast) => (
        <Badge variant={STATUS_VARIANT[row.status] || "default"}>
          {humanize(row.status)}
        </Badge>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Revenue Forecasts"
        breadcrumbs={[
          { label: "Finance", href: "/finance" },
          { label: "Revenue" },
        ]}
        actions={
          <Link
            href="/finance/revenue/new"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors duration-150"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Plus size={16} />
            New Forecast
          </Link>
        }
      />

      <DataTable
        columns={columns}
        data={items}
        loading={loading}
        emptyMessage="No revenue forecasts found"
        emptyIcon={TrendingUp}
      />
    </div>
  );
}
