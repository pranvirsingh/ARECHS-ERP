"use client";

import { humanize } from "@/lib/utils";
import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { ClipboardList, Plus } from "lucide-react";
import Link from "next/link";

interface Evaluation {
  id: string;
  employee_name: string;
  employee_code: string;
  review_period: string;
  reviewer_name: string;
  overall_rating: number | null;
  status: string;
  created_at: string;
}

const STATUS_VARIANT: Record<string, "success" | "warning" | "error" | "default"> = {
  draft: "default",
  self_review: "warning",
  manager_review: "warning",
  completed: "success",
};

export default function EvaluationsPage() {
  const [items, setItems] = useState<Evaluation[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get("/api/hr/evaluations")
      .then(async (resp) => {
        if (resp.ok) setItems(unwrapList<Evaluation>(await resp.json()));
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const columns: Column[] = [
    {
      key: "employee_name",
      label: "Employee",
      sortable: true,
      render: (row: Evaluation) => (
        <span className="font-medium" style={{ color: "var(--text-primary)" }}>
          {row.employee_name}
        </span>
      ),
    },
    { key: "employee_code", label: "Code", className: "font-mono text-xs" },
    { key: "review_period", label: "Period", sortable: true },
    { key: "reviewer_name", label: "Reviewer" },
    {
      key: "overall_rating",
      label: "Rating",
      render: (row: Evaluation) =>
        row.overall_rating != null ? `${row.overall_rating}/5` : null,
    },
    {
      key: "status",
      label: "Status",
      render: (row: Evaluation) => (
        <Badge variant={STATUS_VARIANT[row.status] || "default"}>
          {humanize(row.status)}
        </Badge>
      ),
    },
    {
      key: "created_at",
      label: "Created",
      render: (row: Evaluation) => new Date(row.created_at).toLocaleDateString(),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Performance Evaluations"
        breadcrumbs={[
          { label: "HR", href: "/hr" },
          { label: "Evaluations" },
        ]}
        actions={
          <Link
            href="/hr/evaluations/new"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors duration-150"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Plus size={16} />
            New Evaluation
          </Link>
        }
      />

      <DataTable
        columns={columns}
        data={items}
        loading={loading}
        emptyMessage="No evaluations found"
        emptyIcon={ClipboardList}
      />
    </div>
  );
}
