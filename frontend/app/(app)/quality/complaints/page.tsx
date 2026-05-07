"use client";

import { useEffect, useState } from "react";
import { humanize } from "@/lib/utils";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { ScopeToggle } from "@/components/ui/scope-toggle";
import { AlertTriangle, Plus } from "lucide-react";
import Link from "next/link";

interface Complaint {
  id: string;
  complaint_number: string;
  customer_name: string;
  product_name: string;
  complaint_type: string | null;
  department: string | null;
  severity: string | null;
  is_closed: boolean;
  created_at: string;
}

const SEVERITY_MAP: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  low: "success", medium: "warning", high: "error", critical: "error",
};

export default function ComplaintListPage() {
  const router = useRouter();
  const { user } = useAuth();
  const [items, setItems] = useState<Complaint[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [closedFilter, setClosedFilter] = useState("");
  const [scope, setScope] = useState("team");

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams({ page: String(page), page_size: "25" });
    if (closedFilter === "open") params.set("is_closed", "false");
    if (closedFilter === "closed") params.set("is_closed", "true");
    params.set("scope", scope);
    api.get(`/api/quality/complaints?${params.toString()}`)
      .then(async (resp) => { if (resp.ok) { const d = await resp.json(); setItems(d.items); setTotal(d.total); } else setError("Failed to load complaints"); })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, [page, closedFilter, scope]);

  const columns: Column[] = [
    { key: "complaint_number", label: "Complaint No.", sortable: true, render: (row) => <Link href={`/quality/complaints/${row.id}`} className="font-medium hover:underline" style={{ color: "var(--accent)" }}>{row.complaint_number}</Link> },
    { key: "customer_name", label: "Customer", sortable: true },
    { key: "product_name", label: "Product" },
    { key: "complaint_type", label: "Type", render: (row) => row.complaint_type || "\u2014" },
    { key: "department", label: "Department", render: (row) => row.department || "\u2014" },
    { key: "severity", label: "Severity", render: (row) => row.severity ? <Badge variant={SEVERITY_MAP[row.severity] || "default"}>{humanize(row.severity)}</Badge> : "\u2014" },
    { key: "is_closed", label: "Status", render: (row) => <Badge variant={row.is_closed ? "default" : "warning"}>{row.is_closed ? "Closed" : "Open"}</Badge> },
    { key: "created_at", label: "Date", render: (row) => new Date(row.created_at).toLocaleDateString() },
  ];

  return (
    <div>
      <PageHeader title="Customer Complaints" breadcrumbs={[{ label: "Quality", href: "/quality" }, { label: "Complaints" }]}
        actions={
          <Link href="/quality/complaints/new" className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium" style={{ background: "var(--accent)", color: "#ffffff" }}>
            <Plus size={16} /> File Complaint
          </Link>
        }
      />
      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <div className="flex gap-3 mb-4 items-center">
        <ScopeToggle value={scope} onChange={(s) => { setScope(s); setPage(1); }} showAll={user?.is_superadmin} />
        <select value={closedFilter} onChange={(e) => { setClosedFilter(e.target.value); setPage(1); }}
          className="px-3 py-2 rounded-lg text-sm outline-none" style={{ background: "var(--bg-card)", border: "1px solid var(--border-primary)", color: "var(--text-primary)" }}>
          <option value="">All</option>
          <option value="open">Open</option>
          <option value="closed">Closed</option>
        </select>
      </div>

      <DataTable columns={columns} data={items} loading={loading} emptyMessage="No complaints found" emptyIcon={AlertTriangle}
        onRowClick={(row) => router.push(`/quality/complaints/${row.id}`)}
        pagination={{ page, pageSize: 25, total, onPageChange: setPage }} />
    </div>
  );
}
