"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { FileCheck, FileDown } from "lucide-react";
import Link from "next/link";

interface COA {
  id: string;
  coa_number: string;
  batch_number: string;
  product_name: string;
  customer_name: string | null;
  generated_at: string;
  created_at: string;
}

export default function CoaListPage() {
  const router = useRouter();
  const [items, setItems] = useState<COA[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setLoading(true);
    api.get(`/api/quality/coa?page=${page}&page_size=25`)
      .then(async (resp) => { if (resp.ok) { const d = await resp.json(); setItems(d.items); setTotal(d.total); } else setError("Failed to load COAs"); })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, [page]);

  const columns: Column[] = [
    { key: "coa_number", label: "COA Number", sortable: true, render: (row) => <Link href={`/quality/coa/${row.id}`} className="font-medium hover:underline" style={{ color: "var(--accent)" }}>{row.coa_number}</Link> },
    { key: "batch_number", label: "Batch", sortable: true },
    { key: "product_name", label: "Product", sortable: true },
    { key: "customer_name", label: "Customer", render: (row) => row.customer_name || "\u2014" },
    { key: "generated_at", label: "Generated", render: (row) => new Date(row.generated_at || row.created_at).toLocaleDateString() },
    { key: "actions", label: "Actions", render: (row) => (
      <a href={`/api/quality/coa/${row.id}/pdf`} target="_blank" className="inline-flex items-center gap-1 text-xs hover:underline" style={{ color: "var(--accent)" }}>
        <FileDown size={14} /> PDF
      </a>
    )},
  ];

  return (
    <div>
      <PageHeader title="Certificates of Analysis" breadcrumbs={[{ label: "Quality", href: "/quality" }, { label: "COA" }]} />
      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}
      <DataTable columns={columns} data={items} loading={loading} emptyMessage="No COAs found" emptyIcon={FileCheck}
        onRowClick={(row) => router.push(`/quality/coa/${row.id}`)}
        pagination={{ page, pageSize: 25, total, onPageChange: setPage }} />
    </div>
  );
}
