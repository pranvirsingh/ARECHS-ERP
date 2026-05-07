"use client";

import { humanize } from "@/lib/utils";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { UserSearch, Plus } from "lucide-react";
import Link from "next/link";

interface Interview {
  id: string;
  candidate_name: string;
  position: string;
  department: string;
  scheduled_date: string;
  status: string;
  interviewer: string | null;
  overall_rating: number | null;
}

const STATUS_VARIANT: Record<string, "success" | "warning" | "error" | "default" | "info"> = {
  scheduled: "info",
  in_progress: "warning",
  completed: "success",
  cancelled: "default",
  selected: "success",
  rejected: "error",
};

export default function InterviewListPage() {
  const router = useRouter();
  const [items, setItems] = useState<Interview[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get("/api/hr/interviews")
      .then(async (resp) => {
        if (resp.ok) setItems(unwrapList<Interview>(await resp.json()));
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const columns: Column[] = [
    {
      key: "candidate_name",
      label: "Candidate",
      sortable: true,
      render: (row: Interview) => (
        <Link
          href={`/hr/interviews/${row.id}`}
          className="font-medium hover:underline"
          style={{ color: "var(--accent)" }}
        >
          {row.candidate_name}
        </Link>
      ),
    },
    { key: "position", label: "Position", sortable: true },
    { key: "department", label: "Department" },
    {
      key: "scheduled_date",
      label: "Date",
      sortable: true,
      render: (row: Interview) => new Date(row.scheduled_date).toLocaleDateString(),
    },
    { key: "interviewer", label: "Interviewer" },
    {
      key: "overall_rating",
      label: "Rating",
      render: (row: Interview) =>
        row.overall_rating != null ? `${row.overall_rating}/5` : null,
    },
    {
      key: "status",
      label: "Status",
      render: (row: Interview) => (
        <Badge variant={STATUS_VARIANT[row.status] || "default"}>
          {humanize(row.status)}
        </Badge>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Interviews"
        breadcrumbs={[
          { label: "HR", href: "/hr" },
          { label: "Interviews" },
        ]}
        actions={
          <Link
            href="/hr/interviews/new"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors duration-150"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Plus size={16} />
            Schedule Interview
          </Link>
        }
      />

      <DataTable
        columns={columns}
        data={items}
        loading={loading}
        emptyMessage="No interviews found"
        emptyIcon={UserSearch}
        onRowClick={(row) => router.push(`/hr/interviews/${row.id}`)}
      />
    </div>
  );
}
