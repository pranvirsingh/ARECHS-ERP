"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { humanize } from "@/lib/utils";
import { Target } from "lucide-react";

interface Lead {
  id: string;
  contact_name: string;
  company: string | null;
  source: string | null;
  status: string;
  score: number | null;
  assigned_to_name: string | null;
  created_at: string;
}

const STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  new: "info",
  contacted: "warning",
  qualified: "success",
  converted: "success",
  lost: "error",
};

export default function LeadsListPage() {
  const router = useRouter();
  const [leads, setLeads] = useState<Lead[]>([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState("");
  const [page, setPage] = useState(1);
  const pageSize = 25;

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams();
    if (statusFilter) params.set("status", statusFilter);
    api
      .get(`/api/sales/leads?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) setLeads(unwrapList<Lead>(await resp.json()));
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [statusFilter]);

  const columns: Column[] = [
    {
      key: "contact_name",
      label: "Contact",
      sortable: true,
      render: (row: Lead) => (
        <Link href={`/sales/leads/${row.id}`} className="font-medium" style={{ color: "var(--accent)" }}>{row.contact_name}</Link>
      ),
    },
    { key: "company", label: "Company", sortable: true },
    { key: "source", label: "Source", sortable: true },
    {
      key: "status",
      label: "Status",
      sortable: true,
      render: (row: Lead) => <Badge variant={STATUS_VARIANT[row.status] || "default"}>{humanize(row.status)}</Badge>,
    },
    { key: "score", label: "Score", sortable: true },
    { key: "assigned_to_name", label: "Assigned To" },
    {
      key: "created_at",
      label: "Created",
      sortable: true,
      render: (row: Lead) => new Date(row.created_at).toLocaleDateString(),
    },
  ];

  const tabs = ["", "new", "contacted", "qualified", "converted", "lost"];
  const paged = leads.slice((page - 1) * pageSize, page * pageSize);

  return (
    <div>
      <PageHeader
        title="Leads"
        breadcrumbs={[
          { label: "Sales", href: "/sales" },
          { label: "Leads" },
        ]}
      />

      <div className="flex gap-2 mb-4">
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
        emptyMessage="No leads found"
        emptyIcon={Target}
        onRowClick={(row) => router.push(`/sales/leads/${row.id}`)}
        pagination={{ page, pageSize, total: leads.length, onPageChange: setPage }}
      />
    </div>
  );
}
