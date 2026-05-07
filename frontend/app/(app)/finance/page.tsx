"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { KpiCard } from "@/components/ui/kpi-card";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import {
  IndianRupee,
  Wallet,
  CreditCard,
  TrendingUp,
  ArrowRight,
  FileText,
  Receipt,
} from "lucide-react";
import Link from "next/link";

interface FinanceSummary {
  total_budgets: number;
  active_budgets: number;
  pending_expenses: number;
  total_expense_amount: number;
  total_receivable: number;
  total_payable: number;
  recent_expenses: { id: string; request_number: string; purpose: string; total_amount: number; status: string }[];
  recent_vouchers: { id: string; voucher_number: string; narration: string; total_debit: number; created_at: string }[];
}

export default function FinanceDashboardPage() {
  const [data, setData] = useState<FinanceSummary | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get("/api/finance/summary")
      .then(async (resp) => {
        if (resp.ok) setData(await resp.json());
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const formatCurrency = (val: number) =>
    new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(val);

  const kpis = data
    ? [
        { title: "Active Budgets", value: data.active_budgets, icon: Wallet },
        { title: "Pending Expenses", value: data.pending_expenses, icon: CreditCard },
        { title: "Total Receivable", value: formatCurrency(data.total_receivable), icon: TrendingUp },
        { title: "Total Payable", value: formatCurrency(data.total_payable), icon: IndianRupee },
      ]
    : [
        { title: "Active Budgets", value: "-", icon: Wallet },
        { title: "Pending Expenses", value: "-", icon: CreditCard },
        { title: "Total Receivable", value: "-", icon: TrendingUp },
        { title: "Total Payable", value: "-", icon: IndianRupee },
      ];

  const quickLinks = [
    { label: "Budgets", href: "/finance/budgets" },
    { label: "Expenses", href: "/finance/expenses" },
    { label: "Vouchers", href: "/finance/vouchers" },
    { label: "Revenue Forecast", href: "/finance/revenue" },
    { label: "Tally P&L", href: "/finance/tally/pl" },
    { label: "Tally Outstanding", href: "/finance/tally/outstanding" },
  ];

  return (
    <div>
      <PageHeader title="Finance Dashboard" subtitle="Financial overview and controls" />

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        {kpis.map((k) => (
          <KpiCard key={k.title} title={k.title} value={k.value} icon={k.icon} />
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-6">
        <Card>
          <CardHeader><CardTitle>Recent Expenses</CardTitle></CardHeader>
          <CardContent>
            {data?.recent_expenses && data.recent_expenses.length > 0 ? (
              <div className="space-y-3">
                {data.recent_expenses.map((ex) => (
                  <div key={ex.id} className="flex items-center justify-between text-sm">
                    <div>
                      <Link
                        href={`/finance/expenses/${ex.id}`}
                        className="font-medium hover:underline"
                        style={{ color: "var(--accent)" }}
                      >
                        {ex.request_number}
                      </Link>
                      <span className="ml-2 text-xs" style={{ color: "var(--text-muted)" }}>
                        {ex.purpose}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="font-medium" style={{ color: "var(--text-primary)" }}>
                        {formatCurrency(ex.total_amount)}
                      </span>
                      <Badge
                        variant={
                          ex.status === "approved" || ex.status === "paid"
                            ? "success"
                            : ex.status === "rejected"
                              ? "error"
                              : "warning"
                        }
                      >
                        {ex.status.replace(/_/g, " ")}
                      </Badge>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm" style={{ color: "var(--text-muted)" }}>No recent expenses</p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Recent Vouchers</CardTitle></CardHeader>
          <CardContent>
            {data?.recent_vouchers && data.recent_vouchers.length > 0 ? (
              <div className="space-y-3">
                {data.recent_vouchers.map((v) => (
                  <div key={v.id} className="flex items-center justify-between text-sm">
                    <div>
                      <Link
                        href={`/finance/vouchers/${v.id}`}
                        className="font-medium hover:underline"
                        style={{ color: "var(--accent)" }}
                      >
                        {v.voucher_number}
                      </Link>
                      <span className="ml-2 text-xs" style={{ color: "var(--text-muted)" }}>
                        {v.narration}
                      </span>
                    </div>
                    <span className="font-medium" style={{ color: "var(--text-primary)" }}>
                      {formatCurrency(v.total_debit)}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm" style={{ color: "var(--text-muted)" }}>No recent vouchers</p>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader><CardTitle>Quick Links</CardTitle></CardHeader>
        <CardContent>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
            {quickLinks.map((link) => (
              <Link
                key={link.href}
                href={link.href}
                className="flex items-center justify-between px-3 py-2.5 rounded-lg text-sm font-medium transition-colors duration-150"
                style={{ color: "var(--text-secondary)", background: "var(--bg-elevated)" }}
                onMouseEnter={(e) => {
                  e.currentTarget.style.background = "var(--bg-card-hover)";
                  e.currentTarget.style.color = "var(--text-primary)";
                }}
                onMouseLeave={(e) => {
                  e.currentTarget.style.background = "var(--bg-elevated)";
                  e.currentTarget.style.color = "var(--text-secondary)";
                }}
              >
                {link.label}
                <ArrowRight size={14} />
              </Link>
            ))}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
