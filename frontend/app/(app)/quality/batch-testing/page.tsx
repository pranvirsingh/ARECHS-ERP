"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { FlaskConical } from "lucide-react";
import Link from "next/link";

interface BatchTest {
  id: string;
  batch_number: string;
  product_name: string;
  specification_name: string | null;
  status: string;
  tested_by: string | null;
  tested_at: string | null;
  created_at: string;
}

const STATUS_MAP: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  pending: "warning", qc_approved: "info", qa_approved: "success", rejected: "error",
};

const TABS = [
  { key: "", label: "All" },
  { key: "pending", label: "Pending" },
  { key: "qc_approved", label: "QC Approved" },
  { key: "qa_approved", label: "QA Approved" },
  { key: "rejected", label: "Rejected" },
];

export default function BatchTestListPage() {
  const router = useRouter();
  const [items, setItems] = useState<BatchTest[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [activeTab, setActiveTab] = useState("");

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams({ page: String(page), page_size: "25" });
    if (activeTab) params.set("status", activeTab);
    api.get(`/api/quality/batch-tests?${params.toString()}`)
      .then(async (resp) => { if (resp.ok) { const d = await resp.json(); setItems(d.items); setTotal(d.total); } else setError("Failed to load batch tests"); })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, [page, activeTab]);

  const columns: Column[] = [
    { key: "batch_number", label: "Batch Number", sortable: true, render: (row) => <Link href={`/quality/batch-testing/${row.id}`} className="font-medium hover:underline" style={{ color: "var(--accent)" }}>{row.batch_number}</Link> },
    { key: "product_name", label: "Product", sortable: true },
    { key: "specification_name", label: "Specification", render: (row) => row.specification_name || "\u2014" },
    { key: "tested_by", label: "Tested By", render: (row) => row.tested_by || "\u2014" },
    { key: "status", label: "Status", render: (row) => <Badge variant={STATUS_MAP[row.status] || "default"}>{row.status?.replace(/_/g, " ")}</Badge> },
    { key: "created_at", label: "Date", render: (row) => new Date(row.created_at).toLocaleDateString() },
  ];

  return (
    <div>
      <PageHeader title="Batch Testing" breadcrumbs={[{ label: "Quality", href: "/quality" }, { label: "Batch Testing" }]} />
      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <div className="flex gap-1 mb-4" style={{ borderBottom: "1px solid var(--border-primary)" }}>
        {TABS.map((tab) => (
          <button key={tab.key} onClick={() => { setActiveTab(tab.key); setPage(1); }}
            className="px-4 py-2 text-sm font-medium transition-colors duration-150"
            style={{
              color: activeTab === tab.key ? "var(--accent)" : "var(--text-muted)",
              borderBottom: activeTab === tab.key ? "2px solid var(--accent)" : "2px solid transparent",
            }}>
            {tab.label}
          </button>
        ))}
      </div>

      <DataTable columns={columns} data={items} loading={loading} emptyMessage="No batch tests found" emptyIcon={FlaskConical}
        onRowClick={(row) => router.push(`/quality/batch-testing/${row.id}`)}
        pagination={{ page, pageSize: 25, total, onPageChange: setPage }} />
    </div>
  );
}
