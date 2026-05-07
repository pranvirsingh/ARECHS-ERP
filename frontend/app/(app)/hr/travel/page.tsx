"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { humanize } from "@/lib/utils";
import { Plane, Plus } from "lucide-react";
import Link from "next/link";

interface TravelRequest {
  id: string;
  request_number: string;
  employee_name: string;
  destination: string;
  purpose: string;
  travel_date: string;
  return_date: string;
  estimated_cost: number;
  status: string;
  created_at: string;
}

const STATUS_VARIANT: Record<string, "success" | "warning" | "error" | "default" | "info"> = {
  draft: "default",
  pending: "warning",
  approved: "success",
  rejected: "error",
  completed: "info",
  cancelled: "default",
};

export default function TravelListPage() {
  const router = useRouter();
  const [items, setItems] = useState<TravelRequest[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get("/api/hr/travel-requests")
      .then(async (resp) => {
        if (resp.ok) setItems(unwrapList<TravelRequest>(await resp.json()));
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const formatCurrency = (val: number) =>
    new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(val);

  const columns: Column[] = [
    {
      key: "request_number",
      label: "Request #",
      sortable: true,
      render: (row: TravelRequest) => (
        <Link
          href={`/hr/travel/${row.id}`}
          className="font-medium hover:underline"
          style={{ color: "var(--accent)" }}
        >
          {row.request_number}
        </Link>
      ),
    },
    { key: "employee_name", label: "Employee", sortable: true },
    { key: "destination", label: "Destination", sortable: true },
    { key: "purpose", label: "Purpose", className: "max-w-40 truncate" },
    {
      key: "travel_date",
      label: "Travel",
      render: (row: TravelRequest) => new Date(row.travel_date).toLocaleDateString(),
    },
    {
      key: "return_date",
      label: "Return",
      render: (row: TravelRequest) => new Date(row.return_date).toLocaleDateString(),
    },
    {
      key: "estimated_cost",
      label: "Est. Cost",
      className: "text-right",
      render: (row: TravelRequest) => formatCurrency(row.estimated_cost),
    },
    {
      key: "status",
      label: "Status",
      render: (row: TravelRequest) => (
        <Badge variant={STATUS_VARIANT[row.status] || "default"}>
          {humanize(row.status)}
        </Badge>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Travel Requests"
        breadcrumbs={[
          { label: "HR", href: "/hr" },
          { label: "Travel" },
        ]}
        actions={
          <Link
            href="/hr/travel/new"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors duration-150"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Plus size={16} />
            New Travel Request
          </Link>
        }
      />

      <DataTable
        columns={columns}
        data={items}
        loading={loading}
        emptyMessage="No travel requests found"
        emptyIcon={Plane}
        onRowClick={(row) => router.push(`/hr/travel/${row.id}`)}
      />
    </div>
  );
}
