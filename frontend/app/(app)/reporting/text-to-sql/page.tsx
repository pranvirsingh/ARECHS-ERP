"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/empty-state";
import {
  MessageSquare,
  Send,
  Code,
  Loader2,
  Database,
  Clock,
  Rows3,
} from "lucide-react";

interface QueryResult {
  columns: string[];
  rows: Record<string, unknown>[];
  sql: string;
  row_count: number;
  execution_time_ms: number;
}

const TABLES = [
  { value: "", label: "Auto-detect table" },
  { value: "hr_employee", label: "HR: Employees" },
  { value: "hr_attendance", label: "HR: Attendance" },
  { value: "hr_leave_request", label: "HR: Leave Requests" },
  { value: "hr_payslip", label: "HR: Payslips" },
  { value: "fin_budget", label: "Finance: Budgets" },
  { value: "fin_expense_request", label: "Finance: Expenses" },
  { value: "sales_contact", label: "Sales: Contacts" },
  { value: "sales_order", label: "Sales: Orders" },
  { value: "prod_batch", label: "Production: Batches" },
  { value: "qc_batch_test", label: "Quality: Batch Tests" },
];

export default function TextToSqlPage() {
  const [query, setQuery] = useState("");
  const [table, setTable] = useState("");
  const [result, setResult] = useState<QueryResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [showSql, setShowSql] = useState(false);

  const handleQuery = async () => {
    if (!query.trim()) return;
    setLoading(true);
    setError("");
    setResult(null);

    try {
      const resp = await api.post("/api/reporting/text-to-sql", {
        question: query,
        table_hint: table || null,
      });
      if (resp.ok) {
        setResult(await resp.json());
      } else {
        const err = await resp.json().catch(() => null);
        setError(err?.detail || "Query failed");
      }
    } catch {
      setError("Connection error");
    } finally {
      setLoading(false);
    }
  };

  const inputStyle: React.CSSProperties = {
    background: "var(--bg-input)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  return (
    <div>
      <PageHeader
        title="Natural Language Query"
        subtitle="Ask questions about your data in plain English"
        breadcrumbs={[
          { label: "Reporting", href: "/reporting/dashboard" },
          { label: "Text to SQL" },
        ]}
      />

      {/* Query Card */}
      <Card className="mb-6">
        <CardContent className="p-5">
          <div className="flex gap-3 mb-4">
            <select
              value={table}
              onChange={(e) => setTable(e.target.value)}
              className="rounded-lg border px-3 py-2 text-sm outline-none"
              style={inputStyle}
            >
              {TABLES.map((t) => (
                <option key={t.value} value={t.value}>{t.label}</option>
              ))}
            </select>
          </div>

          <div className="flex gap-3">
            <div className="relative flex-1">
              <MessageSquare
                size={16}
                className="absolute left-3 top-1/2 -translate-y-1/2"
                style={{ color: "var(--text-faint)" }}
              />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && handleQuery()}
                placeholder="e.g. Show top 10 customers by order value this month"
                className="w-full rounded-lg border pl-10 pr-3 py-3 text-sm outline-none transition-all duration-150"
                style={inputStyle}
                onFocus={(e) => {
                  e.currentTarget.style.borderColor = "var(--accent)";
                  e.currentTarget.style.boxShadow = "0 0 0 3px var(--accent-muted)";
                }}
                onBlur={(e) => {
                  e.currentTarget.style.borderColor = "var(--border-primary)";
                  e.currentTarget.style.boxShadow = "none";
                }}
              />
            </div>
            <button
              onClick={handleQuery}
              disabled={loading || !query.trim()}
              className="inline-flex items-center gap-1.5 rounded-lg px-5 py-3 text-sm font-medium transition-colors duration-150 disabled:opacity-50"
              style={{ background: "var(--accent)", color: "#ffffff" }}
            >
              {loading ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />}
              {loading ? "Querying..." : "Ask"}
            </button>
          </div>
        </CardContent>
      </Card>

      {/* Error */}
      {error && (
        <div
          className="rounded-lg px-4 py-3 text-sm mb-4"
          style={{ background: "var(--error-bg)", color: "var(--error)" }}
        >
          {error}
        </div>
      )}

      {/* Results */}
      {result && (
        <div>
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-4">
              <Badge variant="outline">
                <Rows3 size={10} className="mr-1" />
                {result.row_count} rows
              </Badge>
              <Badge variant="outline">
                <Clock size={10} className="mr-1" />
                {result.execution_time_ms}ms
              </Badge>
            </div>
            <button
              onClick={() => setShowSql(!showSql)}
              className="inline-flex items-center gap-1 text-xs font-medium transition-colors duration-150"
              style={{ color: "var(--accent)" }}
            >
              <Code size={12} />
              {showSql ? "Hide SQL" : "Show SQL"}
            </button>
          </div>

          {showSql && (
            <Card className="mb-4">
              <CardContent className="p-0">
                <pre
                  className="p-4 text-xs font-mono overflow-x-auto whitespace-pre-wrap"
                  style={{ color: "var(--text-secondary)" }}
                >
                  {result.sql}
                </pre>
              </CardContent>
            </Card>
          )}

          <div
            className="rounded-lg border overflow-hidden"
            style={{
              background: "var(--bg-card)",
              borderColor: "var(--border-primary)",
            }}
          >
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr
                    className="border-b"
                    style={{ borderColor: "var(--border-primary)" }}
                  >
                    {result.columns.map((col) => (
                      <th
                        key={col}
                        className="text-left px-4 py-3 text-xs font-medium uppercase tracking-wider whitespace-nowrap"
                        style={{ color: "var(--text-muted)" }}
                      >
                        {col}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {result.rows.length === 0 ? (
                    <tr>
                      <td colSpan={result.columns.length}>
                        <EmptyState icon={Database} title="No results" />
                      </td>
                    </tr>
                  ) : (
                    result.rows.map((row, i) => (
                      <tr
                        key={i}
                        className="border-b"
                        style={{ borderColor: "var(--border-subtle)" }}
                      >
                        {result.columns.map((col) => (
                          <td
                            key={col}
                            className="px-4 py-3 whitespace-nowrap"
                            style={{ color: "var(--text-secondary)" }}
                          >
                            {String(row[col] ?? "-")}
                          </td>
                        ))}
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* Initial Empty State */}
      {!result && !loading && !error && (
        <Card>
          <CardContent className="p-0">
            <EmptyState
              icon={MessageSquare}
              title="Ask a question"
              description="Type a question in plain English and we will translate it to SQL and show the results."
            />
          </CardContent>
        </Card>
      )}
    </div>
  );
}
