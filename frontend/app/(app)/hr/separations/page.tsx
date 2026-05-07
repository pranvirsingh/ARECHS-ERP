"use client";

import { humanize } from "@/lib/utils";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { UserMinus } from "lucide-react";
import Link from "next/link";

interface Separation {
  id: string;
  employee_name: string;
  employee_code: string;
  resignation_date: string;
  last_working_day: string | null;
  reason: string | null;
  status: string;
  notice_period_days: number;
  created_at: string;
}

const STATUS_VARIANT: Record<string, "success" | "warning" | "error" | "default" | "info"> = {
  submitted: "warning",
  accepted: "info",
  notice_period: "warning",
  exit_interview: "info",
  clearance: "info",
  completed: "success",
  withdrawn: "default",
};

export default function SeparationsPage() {
  const router = useRouter();
  const [items, setItems] = useState<Separation[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get("/api/hr/separations")
      .then(async (resp) => {
        if (resp.ok) setItems(unwrapList<Separation>(await resp.json()));
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const columns: Column[] = [
    {
      key: "employee_name",
      label: "Employee",
      sortable: true,
      render: (row: Separation) => (
        <Link
          href={`/hr/separations/${row.id}`}
          className="font-medium hover:underline"
          style={{ color: "var(--accent)" }}
        >
          {row.employee_name}
        </Link>
      ),
    },
    { key: "employee_code", label: "Code", className: "font-mono text-xs" },
    {
      key: "resignation_date",
      label: "Resignation",
      sortable: true,
      render: (row: Separation) => new Date(row.resignation_date).toLocaleDateString(),
    },
    {
      key: "last_working_day",
      label: "Last Day",
      render: (row: Separation) =>
        row.last_working_day ? new Date(row.last_working_day).toLocaleDateString() : null,
    },
    { key: "notice_period_days", label: "Notice (days)" },
    { key: "reason", label: "Reason", className: "max-w-40 truncate" },
    {
      key: "status",
      label: "Status",
      render: (row: Separation) => (
        <Badge variant={STATUS_VARIANT[row.status] || "default"}>
          {humanize(row.status)}
        </Badge>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Separations"
        breadcrumbs={[
          { label: "HR", href: "/hr" },
          { label: "Separations" },
        ]}
      />

      <DataTable
        columns={columns}
        data={items}
        loading={loading}
        emptyMessage="No separations found"
        emptyIcon={UserMinus}
        onRowClick={(row) => router.push(`/hr/separations/${row.id}`)}
      />
    </div>
  );
}
