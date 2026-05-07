"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { humanize } from "@/lib/utils";
import { FileText } from "lucide-react";

interface CustomsDoc {
  id: string;
  doc_type: string;
  doc_number: string;
  doc_date: string;
  import_shipment_id: string | null;
  export_shipment_id: string | null;
  description: string | null;
  status: string;
  created_at: string;
}

const DOC_TYPE_MAP: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  bill_of_entry: "info",
  shipping_bill: "success",
  customs_invoice: "default",
  packing_list: "warning",
  certificate_of_origin: "info",
};

export default function CustomsDocsPage() {
  const [items, setItems] = useState<CustomsDoc[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setLoading(true);
    api.get(`/api/trade/customs-docs?page=${page}&page_size=25`)
      .then(async (resp) => { if (resp.ok) { const d = await resp.json(); setItems(d.items); setTotal(d.total); } else setError("Failed to load customs documents"); })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, [page]);

  const columns: Column[] = [
    { key: "doc_number", label: "Doc Number", sortable: true },
    { key: "doc_type", label: "Type", render: (row) => <Badge variant={DOC_TYPE_MAP[row.doc_type] || "default"}>{humanize(row.doc_type)}</Badge> },
    { key: "doc_date", label: "Date", sortable: true, render: (row) => new Date(row.doc_date).toLocaleDateString() },
    { key: "description", label: "Description", className: "max-w-[300px] truncate", render: (row) => row.description || "\u2014" },
    { key: "status", label: "Status", render: (row) => <Badge variant="outline">{humanize(row.status)}</Badge> },
  ];

  return (
    <div>
      <PageHeader title="Customs Documents" breadcrumbs={[{ label: "Trade", href: "/trade" }, { label: "Customs Documents" }]} />
      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}
      <DataTable columns={columns} data={items} loading={loading} emptyMessage="No customs documents found" emptyIcon={FileText}
        pagination={{ page, pageSize: 25, total, onPageChange: setPage }} />
    </div>
  );
}
