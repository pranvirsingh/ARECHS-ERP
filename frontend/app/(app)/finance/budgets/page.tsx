"use client";

import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/empty-state";
import { Wallet, Plus, ChevronDown, ChevronRight } from "lucide-react";
import Link from "next/link";

interface BudgetLine {
  month: number;
  amount: number;
  actual: number;
}

interface Budget {
  id: string;
  name: string;
  department: string | null;
  fiscal_year: string;
  total_allocated: number;
  total_spent: number;
  status: string;
  lines: BudgetLine[];
  created_at: string;
}

const MONTHS_SHORT = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

const STATUS_VARIANT: Record<string, "success" | "warning" | "error" | "default"> = {
  draft: "default",
  active: "success",
  closed: "info" as any,
  exceeded: "error",
};

export default function BudgetListPage() {
  const [budgets, setBudgets] = useState<Budget[]>([]);
  const [loading, setLoading] = useState(true);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  useEffect(() => {
    api
      .get("/api/finance/budgets")
      .then(async (resp) => {
        if (resp.ok) setBudgets(unwrapList<Budget>(await resp.json()));
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const formatCurrency = (val: number) =>
    new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(val);

  const utilPct = (spent: number, allocated: number) =>
    allocated > 0 ? Math.round((spent / allocated) * 100) : 0;

  return (
    <div>
      <PageHeader
        title="Budgets"
        breadcrumbs={[
          { label: "Finance", href: "/finance" },
          { label: "Budgets" },
        ]}
        actions={
          <Link
            href="/finance/budgets/new"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors duration-150"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Plus size={16} />
            Create Budget
          </Link>
        }
      />

      {loading ? (
        <div className="py-8 text-center">
          <p style={{ color: "var(--text-muted)" }}>Loading budgets...</p>
        </div>
      ) : budgets.length === 0 ? (
        <EmptyState icon={Wallet} title="No budgets found" description="Create your first budget to start tracking." />
      ) : (
        <div className="space-y-3">
          {budgets.map((b) => {
            const pct = utilPct(b.total_spent, b.total_allocated);
            const expanded = expandedId === b.id;
            return (
              <Card key={b.id}>
                <CardContent className="p-0">
                  <div
                    className="px-4 py-4 flex items-center justify-between cursor-pointer"
                    onClick={() => setExpandedId(expanded ? null : b.id)}
                  >
                    <div>
                      <h3 className="font-medium" style={{ color: "var(--text-primary)" }}>{b.name}</h3>
                      <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                        {b.department || "General"} | FY {b.fiscal_year}
                      </p>
                    </div>
                    <div className="flex items-center gap-4">
                      <div className="text-right">
                        <p className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                          {formatCurrency(b.total_spent)} / {formatCurrency(b.total_allocated)}
                        </p>
                        <div
                          className="w-32 h-2 rounded-full mt-1"
                          style={{ background: "var(--bg-elevated)" }}
                        >
                          <div
                            className="h-2 rounded-full transition-all duration-300"
                            style={{
                              width: `${Math.min(pct, 100)}%`,
                              background: pct > 90 ? "var(--error)" : pct > 70 ? "var(--warning)" : "var(--accent)",
                            }}
                          />
                        </div>
                      </div>
                      <Badge variant={STATUS_VARIANT[b.status] || "default"}>
                        {b.status}
                      </Badge>
                      {expanded ? (
                        <ChevronDown size={16} style={{ color: "var(--text-muted)" }} />
                      ) : (
                        <ChevronRight size={16} style={{ color: "var(--text-muted)" }} />
                      )}
                    </div>
                  </div>

                  {expanded && b.lines && (
                    <div
                      className="border-t px-4 py-3"
                      style={{ borderColor: "var(--border-primary)" }}
                    >
                      <div className="grid grid-cols-12 gap-2 text-xs">
                        {MONTHS_SHORT.map((m, i) => {
                          const line = b.lines.find((l) => l.month === i + 1);
                          return (
                            <div key={m} className="text-center">
                              <p className="font-medium mb-1" style={{ color: "var(--text-muted)" }}>{m}</p>
                              <p style={{ color: "var(--text-primary)" }}>{line ? formatCurrency(line.amount) : "\u2014"}</p>
                              <p style={{ color: "var(--text-faint)" }}>{line ? formatCurrency(line.actual) : "\u2014"}</p>
                            </div>
                          );
                        })}
                      </div>
                      <div className="flex gap-3 mt-2 text-xs" style={{ color: "var(--text-faint)" }}>
                        <span>Top: Allocated</span>
                        <span>Bottom: Actual</span>
                      </div>
                    </div>
                  )}
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
