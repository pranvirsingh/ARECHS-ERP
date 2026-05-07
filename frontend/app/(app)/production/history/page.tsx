"use client";

import { useEffect, useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { History, Search } from "lucide-react";

interface Batch {
  id: string;
  batch_no: string;
  product_name: string | null;
  reactor_id: string | null;
  status: string;
  planned_qty: string | null;
  actual_produced: string | null;
  yield_percent: string | null;
  production_date: string | null;
}

interface BatchListResponse {
  items: Batch[];
  total: number;
  page: number;
  page_size: number;
}

export default function ProductionHistoryPage() {
  const router = useRouter();
  const [data, setData] = useState<BatchListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const pageSize = 25;

  const fetchHistory = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      params.set("page", String(page));
      params.set("page_size", String(pageSize));
      params.set("status", "produced");
      if (dateFrom) params.set("date_from", dateFrom);
      if (dateTo) params.set("date_to", dateTo);
      const res = await api.get(`/api/production/batches?${params.toString()}`);
      const json = await res.json();
      setData(json);
    } catch {
      // handle silently
    } finally {
      setLoading(false);
    }
  }, [page, dateFrom, dateTo]);

  useEffect(() => {
    fetchHistory();
  }, [fetchHistory]);

  const filteredItems = data?.items?.filter((b) => {
    if (!search) return true;
    const s = search.toLowerCase();
    return (
      b.batch_no.toLowerCase().includes(s) ||
      (b.product_name || "").toLowerCase().includes(s)
    );
  }) || [];

  const columns = [
    {
      key: "batch_no",
      label: "Batch No",
      sortable: true,
      render: (row: Record<string, unknown>) => (
        <span className="font-medium" style={{ color: "var(--accent)" }}>
          {row.batch_no as string}
        </span>
      ),
    },
    { key: "product_name", label: "Product", sortable: true },
    { key: "reactor_id", label: "Reactor" },
    { key: "planned_qty", label: "Planned Qty", sortable: true },
    { key: "actual_produced", label: "Actual", sortable: true },
    {
      key: "yield_percent",
      label: "Yield %",
      sortable: true,
      render: (row: Record<string, unknown>) => {
        const y = row.yield_percent as string | null;
        if (!y) return "\u2014";
        const yNum = parseFloat(y);
        const variant = yNum >= 95 ? "success" : yNum >= 85 ? "warning" : "error";
        return <Badge variant={variant}>{yNum.toFixed(1)}%</Badge>;
      },
    },
    { key: "production_date", label: "Date", sortable: true },
  ];

  const inputCls = "rounded-lg border px-3 py-2 text-sm outline-none transition-colors duration-150";
  const inputStyle: React.CSSProperties = {
    background: "var(--bg-card)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  return (
    <div>
      <PageHeader
        title="Production History"
        subtitle="Completed batches with yield and variance data."
        breadcrumbs={[
          { label: "Production", href: "/production" },
          { label: "History" },
        ]}
      />

      <div className="flex flex-wrap items-center gap-3 mb-4">
        <div className="relative">
          <Search
            size={16}
            className="absolute left-3 top-1/2 -translate-y-1/2"
            style={{ color: "var(--text-faint)" }}
          />
          <input
            type="text"
            placeholder="Search batch or product..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className={`w-64 pl-9 pr-3 ${inputCls}`}
            style={inputStyle}
            onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
            onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
          />
        </div>
        <div className="flex items-center gap-2">
          <label className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>From</label>
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => { setDateFrom(e.target.value); setPage(1); }}
            className={inputCls}
            style={inputStyle}
            onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
            onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
          />
        </div>
        <div className="flex items-center gap-2">
          <label className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>To</label>
          <input
            type="date"
            value={dateTo}
            onChange={(e) => { setDateTo(e.target.value); setPage(1); }}
            className={inputCls}
            style={inputStyle}
            onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
            onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
          />
        </div>
        {(dateFrom || dateTo) && (
          <button
            onClick={() => { setDateFrom(""); setDateTo(""); setPage(1); }}
            className="text-xs font-medium transition-colors duration-150"
            style={{ color: "var(--text-muted)" }}
          >
            Clear dates
          </button>
        )}
      </div>

      <DataTable
        columns={columns}
        data={filteredItems}
        loading={loading}
        emptyMessage="No completed batches found"
        emptyIcon={History}
        onRowClick={(row) => router.push(`/production/batches/${row.id}`)}
        pagination={{
          page,
          pageSize,
          total: data?.total || 0,
          onPageChange: setPage,
        }}
      />
    </div>
  );
}
