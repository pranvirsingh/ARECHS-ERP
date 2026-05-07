"use client";

import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { KpiCard } from "@/components/ui/kpi-card";
import { DataTable, Column } from "@/components/ui/data-table";
import { ArrowRightLeft } from "lucide-react";

interface ForexRate {
  id: string;
  currency_from: string;
  currency_to: string;
  rate: number;
  rate_date: string;
  source: string | null;
  created_at: string;
}

export default function ForexRatesPage() {
  const [latestRates, setLatestRates] = useState<ForexRate[]>([]);
  const [allRates, setAllRates] = useState<ForexRate[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setLoading(true);
    Promise.all([
      api.get("/api/trade/forex/latest"),
      api.get(`/api/trade/forex?page=${page}&page_size=25`),
    ])
      .then(async ([latestResp, allResp]) => {
        if (latestResp.ok) setLatestRates(unwrapList<ForexRate>(await latestResp.json()));
        if (allResp.ok) { const d = await allResp.json(); setAllRates(d.items); setTotal(d.total); }
        if (!latestResp.ok && !allResp.ok) setError("Failed to load forex rates");
      })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, [page]);

  const historyColumns: Column[] = [
    { key: "currency_from", label: "From", sortable: true },
    { key: "currency_to", label: "To", sortable: true },
    { key: "rate", label: "Rate", render: (row) => <span className="font-mono" style={{ color: "var(--text-primary)" }}>{Number(row.rate).toFixed(4)}</span> },
    { key: "rate_date", label: "Date", sortable: true, render: (row) => new Date(row.rate_date).toLocaleDateString() },
    { key: "source", label: "Source", render: (row) => row.source || "\u2014" },
  ];

  return (
    <div>
      <PageHeader title="Forex Rates" breadcrumbs={[{ label: "Trade", href: "/trade" }, { label: "Forex Rates" }]} />
      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      {latestRates.length > 0 && (
        <div className="mb-6">
          <h2 className="text-sm font-medium uppercase tracking-wider mb-3" style={{ color: "var(--text-muted)" }}>Latest Rates</h2>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            {latestRates.map((r) => (
              <KpiCard
                key={r.id}
                title={`${r.currency_from} / ${r.currency_to}`}
                value={Number(r.rate).toFixed(4)}
                subtitle={new Date(r.rate_date).toLocaleDateString()}
                icon={ArrowRightLeft}
              />
            ))}
          </div>
        </div>
      )}

      <h2 className="text-sm font-medium uppercase tracking-wider mb-3" style={{ color: "var(--text-muted)" }}>Rate History</h2>
      <DataTable columns={historyColumns} data={allRates} loading={loading} emptyMessage="No forex rates found" emptyIcon={ArrowRightLeft}
        pagination={{ page, pageSize: 25, total, onPageChange: setPage }} />
    </div>
  );
}
