"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { humanize } from "@/lib/utils";
import { ClipboardList, Plus } from "lucide-react";

interface Enquiry {
  id: string;
  subject: string;
  company: string | null;
  contact_name: string | null;
  status: string;
  priority: string;
  source: string | null;
  business_unit: string | null;
  assigned_to_name: string | null;
  next_follow_up: string | null;
  created_at: string;
}

const STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  open: "info",
  in_progress: "warning",
  quoted: "default",
  won: "success",
  lost: "error",
  closed: "default",
};

const PRIORITY_VARIANT: Record<string, "default" | "success" | "warning" | "error"> = {
  high: "error",
  medium: "warning",
  low: "default",
};

export default function EnquiriesListPage() {
  const router = useRouter();
  const [enquiries, setEnquiries] = useState<Enquiry[]>([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState("");
  const [page, setPage] = useState(1);
  const pageSize = 25;

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams();
    if (statusFilter) params.set("status", statusFilter);
    api
      .get(`/api/sales/enquiries?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) setEnquiries(unwrapList<Enquiry>(await resp.json()));
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [statusFilter]);

  const columns: Column[] = [
    {
      key: "subject",
      label: "Subject",
      sortable: true,
      render: (row: Enquiry) => (
        <Link href={`/sales/enquiries/${row.id}`} className="font-medium" style={{ color: "var(--accent)" }}>{row.subject}</Link>
      ),
    },
    { key: "company", label: "Company", sortable: true },
    { key: "contact_name", label: "Contact" },
    {
      key: "status",
      label: "Status",
      sortable: true,
      render: (row: Enquiry) => <Badge variant={STATUS_VARIANT[row.status] || "default"}>{humanize(row.status)}</Badge>,
    },
    {
      key: "priority",
      label: "Priority",
      render: (row: Enquiry) => <Badge variant={PRIORITY_VARIANT[row.priority] || "default"}>{humanize(row.priority)}</Badge>,
    },
    { key: "business_unit", label: "BU" },
    {
      key: "next_follow_up",
      label: "Follow-up",
      render: (row: Enquiry) => row.next_follow_up ? new Date(row.next_follow_up).toLocaleDateString() : null,
    },
    {
      key: "created_at",
      label: "Created",
      sortable: true,
      render: (row: Enquiry) => new Date(row.created_at).toLocaleDateString(),
    },
  ];

  const tabs = ["", "open", "in_progress", "quoted", "won", "lost", "closed"];
  const paged = enquiries.slice((page - 1) * pageSize, page * pageSize);

  return (
    <div>
      <PageHeader
        title="Enquiries"
        breadcrumbs={[{ label: "Sales", href: "/sales" }, { label: "Enquiries" }]}
        actions={
          <Link
            href="/sales/enquiries/new"
            className="inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium text-white transition-colors duration-150"
            style={{ background: "var(--accent)" }}
          >
            <Plus size={16} /> New Enquiry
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
            {s === "" ? "All" : s.replace("_", " ").replace(/\b\w/g, (c) => c.toUpperCase())}
          </button>
        ))}
      </div>

      <DataTable
        columns={columns}
        data={paged}
        loading={loading}
        emptyMessage="No enquiries found"
        emptyIcon={ClipboardList}
        onRowClick={(row) => router.push(`/sales/enquiries/${row.id}`)}
        pagination={{ page, pageSize, total: enquiries.length, onPageChange: setPage }}
      />
    </div>
  );
}
