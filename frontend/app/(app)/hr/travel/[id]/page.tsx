"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { showToast } from "@/components/ui/toast";
import { Plane, MapPin, Receipt } from "lucide-react";

interface TravelPlanItem {
  date: string;
  from_city: string;
  to_city: string;
  mode: string;
}

interface ExpenseItem {
  description: string;
  amount: number;
  category: string;
}

interface TravelDetail {
  id: string;
  request_number: string;
  employee_name: string;
  destination: string;
  purpose: string;
  travel_date: string;
  return_date: string;
  estimated_cost: number;
  status: string;
  notes: string | null;
  travel_plan: TravelPlanItem[];
  estimated_expenses: ExpenseItem[];
  created_at: string;
}

const STATUS_VARIANT: Record<string, "success" | "warning" | "error" | "default" | "info"> = {
  draft: "default",
  pending: "warning",
  approved: "success",
  rejected: "error",
  completed: "info",
};

export default function TravelDetailPage() {
  const { id } = useParams();
  const [data, setData] = useState<TravelDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [acting, setActing] = useState(false);

  const fetchData = () => {
    setLoading(true);
    api
      .get(`/api/hr/travel-requests/${id}`)
      .then(async (resp) => {
        if (resp.ok) setData(await resp.json());
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => { fetchData(); }, [id]);

  const handleAction = async (action: string) => {
    setActing(true);
    try {
      const resp = await api.post(`/api/hr/travel-requests/${id}/${action}`, {});
      if (resp.ok) {
        showToast("Status updated", "success");
        fetchData();
      } else {
        showToast("Action failed", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setActing(false);
    }
  };

  if (loading || !data) {
    return (
      <div className="flex items-center justify-center py-20">
        <p style={{ color: "var(--text-muted)" }}>Loading...</p>
      </div>
    );
  }

  const formatCurrency = (val: number) =>
    new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(val);

  const planColumns: Column[] = [
    { key: "date", label: "Date", render: (r: TravelPlanItem) => r.date ? new Date(r.date).toLocaleDateString() : null },
    { key: "from_city", label: "From" },
    { key: "to_city", label: "To" },
    {
      key: "mode",
      label: "Mode",
      render: (r: TravelPlanItem) => (
        <Badge variant="outline">{r.mode}</Badge>
      ),
    },
  ];

  const expenseColumns: Column[] = [
    { key: "description", label: "Description" },
    {
      key: "category",
      label: "Category",
      render: (r: ExpenseItem) => (
        <Badge variant="default">{r.category}</Badge>
      ),
    },
    {
      key: "amount",
      label: "Amount",
      className: "text-right",
      render: (r: ExpenseItem) => formatCurrency(r.amount),
    },
  ];

  return (
    <div>
      <PageHeader
        title={`Travel: ${data.request_number}`}
        subtitle={`${data.employee_name} to ${data.destination}`}
        breadcrumbs={[
          { label: "HR", href: "/hr" },
          { label: "Travel", href: "/hr/travel" },
          { label: data.request_number },
        ]}
        actions={
          <div className="flex items-center gap-2">
            <Badge variant={STATUS_VARIANT[data.status] || "default"}>
              {data.status}
            </Badge>
            {data.status === "pending" && (
              <>
                <button
                  onClick={() => handleAction("approve")}
                  disabled={acting}
                  className="px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
                  style={{ background: "var(--success)", color: "#fff" }}
                >
                  Approve
                </button>
                <button
                  onClick={() => handleAction("reject")}
                  disabled={acting}
                  className="px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
                  style={{ background: "var(--error)", color: "#fff" }}
                >
                  Reject
                </button>
              </>
            )}
          </div>
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 mb-6">
        <Card>
          <CardHeader><CardTitle>Trip Info</CardTitle></CardHeader>
          <CardContent>
            <dl className="space-y-2 text-sm">
              {[
                ["Purpose", data.purpose],
                ["Travel Date", new Date(data.travel_date).toLocaleDateString()],
                ["Return Date", new Date(data.return_date).toLocaleDateString()],
                ["Estimated Cost", formatCurrency(data.estimated_cost)],
                ["Created", new Date(data.created_at).toLocaleDateString()],
              ].map(([label, value]) => (
                <div key={label as string} className="flex justify-between">
                  <dt style={{ color: "var(--text-muted)" }}>{label}</dt>
                  <dd className="font-medium" style={{ color: "var(--text-primary)" }}>{value || "\u2014"}</dd>
                </div>
              ))}
            </dl>
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader><CardTitle>Notes</CardTitle></CardHeader>
          <CardContent>
            <p className="text-sm whitespace-pre-wrap" style={{ color: "var(--text-secondary)" }}>
              {data.notes || "No notes"}
            </p>
          </CardContent>
        </Card>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card>
          <CardHeader><CardTitle>Travel Plan</CardTitle></CardHeader>
          <CardContent className="p-0">
            <DataTable
              columns={planColumns}
              data={data.travel_plan || []}
              emptyMessage="No travel plan"
              emptyIcon={MapPin}
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Estimated Expenses</CardTitle></CardHeader>
          <CardContent className="p-0">
            <DataTable
              columns={expenseColumns}
              data={data.estimated_expenses || []}
              emptyMessage="No expenses listed"
              emptyIcon={Receipt}
            />
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
