"use client";

import { humanize } from "@/lib/utils";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Briefcase, Plus } from "lucide-react";
import Link from "next/link";

interface HiringRequest {
  id: string;
  request_number: string;
  position_title: string;
  department: string;
  requested_by: string;
  positions_count: number;
  status: string;
  created_at: string;
}

const STATUS_VARIANT: Record<string, "success" | "warning" | "error" | "default" | "info"> = {
  draft: "default",
  manager_approval: "warning",
  hr_review: "info",
  approved: "success",
  filled: "success",
  rejected: "error",
};

export default function HiringListPage() {
  const router = useRouter();
  const [items, setItems] = useState<HiringRequest[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get("/api/hr/hiring-requests")
      .then(async (resp) => {
        if (resp.ok) setItems(unwrapList<HiringRequest>(await resp.json()));
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const columns: Column[] = [
    {
      key: "request_number",
      label: "Request #",
      sortable: true,
      render: (row: HiringRequest) => (
        <Link
          href={`/hr/hiring/${row.id}`}
          className="font-medium hover:underline"
          style={{ color: "var(--accent)" }}
        >
          {row.request_number}
        </Link>
      ),
    },
    { key: "position_title", label: "Position", sortable: true },
    { key: "department", label: "Department", sortable: true },
    { key: "requested_by", label: "Requested By" },
    { key: "positions_count", label: "Positions" },
    {
      key: "status",
      label: "Status",
      render: (row: HiringRequest) => (
        <Badge variant={STATUS_VARIANT[row.status] || "default"}>
          {humanize(row.status)}
        </Badge>
      ),
    },
    {
      key: "created_at",
      label: "Date",
      sortable: true,
      render: (row: HiringRequest) => new Date(row.created_at).toLocaleDateString(),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Hiring Requests"
        breadcrumbs={[
          { label: "HR", href: "/hr" },
          { label: "Hiring" },
        ]}
        actions={
          <Link
            href="/hr/hiring/new"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors duration-150"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Plus size={16} />
            New Hiring Request
          </Link>
        }
      />

      <DataTable
        columns={columns}
        data={items}
        loading={loading}
        emptyMessage="No hiring requests found"
        emptyIcon={Briefcase}
        onRowClick={(row) => router.push(`/hr/hiring/${row.id}`)}
      />
    </div>
  );
}
