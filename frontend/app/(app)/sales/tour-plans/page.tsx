"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api, unwrapList } from "@/lib/api";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { ScopeToggle } from "@/components/ui/scope-toggle";
import { humanize } from "@/lib/utils";
import { MapPin, Plus } from "lucide-react";

interface TourPlan {
  id: string;
  title: string;
  salesperson_name: string;
  region: string | null;
  start_date: string;
  end_date: string;
  status: string;
  total_visits: number;
  completed_visits: number;
  created_at: string;
}

const STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "info"> = {
  planned: "info",
  in_progress: "warning",
  completed: "success",
  cancelled: "default",
};

export default function TourPlansPage() {
  const router = useRouter();
  const { user } = useAuth();
  const [plans, setPlans] = useState<TourPlan[]>([]);
  const [loading, setLoading] = useState(true);
  const [scope, setScope] = useState("team");
  const [page, setPage] = useState(1);
  const pageSize = 25;

  useEffect(() => {
    setLoading(true);
    api
      .get(`/api/sales/tour-plans?scope=${scope}`)
      .then(async (resp) => {
        if (resp.ok) setPlans(unwrapList<TourPlan>(await resp.json()));
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [scope]);

  const columns: Column[] = [
    {
      key: "title",
      label: "Title",
      sortable: true,
      render: (row: TourPlan) => (
        <span className="font-medium" style={{ color: "var(--accent)" }}>{row.title}</span>
      ),
    },
    { key: "salesperson_name", label: "Salesperson", sortable: true },
    { key: "region", label: "Region", sortable: true },
    {
      key: "start_date",
      label: "Period",
      sortable: true,
      render: (row: TourPlan) =>
        `${new Date(row.start_date).toLocaleDateString()} \u2013 ${new Date(row.end_date).toLocaleDateString()}`,
    },
    {
      key: "status",
      label: "Status",
      sortable: true,
      render: (row: TourPlan) => <Badge variant={STATUS_VARIANT[row.status] || "default"}>{humanize(row.status)}</Badge>,
    },
    {
      key: "total_visits",
      label: "Visits",
      render: (row: TourPlan) => (
        <span style={{ color: "var(--text-secondary)" }}>
          {row.completed_visits} / {row.total_visits}
        </span>
      ),
    },
  ];

  const paged = plans.slice((page - 1) * pageSize, page * pageSize);

  return (
    <div>
      <PageHeader
        title="Tour Plans"
        breadcrumbs={[{ label: "Sales", href: "/sales" }, { label: "Tour Plans" }]}
        actions={
          <Link
            href="/sales/tour-plans/new"
            className="inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium text-white transition-colors duration-150"
            style={{ background: "var(--accent)" }}
          >
            <Plus size={16} /> New Tour Plan
          </Link>
        }
      />

      <div className="mb-4">
        <ScopeToggle value={scope} onChange={(s) => { setScope(s); setPage(1); }} showAll={user?.is_superadmin} />
      </div>

      <DataTable
        columns={columns}
        data={paged}
        loading={loading}
        emptyMessage="No tour plans found"
        emptyIcon={MapPin}
        pagination={{ page, pageSize, total: plans.length, onPageChange: setPage }}
      />
    </div>
  );
}
