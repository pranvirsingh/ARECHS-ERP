"use client";

import { useEffect, useState } from "react";
import { humanize } from "@/lib/utils";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { KpiCard } from "@/components/ui/kpi-card";
import { CalendarClock, AlertTriangle, Clock, CalendarCheck } from "lucide-react";

interface DAWithDue {
  id: string;
  da_number: string;
  dispatch_to_name: string | null;
  status: string;
  due_on: string | null;
  da_date: string;
  total_value: number | null;
}

const STATUS_BADGE: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  draft: "default",
  pending_approval: "warning",
  factory_approved: "info",
  dispatched: "success",
  invoiced: "success",
  cancelled: "error",
};

function getDueCategory(dueOn: string | null): "overdue" | "today" | "upcoming" | "none" {
  if (!dueOn) return "none";
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const due = new Date(dueOn);
  due.setHours(0, 0, 0, 0);
  const diff = due.getTime() - today.getTime();
  if (diff < 0) return "overdue";
  if (diff === 0) return "today";
  return "upcoming";
}

const dueBadgeVariant: Record<string, "error" | "warning" | "default" | "outline"> = {
  overdue: "error",
  today: "warning",
  upcoming: "default",
  none: "outline",
};

export default function DueDatesPage() {
  const router = useRouter();
  const [das, setDas] = useState<DAWithDue[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    async function load() {
      setLoading(true);
      try {
        // Fetch all non-terminal DAs
        const resp = await api.get("/api/operations/dispatch-advice?page=1&page_size=200");
        if (resp.ok) {
          const data = await resp.json();
          const items: DAWithDue[] = (data.items || []).filter(
            (da: DAWithDue) => da.due_on && da.status !== "cancelled" && da.status !== "invoiced"
          );
          // Sort by due_on ascending
          items.sort((a, b) => {
            const aDate = a.due_on ? new Date(a.due_on).getTime() : Infinity;
            const bDate = b.due_on ? new Date(b.due_on).getTime() : Infinity;
            return aDate - bDate;
          });
          setDas(items);
        } else {
          setError("Failed to load dispatch advice");
        }
      } catch {
        setError("Connection error");
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  const overdue = das.filter((da) => getDueCategory(da.due_on) === "overdue").length;
  const today = das.filter((da) => getDueCategory(da.due_on) === "today").length;
  const upcoming = das.filter((da) => getDueCategory(da.due_on) === "upcoming").length;

  const columns = [
    {
      key: "da_number",
      label: "DA No.",
      sortable: true,
      render: (row: DAWithDue) => (
        <Link
          href={`/operations/dispatch-advice/${row.id}`}
          className="font-medium transition-colors duration-150"
          style={{ color: "var(--accent)" }}
        >
          {row.da_number}
        </Link>
      ),
    },
    { key: "dispatch_to_name", label: "Customer", sortable: true },
    {
      key: "status",
      label: "Status",
      render: (row: DAWithDue) => (
        <Badge variant={STATUS_BADGE[row.status] || "default"}>
          {humanize(row.status)}
        </Badge>
      ),
    },
    {
      key: "due_on",
      label: "Due Date",
      sortable: true,
      render: (row: DAWithDue) => {
        if (!row.due_on) return "\u2014";
        const category = getDueCategory(row.due_on);
        return (
          <div className="flex items-center gap-2">
            <span style={{ color: "var(--text-primary)" }}>
              {new Date(row.due_on).toLocaleDateString()}
            </span>
            <Badge variant={dueBadgeVariant[category]}>
              {category}
            </Badge>
          </div>
        );
      },
    },
    {
      key: "total_value",
      label: "Total Value",
      className: "text-right",
      sortable: true,
      render: (row: DAWithDue) =>
        row.total_value != null ? Number(row.total_value).toLocaleString() : "\u2014",
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Due Date Report"
        subtitle="Track overdue, due today, and upcoming dispatch advice."
        breadcrumbs={[
          { label: "Operations", href: "/operations" },
          { label: "Due Dates" },
        ]}
      />

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <KpiCard title="Overdue" value={loading ? "..." : overdue} icon={AlertTriangle} />
        <KpiCard title="Due Today" value={loading ? "..." : today} icon={Clock} />
        <KpiCard title="Upcoming" value={loading ? "..." : upcoming} icon={CalendarCheck} />
      </div>

      {error && <p className="text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <DataTable
        columns={columns}
        data={das}
        loading={loading}
        emptyMessage="No DAs with due dates found"
        emptyIcon={CalendarClock}
        onRowClick={(row) => router.push(`/operations/dispatch-advice/${(row as unknown as DAWithDue).id}`)}
      />
    </div>
  );
}
