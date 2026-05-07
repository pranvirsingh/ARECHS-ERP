"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { humanize } from "@/lib/utils";
import { FileText, Plus } from "lucide-react";

interface Quotation {
  id: string;
  quotation_number: string;
  enquiry_subject: string | null;
  company: string | null;
  contact_name: string | null;
  status: string;
  total_amount: number;
  currency: string;
  valid_until: string | null;
  created_at: string;
}

const STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  draft: "default",
  sent: "info",
  accepted: "success",
  rejected: "error",
  expired: "warning",
  revised: "default",
};

export default function QuotationsPage() {
  const router = useRouter();
  const [quotations, setQuotations] = useState<Quotation[]>([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState("");
  const [page, setPage] = useState(1);
  const pageSize = 25;

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams();
    if (statusFilter) params.set("status", statusFilter);
    api
      .get(`/api/sales/quotations?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) setQuotations(unwrapList<Quotation>(await resp.json()));
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [statusFilter]);

  const columns: Column[] = [
    {
      key: "quotation_number",
      label: "Quote #",
      sortable: true,
      render: (row: Quotation) => (
        <Link href={`/sales/quotations/${row.id}`} className="font-medium" style={{ color: "var(--accent)" }}>{row.quotation_number}</Link>
      ),
    },
    { key: "enquiry_subject", label: "Enquiry", sortable: true },
    { key: "company", label: "Company", sortable: true },
    { key: "contact_name", label: "Contact" },
    {
      key: "status",
      label: "Status",
      sortable: true,
      render: (row: Quotation) => <Badge variant={STATUS_VARIANT[row.status] || "default"}>{humanize(row.status)}</Badge>,
    },
    {
      key: "total_amount",
      label: "Amount",
      sortable: true,
      render: (row: Quotation) => row.total_amount.toLocaleString("en-IN", { style: "currency", currency: row.currency || "INR", maximumFractionDigits: 0 }),
    },
    {
      key: "valid_until",
      label: "Valid Until",
      sortable: true,
      render: (row: Quotation) => row.valid_until ? new Date(row.valid_until).toLocaleDateString() : null,
    },
    {
      key: "created_at",
      label: "Created",
      sortable: true,
      render: (row: Quotation) => new Date(row.created_at).toLocaleDateString(),
    },
  ];

  const tabs = ["", "draft", "sent", "accepted", "rejected", "expired"];
  const paged = quotations.slice((page - 1) * pageSize, page * pageSize);

  return (
    <div>
      <PageHeader
        title="Quotations"
        breadcrumbs={[{ label: "Sales", href: "/sales" }, { label: "Quotations" }]}
        actions={
          <Link
            href="/sales/quotations/new"
            className="inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium text-white transition-colors duration-150"
            style={{ background: "var(--accent)" }}
          >
            <Plus size={16} /> New Quotation
          </Link>
        }
      />

      <div className="flex gap-2 mb-4 flex-wrap">
        {tabs.map((s) => (
          <button
            key={s}
            onClick={() => { setStatusFilter(s); setPage(1); }}
            className="px-3 py-1.5 text-sm rounded-lg border transition-colors duration-150"
            style={{
              background: statusFilter === s ? "var(--accent)" : "var(--bg-card)",
              color: statusFilter === s ? "#ffffff" : "var(--text-secondary)",
              borderColor: statusFilter === s ? "var(--accent)" : "var(--border-primary)",
            }}
          >
            {s === "" ? "All" : s.charAt(0).toUpperCase() + s.slice(1)}
          </button>
        ))}
      </div>

      <DataTable
        columns={columns}
        data={paged}
        loading={loading}
        emptyMessage="No quotations found"
        emptyIcon={FileText}
        onRowClick={(row) => router.push(`/sales/quotations/${row.id}`)}
        pagination={{ page, pageSize, total: quotations.length, onPageChange: setPage }}
      />
    </div>
  );
}
