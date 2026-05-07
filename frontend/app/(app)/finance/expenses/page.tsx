"use client";

import { humanize } from "@/lib/utils";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, unwrapList } from "@/lib/api";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { ScopeToggle } from "@/components/ui/scope-toggle";
import { Receipt, Plus } from "lucide-react";
import Link from "next/link";

interface ExpenseRequest {
  id: string;
  request_number: string;
  requested_by: string;
  department: string | null;
  expense_head: string | null;
  total_amount: number;
  status: string;
  current_stage: string | null;
  created_at: string;
}

const STATUS_VARIANT: Record<string, "success" | "warning" | "error" | "default" | "info"> = {
  draft: "default",
  pending_verification: "warning",
  pending_authority: "warning",
  pending_accounts: "info",
  approved: "success",
  rejected: "error",
  paid: "success",
};

const TABS = [
  { key: "", label: "All" },
  { key: "draft", label: "Draft" },
  { key: "pending_verification", label: "Verification" },
  { key: "pending_authority", label: "Authority" },
  { key: "pending_accounts", label: "Accounts" },
  { key: "approved", label: "Approved" },
  { key: "rejected", label: "Rejected" },
];

export default function ExpenseListPage() {
  const router = useRouter();
  const { user } = useAuth();
  const [items, setItems] = useState<ExpenseRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState("");
  const [scope, setScope] = useState("team");

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams();
    if (activeTab) params.set("status", activeTab);
    params.set("scope", scope);
    api
      .get(`/api/finance/expenses?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) setItems(unwrapList<ExpenseRequest>(await resp.json()));
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [activeTab, scope]);

  const formatCurrency = (val: number) =>
    new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(val);

  const columns: Column[] = [
    {
      key: "request_number",
      label: "Request #",
      sortable: true,
      render: (row: ExpenseRequest) => (
        <Link
          href={`/finance/expenses/${row.id}`}
          className="font-medium hover:underline"
          style={{ color: "var(--accent)" }}
        >
          {row.request_number}
        </Link>
      ),
    },
    { key: "requested_by", label: "Requested By", sortable: true },
    { key: "department", label: "Department" },
    { key: "expense_head", label: "Head" },
    {
      key: "total_amount",
      label: "Amount",
      className: "text-right font-medium",
      sortable: true,
      render: (row: ExpenseRequest) => formatCurrency(row.total_amount),
    },
    {
      key: "status",
      label: "Status",
      render: (row: ExpenseRequest) => (
        <Badge variant={STATUS_VARIANT[row.status] || "default"}>
          {humanize(row.status)}
        </Badge>
      ),
    },
    {
      key: "created_at",
      label: "Date",
      sortable: true,
      render: (row: ExpenseRequest) => new Date(row.created_at).toLocaleDateString(),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Expense Requests"
        breadcrumbs={[
          { label: "Finance", href: "/finance" },
          { label: "Expenses" },
        ]}
        actions={
          <Link
            href="/finance/expenses/new"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors duration-150"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Plus size={16} />
            New Expense
          </Link>
        }
      />

      <div className="flex items-center justify-between mb-4">
        <ScopeToggle value={scope} onChange={setScope} showAll={user?.is_superadmin} />
      </div>

      <div
        className="flex gap-1 mb-4 border-b overflow-x-auto"
        style={{ borderColor: "var(--border-primary)" }}
      >
        {TABS.map((tab) => (
          <button
            key={tab.key}
            onClick={() => setActiveTab(tab.key)}
            className="px-4 py-2.5 text-sm font-medium border-b-2 transition-colors duration-150 whitespace-nowrap"
            style={{
              borderColor: activeTab === tab.key ? "var(--accent)" : "transparent",
              color: activeTab === tab.key ? "var(--accent)" : "var(--text-muted)",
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
        emptyMessage="No expense requests found"
        emptyIcon={Receipt}
        onRowClick={(row) => router.push(`/finance/expenses/${row.id}`)}
      />
    </div>
  );
}
