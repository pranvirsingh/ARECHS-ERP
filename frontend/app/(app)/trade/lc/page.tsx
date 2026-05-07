"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { humanize } from "@/lib/utils";
import { Landmark } from "lucide-react";
import Link from "next/link";

interface LC {
  id: string;
  lc_number: string;
  lc_date: string;
  lc_type: string;
  issuing_bank: string;
  advising_bank: string | null;
  beneficiary: string;
  amount: number;
  currency: string;
  expiry_date: string;
  status: string;
  amendment_count: number;
}

const STATUS_MAP: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  draft: "default", issued: "info", advised: "info", utilized: "success", expired: "error", cancelled: "error",
};

export default function LcListPage() {
  const router = useRouter();
  const [items, setItems] = useState<LC[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams({ page: String(page), page_size: "25" });
    if (statusFilter) params.set("status", statusFilter);
    api.get(`/api/trade/lc?${params.toString()}`)
      .then(async (resp) => { if (resp.ok) { const d = await resp.json(); setItems(d.items); setTotal(d.total); } else setError("Failed to load LCs"); })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, [page, statusFilter]);

  const columns: Column[] = [
    { key: "lc_number", label: "LC Number", sortable: true, render: (row) => <Link href={`/trade/lc/${row.id}`} className="font-medium hover:underline" style={{ color: "var(--accent)" }}>{row.lc_number}</Link> },
    { key: "lc_date", label: "Date", sortable: true, render: (row) => new Date(row.lc_date).toLocaleDateString() },
    { key: "lc_type", label: "Type" },
    { key: "issuing_bank", label: "Issuing Bank", sortable: true },
    { key: "beneficiary", label: "Beneficiary", sortable: true },
    { key: "amount", label: "Amount", render: (row) => `${row.currency} ${Number(row.amount).toLocaleString()}` },
    { key: "expiry_date", label: "Expiry", render: (row) => new Date(row.expiry_date).toLocaleDateString() },
    { key: "amendment_count", label: "Amendments" },
    { key: "status", label: "Status", render: (row) => <Badge variant={STATUS_MAP[row.status] || "default"}>{humanize(row.status)}</Badge> },
  ];

  return (
    <div>
      <PageHeader title="Letters of Credit" breadcrumbs={[{ label: "Trade", href: "/trade" }, { label: "Letters of Credit" }]} />
      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <div className="flex gap-3 mb-4">
        <select value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
          className="px-3 py-2 rounded-lg text-sm outline-none" style={{ background: "var(--bg-card)", border: "1px solid var(--border-primary)", color: "var(--text-primary)" }}>
          <option value="">All Statuses</option>
          <option value="draft">Draft</option>
          <option value="issued">Issued</option>
          <option value="advised">Advised</option>
          <option value="utilized">Utilized</option>
          <option value="expired">Expired</option>
        </select>
      </div>

      <DataTable columns={columns} data={items} loading={loading} emptyMessage="No letters of credit found" emptyIcon={Landmark}
        onRowClick={(row) => router.push(`/trade/lc/${row.id}`)}
        pagination={{ page, pageSize: 25, total, onPageChange: setPage }} />
    </div>
  );
}
