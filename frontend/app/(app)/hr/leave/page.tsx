"use client";

import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { ScopeToggle } from "@/components/ui/scope-toggle";
import { showToast } from "@/components/ui/toast";
import { humanize } from "@/lib/utils";
import { CalendarOff, Plus, Check, X, MessageSquare } from "lucide-react";
import Link from "next/link";

interface LeaveRequest {
  id: string;
  employee_name: string;
  leave_type: string;
  from_date: string;
  to_date: string;
  days: number;
  reason: string | null;
  status: string;
  created_at: string;
}

const STATUS_VARIANT: Record<string, "success" | "warning" | "error" | "default"> = {
  pending: "warning",
  approved: "success",
  rejected: "error",
  cancelled: "default",
};

const TABS = [
  { key: "", label: "All" },
  { key: "pending", label: "Pending" },
  { key: "approved", label: "Approved" },
  { key: "rejected", label: "Rejected" },
];

export default function LeaveRequestsPage() {
  const { user } = useAuth();
  const [items, setItems] = useState<LeaveRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState("");
  const [scope, setScope] = useState("team");
  const [actionLoading, setActionLoading] = useState<string | null>(null);

  function loadData() {
    setLoading(true);
    const params = new URLSearchParams();
    if (activeTab) params.set("status", activeTab);
    params.set("scope", scope);
    api
      .get(`/api/hr/leave/requests?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) setItems(unwrapList<LeaveRequest>(await resp.json()));
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    loadData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeTab, scope]);

  async function handleAction(id: string, action: "approve" | "reject" | "send_back") {
    setActionLoading(id);
    try {
      const endpoint =
        action === "approve" ? `/api/hr/leave/requests/${id}/approve`
        : action === "reject" ? `/api/hr/leave/requests/${id}/reject`
        : `/api/hr/leave/requests/${id}/send-back`;
      const body = action === "reject" ? { reason: "Rejected by manager" }
        : action === "send_back" ? { comment: "Please provide more details" }
        : {};
      const resp = await api.post(endpoint, body);
      if (resp.ok) {
        showToast(
          action === "approve" ? "Leave approved" : action === "reject" ? "Leave rejected" : "Sent back for changes",
          "success"
        );
        loadData();
      } else {
        const err = await resp.json().catch(() => ({}));
        showToast((err as Record<string, string>).detail || `Failed to ${action}`, "error");
      }
    } catch { showToast("Action failed", "error"); }
    finally { setActionLoading(null); }
  }

  const columns: Column[] = [
    { key: "employee_name", label: "Employee", sortable: true },
    { key: "leave_type", label: "Type", sortable: true },
    {
      key: "from_date",
      label: "From",
      sortable: true,
      render: (row: LeaveRequest) => new Date(row.from_date).toLocaleDateString(),
    },
    {
      key: "to_date",
      label: "To",
      render: (row: LeaveRequest) => new Date(row.to_date).toLocaleDateString(),
    },
    { key: "days", label: "Days" },
    { key: "reason", label: "Reason", className: "max-w-48 truncate" },
    {
      key: "status",
      label: "Status",
      render: (row: LeaveRequest) => (
        <Badge variant={STATUS_VARIANT[row.status] || "default"}>
          {humanize(row.status)}
        </Badge>
      ),
    },
    {
      key: "_actions",
      label: "Actions",
      render: (row: LeaveRequest) => {
        if (row.status !== "pending") return null;
        const busy = actionLoading === row.id;
        return (
          <div className="flex gap-1">
            <button onClick={(e) => { e.stopPropagation(); handleAction(row.id, "approve"); }}
              disabled={busy} className="p-1 rounded transition-colors" style={{ color: "var(--success)" }} title="Approve">
              <Check size={16} />
            </button>
            <button onClick={(e) => { e.stopPropagation(); handleAction(row.id, "reject"); }}
              disabled={busy} className="p-1 rounded transition-colors" style={{ color: "var(--error)" }} title="Reject">
              <X size={16} />
            </button>
            <button onClick={(e) => { e.stopPropagation(); handleAction(row.id, "send_back"); }}
              disabled={busy} className="p-1 rounded transition-colors" style={{ color: "var(--text-muted)" }} title="Send back for changes">
              <MessageSquare size={16} />
            </button>
          </div>
        );
      },
    },
    {
      key: "created_at",
      label: "Applied",
      render: (row: LeaveRequest) => new Date(row.created_at).toLocaleDateString(),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Leave Requests"
        breadcrumbs={[
          { label: "HR", href: "/hr" },
          { label: "Leave Requests" },
        ]}
        actions={
          <Link
            href="/hr/leave/new"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors duration-150"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Plus size={16} />
            New Request
          </Link>
        }
      />

      <div className="flex items-center justify-between mb-4">
        <ScopeToggle value={scope} onChange={setScope} showAll={user?.is_superadmin} />
      </div>

      <div
        className="flex gap-1 mb-4 border-b"
        style={{ borderColor: "var(--border-primary)" }}
      >
        {TABS.map((tab) => (
          <button
            key={tab.key}
            onClick={() => setActiveTab(tab.key)}
            className="px-4 py-2.5 text-sm font-medium border-b-2 transition-colors duration-150"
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
        emptyMessage="No leave requests found"
        emptyIcon={CalendarOff}
      />
    </div>
  );
}
