"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { FlaskConical, Plus } from "lucide-react";
import Link from "next/link";

interface RdProject {
  id: string;
  project_name: string;
  product: string | null;
  priority_level: string;
  status: string;
  start_date: string | null;
  completion_date: string | null;
  duration_days: number | null;
  created_at: string;
}

const STATUS_MAP: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  active: "info",
  completed: "success",
  on_hold: "warning",
  cancelled: "error",
};

const PRIORITY_MAP: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  low: "default",
  medium: "info",
  high: "warning",
  critical: "error",
};

const TABS = [
  { key: "", label: "All" },
  { key: "active", label: "Active" },
  { key: "completed", label: "Completed" },
  { key: "on_hold", label: "On Hold" },
  { key: "cancelled", label: "Cancelled" },
];

export default function RdProjectListPage() {
  const router = useRouter();
  const [items, setItems] = useState<RdProject[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [activeTab, setActiveTab] = useState("");

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams({ page: String(page), page_size: "25" });
    if (activeTab) params.set("status", activeTab);
    api.get(`/api/quality/research/projects?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) {
          const d = await resp.json();
          setItems(d.items);
          setTotal(d.total);
        } else {
          setError("Failed to load R&D projects");
        }
      })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, [page, activeTab]);

  const columns: Column[] = [
    {
      key: "project_name",
      label: "Project Name",
      sortable: true,
      render: (row) => (
        <Link href={`/quality/research/${row.id}`} className="font-medium hover:underline" style={{ color: "var(--accent)" }}>
          {row.project_name}
        </Link>
      ),
    },
    { key: "product", label: "Product", render: (row) => row.product || "\u2014" },
    {
      key: "priority_level",
      label: "Priority",
      render: (row) => (
        <Badge variant={PRIORITY_MAP[row.priority_level] || "default"}>
          {row.priority_level}
        </Badge>
      ),
    },
    {
      key: "status",
      label: "Status",
      render: (row) => (
        <Badge variant={STATUS_MAP[row.status] || "default"}>
          {row.status?.replace(/_/g, " ")}
        </Badge>
      ),
    },
    {
      key: "start_date",
      label: "Start Date",
      render: (row) => row.start_date ? new Date(row.start_date).toLocaleDateString() : "\u2014",
    },
    {
      key: "completion_date",
      label: "Completion Date",
      render: (row) => row.completion_date ? new Date(row.completion_date).toLocaleDateString() : "\u2014",
    },
    {
      key: "duration_days",
      label: "Duration (days)",
      render: (row) => row.duration_days != null ? String(row.duration_days) : "\u2014",
    },
  ];

  return (
    <div>
      <PageHeader
        title="R&D Projects"
        breadcrumbs={[{ label: "Quality", href: "/quality" }, { label: "R&D Projects" }]}
        actions={
          <Link
            href="/quality/research/new"
            className="inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium text-white transition-colors duration-150"
            style={{ background: "var(--accent)" }}
          >
            <Plus size={16} />
            New Project
          </Link>
        }
      />

      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <div className="flex gap-1 mb-4" style={{ borderBottom: "1px solid var(--border-primary)" }}>
        {TABS.map((tab) => (
          <button
            key={tab.key}
            onClick={() => { setActiveTab(tab.key); setPage(1); }}
            className="px-4 py-2 text-sm font-medium transition-colors duration-150"
            style={{
              color: activeTab === tab.key ? "var(--accent)" : "var(--text-muted)",
              borderBottom: activeTab === tab.key ? "2px solid var(--accent)" : "2px solid transparent",
            }}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <DataTable
        columns={columns}
        data={items}
        loading={loading}
        emptyMessage="No R&D projects found"
        emptyIcon={FlaskConical}
        onRowClick={(row) => router.push(`/quality/research/${row.id}`)}
        pagination={{ page, pageSize: 25, total, onPageChange: setPage }}
      />
    </div>
  );
}
