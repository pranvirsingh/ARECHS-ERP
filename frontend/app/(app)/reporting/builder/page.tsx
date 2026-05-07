"use client";

import { useEffect, useState, useCallback, useRef } from "react";
import { api } from "@/lib/api";
import { humanize } from "@/lib/utils";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/loading";
import {
  Database,
  Play,
  Download,
  Clock,
  Rows3,
  Loader2,
  Table,
  X,
  Zap,
  Copy,
  Check,
  ChevronDown,
  AlertTriangle,
} from "lucide-react";

/* ------------------------------------------------------------------ */
/*  Types                                                              */
/* ------------------------------------------------------------------ */

interface ColumnInfo {
  name: string;
  type: string;
  nullable: boolean;
  default: string | null;
}

interface QueryResult {
  columns: string[];
  rows: Record<string, unknown>[];
  row_count: number;
  execution_time_ms: number;
}

interface QuickFilter {
  label: string;
  sql: string;
}

/* ------------------------------------------------------------------ */
/*  Quick filters                                                      */
/* ------------------------------------------------------------------ */

const QUICK_FILTERS: QuickFilter[] = [
  {
    label: "Production Batches (last 30 days)",
    sql: `SELECT * FROM "prod_batch"\nWHERE "created_at" >= NOW() - INTERVAL '30 days'\nORDER BY "created_at" DESC\nLIMIT 100;`,
  },
  {
    label: "Dispatch Advice by Customer",
    sql: `SELECT "customer_name", COUNT(*) AS dispatch_count, MAX("created_at") AS latest\nFROM "ops_dispatch_advice"\nGROUP BY "customer_name"\nORDER BY dispatch_count DESC\nLIMIT 100;`,
  },
  {
    label: "Purchase Orders by Vendor",
    sql: `SELECT "vendor_name", COUNT(*) AS po_count, SUM("total_amount") AS total_value\nFROM "proc_purchase_order"\nGROUP BY "vendor_name"\nORDER BY total_value DESC NULLS LAST\nLIMIT 100;`,
  },
  {
    label: "Expense Requests (pending)",
    sql: `SELECT * FROM "fin_expense_request"\nWHERE "status" = 'pending'\nORDER BY "created_at" DESC\nLIMIT 100;`,
  },
  {
    label: "Employee Attendance (this month)",
    sql: `SELECT * FROM "hr_attendance"\nWHERE "date" >= DATE_TRUNC('month', CURRENT_DATE)\nORDER BY "date" DESC, "employee_id"\nLIMIT 200;`,
  },
  {
    label: "Stock Items with Low Inventory",
    sql: `SELECT * FROM "inv_stock_item"\nWHERE "current_qty" <= "reorder_level"\nORDER BY "current_qty" ASC\nLIMIT 100;`,
  },
];

/* ------------------------------------------------------------------ */
/*  Helpers                                                            */
/* ------------------------------------------------------------------ */

function formatCellValue(val: unknown): string {
  if (val === null || val === undefined) return "--";
  if (typeof val === "boolean") return val ? "Yes" : "No";
  if (typeof val === "number") return new Intl.NumberFormat("en-IN").format(val);
  const s = String(val);
  if (s.length > 120) return s.slice(0, 117) + "...";
  return s;
}

function downloadCsv(columns: string[], rows: Record<string, unknown>[], filename: string) {
  const escape = (v: unknown) => {
    const s = v === null || v === undefined ? "" : String(v);
    if (s.includes(",") || s.includes('"') || s.includes("\n")) {
      return `"${s.replace(/"/g, '""')}"`;
    }
    return s;
  };

  const header = columns.map(escape).join(",");
  const body = rows.map((row) => columns.map((col) => escape(row[col])).join(",")).join("\n");
  const blob = new Blob([header + "\n" + body], { type: "text/csv;charset=utf-8;" });

  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = filename;
  link.click();
  URL.revokeObjectURL(link.href);
}

/* ------------------------------------------------------------------ */
/*  Component                                                          */
/* ------------------------------------------------------------------ */

export default function ReportBuilderPage() {
  /* --- state --- */
  const [tables, setTables] = useState<string[]>([]);
  const [tablesLoading, setTablesLoading] = useState(true);
  const [selectedTable, setSelectedTable] = useState("");
  const [columns, setColumns] = useState<ColumnInfo[]>([]);
  const [columnsLoading, setColumnsLoading] = useState(false);

  const [sql, setSql] = useState("");
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<QueryResult | null>(null);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);
  const [quickOpen, setQuickOpen] = useState(false);

  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const quickRef = useRef<HTMLDivElement>(null);

  /* --- shared styles --- */
  const inputStyle: React.CSSProperties = {
    background: "var(--bg-input)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  /* --- load tables on mount --- */
  useEffect(() => {
    setTablesLoading(true);
    api
      .get("/api/reporting/tables")
      .then(async (resp) => {
        if (resp.ok) {
          const data = await resp.json();
          setTables(data.tables ?? []);
        }
      })
      .finally(() => setTablesLoading(false));
  }, []);

  /* --- load columns when table changes --- */
  useEffect(() => {
    if (!selectedTable) {
      setColumns([]);
      return;
    }
    setColumnsLoading(true);
    api
      .get(`/api/reporting/tables/${selectedTable}/schema`)
      .then(async (resp) => {
        if (resp.ok) {
          const data = await resp.json();
          // schema comes as a string from the backend; parse column lines
          const raw: string = data.schema ?? "";
          const parsed: ColumnInfo[] = [];
          for (const line of raw.split("\n")) {
            const m = line.match(/^\s+-\s+(\S+)\s+\(([^)]+)\)/);
            if (m) {
              parsed.push({
                name: m[1],
                type: m[2],
                nullable: !line.includes("NOT NULL"),
                default: null,
              });
            }
          }
          setColumns(parsed);
        }
      })
      .finally(() => setColumnsLoading(false));
  }, [selectedTable]);

  /* --- close quick-filter dropdown on outside click --- */
  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (quickRef.current && !quickRef.current.contains(e.target as Node)) {
        setQuickOpen(false);
      }
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, []);

  /* --- insert column name at cursor --- */
  const insertColumn = useCallback(
    (colName: string) => {
      const quoted = `"${colName}"`;
      const el = textareaRef.current;
      if (!el) {
        setSql((prev) => (prev ? prev + ", " + quoted : "SELECT " + quoted));
        return;
      }
      const start = el.selectionStart;
      const end = el.selectionEnd;
      const before = sql.slice(0, start);
      const after = sql.slice(end);
      const insert = before.length > 0 && !before.endsWith(" ") && !before.endsWith(",") && !before.endsWith("\n")
        ? ", " + quoted
        : quoted;
      const next = before + insert + after;
      setSql(next);
      requestAnimationFrame(() => {
        el.focus();
        const pos = before.length + insert.length;
        el.setSelectionRange(pos, pos);
      });
    },
    [sql],
  );

  /* --- run query --- */
  const runQuery = useCallback(async () => {
    const trimmed = sql.trim();
    if (!trimmed) return;
    setRunning(true);
    setError("");
    setResult(null);

    try {
      const resp = await api.post(
        `/api/reporting/text-to-sql/execute?sql=${encodeURIComponent(trimmed)}`,
        {},
      );
      if (resp.ok) {
        setResult(await resp.json());
      } else {
        const err = await resp.json().catch(() => null);
        setError(err?.detail || `Query failed (HTTP ${resp.status})`);
      }
    } catch {
      setError("Connection error. Is the backend running?");
    } finally {
      setRunning(false);
    }
  }, [sql]);

  /* --- apply quick filter --- */
  const applyQuickFilter = useCallback(
    (qf: QuickFilter) => {
      setSql(qf.sql);
      setQuickOpen(false);
      setResult(null);
      setError("");
    },
    [],
  );

  /* --- copy SQL --- */
  const copySql = useCallback(() => {
    navigator.clipboard.writeText(sql).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    });
  }, [sql]);

  /* --- generate SELECT * stub when table picked with empty editor --- */
  const handleTableChange = useCallback(
    (tableName: string) => {
      setSelectedTable(tableName);
      if (tableName && !sql.trim()) {
        setSql(`SELECT *\nFROM "${tableName}"\nORDER BY "created_at" DESC\nLIMIT 100;`);
      }
    },
    [sql],
  );

  /* ---------------------------------------------------------------- */
  /*  Render                                                           */
  /* ---------------------------------------------------------------- */

  return (
    <div>
      <PageHeader
        title="Report Builder"
        subtitle="Write SQL queries, explore tables, and export results"
        breadcrumbs={[
          { label: "Reporting", href: "/reporting/dashboard" },
          { label: "Builder" },
        ]}
      />

      {/* --- Top row: table selector + quick filters --- */}
      <div className="flex flex-wrap items-start gap-3 mb-4">
        {/* Table dropdown */}
        <div className="flex-1 min-w-[220px] max-w-xs">
          <label
            className="block text-[11px] font-medium uppercase tracking-wider mb-1.5"
            style={{ color: "var(--text-muted)" }}
          >
            Table
          </label>
          {tablesLoading ? (
            <Skeleton className="h-9 w-full rounded-lg" />
          ) : (
            <select
              value={selectedTable}
              onChange={(e) => handleTableChange(e.target.value)}
              className="w-full rounded-lg border px-3 py-2 text-sm outline-none transition-all duration-150"
              style={inputStyle}
            >
              <option value="">Select a table...</option>
              {tables.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          )}
        </div>

        {/* Quick filters dropdown */}
        <div className="relative" ref={quickRef}>
          <label
            className="block text-[11px] font-medium uppercase tracking-wider mb-1.5"
            style={{ color: "var(--text-muted)" }}
          >
            Quick Filters
          </label>
          <button
            onClick={() => setQuickOpen(!quickOpen)}
            className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-sm font-medium transition-colors duration-150"
            style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)", background: "var(--bg-input)" }}
          >
            <Zap size={14} />
            Prebuilt Queries
            <ChevronDown size={14} style={{ transform: quickOpen ? "rotate(180deg)" : undefined, transition: "transform 150ms" }} />
          </button>
          {quickOpen && (
            <div
              className="absolute z-20 mt-1 w-72 rounded-lg border shadow-lg overflow-hidden"
              style={{ background: "var(--bg-card)", borderColor: "var(--glass-border)" }}
            >
              {QUICK_FILTERS.map((qf, i) => (
                <button
                  key={i}
                  onClick={() => applyQuickFilter(qf)}
                  className="block w-full text-left px-4 py-2.5 text-sm transition-colors duration-100"
                  style={{ color: "var(--text-secondary)" }}
                  onMouseEnter={(e) => { e.currentTarget.style.background = "var(--bg-elevated)"; }}
                  onMouseLeave={(e) => { e.currentTarget.style.background = "transparent"; }}
                >
                  {qf.label}
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* --- Column chips --- */}
      {selectedTable && (
        <Card className="mb-4">
          <CardContent className="p-4">
            <div className="flex items-center gap-2 mb-2.5">
              <Table size={14} style={{ color: "var(--text-muted)" }} />
              <span
                className="text-[11px] font-medium uppercase tracking-wider"
                style={{ color: "var(--text-muted)" }}
              >
                {humanize(selectedTable)} columns
              </span>
              {columnsLoading && <Loader2 size={12} className="animate-spin" style={{ color: "var(--text-faint)" }} />}
            </div>
            {columnsLoading ? (
              <div className="flex flex-wrap gap-2">
                {Array.from({ length: 6 }).map((_, i) => (
                  <Skeleton key={i} className="h-7 w-24 rounded-full" />
                ))}
              </div>
            ) : columns.length === 0 ? (
              <p className="text-xs" style={{ color: "var(--text-faint)" }}>
                No columns found for this table.
              </p>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {columns.map((col) => (
                  <button
                    key={col.name}
                    onClick={() => insertColumn(col.name)}
                    className="inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-medium transition-all duration-100 cursor-pointer"
                    style={{
                      borderColor: "var(--border-primary)",
                      color: "var(--text-secondary)",
                      background: "var(--bg-elevated)",
                    }}
                    onMouseEnter={(e) => {
                      e.currentTarget.style.borderColor = "var(--accent)";
                      e.currentTarget.style.color = "var(--accent)";
                    }}
                    onMouseLeave={(e) => {
                      e.currentTarget.style.borderColor = "var(--border-primary)";
                      e.currentTarget.style.color = "var(--text-secondary)";
                    }}
                    title={`${col.type}${col.nullable ? ", nullable" : ""}`}
                  >
                    {col.name}
                    <span
                      className="text-[10px] opacity-60"
                      style={{ color: "var(--text-faint)" }}
                    >
                      {col.type.length > 20 ? col.type.slice(0, 18) + ".." : col.type}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* --- SQL editor + action bar --- */}
      <Card className="mb-4">
        <CardContent className="p-4">
          <div className="flex items-center justify-between mb-2.5">
            <span
              className="text-[11px] font-medium uppercase tracking-wider"
              style={{ color: "var(--text-muted)" }}
            >
              SQL Query
            </span>
            <div className="flex items-center gap-2">
              {sql.trim() && (
                <button
                  onClick={copySql}
                  className="inline-flex items-center gap-1 text-xs font-medium transition-colors duration-150"
                  style={{ color: "var(--text-muted)" }}
                >
                  {copied ? <Check size={12} /> : <Copy size={12} />}
                  {copied ? "Copied" : "Copy"}
                </button>
              )}
              {sql.trim() && (
                <button
                  onClick={() => { setSql(""); setResult(null); setError(""); }}
                  className="inline-flex items-center gap-1 text-xs font-medium transition-colors duration-150"
                  style={{ color: "var(--text-muted)" }}
                >
                  <X size={12} />
                  Clear
                </button>
              )}
            </div>
          </div>
          <textarea
            ref={textareaRef}
            value={sql}
            onChange={(e) => setSql(e.target.value)}
            onKeyDown={(e) => {
              if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
                e.preventDefault();
                runQuery();
              }
            }}
            placeholder="SELECT * FROM &quot;hr_employee&quot; ORDER BY &quot;created_at&quot; DESC LIMIT 100;"
            rows={8}
            className="w-full rounded-lg border px-4 py-3 text-sm font-mono outline-none resize-y transition-all duration-150"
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

          <div className="flex items-center justify-between mt-3">
            <p className="text-xs" style={{ color: "var(--text-faint)" }}>
              Ctrl+Enter to run. Only SELECT queries are permitted.
            </p>
            <button
              onClick={runQuery}
              disabled={running || !sql.trim()}
              className="inline-flex items-center gap-1.5 rounded-lg px-5 py-2.5 text-sm font-medium transition-colors duration-150 disabled:opacity-40"
              style={{ background: "var(--accent)", color: "#ffffff" }}
            >
              {running ? (
                <Loader2 size={15} className="animate-spin" />
              ) : (
                <Play size={15} />
              )}
              {running ? "Running..." : "Run Query"}
            </button>
          </div>
        </CardContent>
      </Card>

      {/* --- Error --- */}
      {error && (
        <div
          className="flex items-start gap-2.5 rounded-lg px-4 py-3 text-sm mb-4"
          style={{ background: "var(--error-bg)", color: "var(--error)" }}
        >
          <AlertTriangle size={16} className="mt-0.5 shrink-0" />
          <div>
            <p className="font-medium mb-0.5">Query Error</p>
            <p className="text-xs whitespace-pre-wrap" style={{ opacity: 0.9 }}>
              {error}
            </p>
          </div>
        </div>
      )}

      {/* --- Results --- */}
      {result && (
        <div>
          {/* Stats bar */}
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-3">
              <Badge variant="outline">
                <Rows3 size={10} className="mr-1" />
                {result.row_count.toLocaleString("en-IN")} row{result.row_count !== 1 ? "s" : ""}
              </Badge>
              <Badge variant="outline">
                <Clock size={10} className="mr-1" />
                {result.execution_time_ms}ms
              </Badge>
            </div>
            <button
              onClick={() =>
                downloadCsv(
                  result.columns,
                  result.rows,
                  `report_${new Date().toISOString().slice(0, 10)}.csv`,
                )
              }
              className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors duration-150"
              style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
            >
              <Download size={13} />
              Export CSV
            </button>
          </div>

          {/* Data table */}
          <div
            className="rounded-lg border overflow-hidden"
            style={{ background: "var(--bg-card)", borderColor: "var(--border-primary)" }}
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
                        style={{ color: "var(--text-muted)", background: "var(--bg-elevated)" }}
                      >
                        {humanize(col)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {result.rows.length === 0 ? (
                    <tr>
                      <td colSpan={result.columns.length}>
                        <EmptyState icon={Database} title="No rows returned" />
                      </td>
                    </tr>
                  ) : (
                    result.rows.map((row, i) => (
                      <tr
                        key={i}
                        className="border-b transition-colors duration-75"
                        style={{ borderColor: "var(--border-subtle)" }}
                        onMouseEnter={(e) => {
                          e.currentTarget.style.background = "var(--bg-elevated)";
                        }}
                        onMouseLeave={(e) => {
                          e.currentTarget.style.background = "transparent";
                        }}
                      >
                        {result.columns.map((col) => (
                          <td
                            key={col}
                            className="px-4 py-2.5 whitespace-nowrap text-xs"
                            style={{ color: "var(--text-secondary)" }}
                          >
                            {formatCellValue(row[col])}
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

      {/* --- Empty state when nothing running --- */}
      {!result && !running && !error && (
        <Card>
          <CardContent className="p-0">
            <EmptyState
              icon={Database}
              title="No results yet"
              description="Select a table, write a query or pick a quick filter, then hit Run Query."
            />
          </CardContent>
        </Card>
      )}
    </div>
  );
}
