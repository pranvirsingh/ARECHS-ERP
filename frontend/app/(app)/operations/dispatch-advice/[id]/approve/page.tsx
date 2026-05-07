"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { showToast } from "@/components/ui/toast";
import { Skeleton } from "@/components/ui/loading";
import { EmptyState } from "@/components/ui/empty-state";
import { CheckCircle, Package, X } from "lucide-react";

interface DA {
  id: string;
  da_number: string;
  status: string;
  da_date: string;
  dispatch_to_name: string | null;
  dispatch_to_city: string | null;
  total_value: number | null;
  remarks: string | null;
  line_items: { description_of_goods: string | null; quantity: number | null }[];
}

const inputCls = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors duration-150";
const inputStyle: React.CSSProperties = {
  background: "var(--bg-card)",
  borderColor: "var(--border-primary)",
  color: "var(--text-primary)",
};
const labelCls = "block text-xs font-medium uppercase tracking-wider mb-1";
const labelStyle: React.CSSProperties = { color: "var(--text-muted)" };

export default function DAApprovePage() {
  const params = useParams();
  const router = useRouter();
  const daId = params.id as string;

  const [da, setDa] = useState<DA | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [approvalForm, setApprovalForm] = useState({
    is_fg_in_stock: false,
    approved_qty: "",
    estimated_dispatch_date: "",
    remarks: "",
  });

  useEffect(() => {
    async function load() {
      try {
        const resp = await api.get(`/api/operations/dispatch-advice/${daId}`);
        if (resp.ok) {
          setDa(await resp.json());
        }
      } catch {
        // handled by null da
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [daId]);

  async function handleApprove(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      const payload = {
        is_fg_in_stock: approvalForm.is_fg_in_stock,
        approved_qty: approvalForm.approved_qty ? Number(approvalForm.approved_qty) : null,
        estimated_dispatch_date: approvalForm.estimated_dispatch_date || null,
        remarks: approvalForm.remarks || null,
      };
      const resp = await api.post(`/api/operations/dispatch-advice/${daId}/factory-approve`, payload);
      if (resp.ok) {
        showToast("Factory approval confirmed", "success");
        router.push(`/operations/dispatch-advice/${daId}`);
      } else {
        const errData = await resp.json().catch(() => null);
        showToast(errData?.detail || "Approval failed", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-48 w-full" />
      </div>
    );
  }

  if (!da) {
    return <EmptyState icon={Package} title="Dispatch advice not found" />;
  }

  if (da.status !== "pending_approval") {
    return (
      <EmptyState
        icon={Package}
        title="This DA is not pending approval"
        description={`Current status: ${da.status.replace(/_/g, " ")}`}
        action={
          <button
            onClick={() => router.push(`/operations/dispatch-advice/${daId}`)}
            className="text-sm px-4 py-2 rounded-lg"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            Back to DA
          </button>
        }
      />
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Factory Approval"
        subtitle={`Approve dispatch advice ${da.da_number}`}
        breadcrumbs={[
          { label: "Operations", href: "/operations" },
          { label: "Dispatch Advice", href: "/operations/dispatch-advice" },
          { label: da.da_number, href: `/operations/dispatch-advice/${daId}` },
          { label: "Approve" },
        ]}
      />

      {/* DA Summary Card */}
      <Card>
        <CardHeader>
          <CardTitle>DA Summary</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
            <div>
              <dt className="text-xs uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>DA Number</dt>
              <dd className="mt-0.5 font-medium" style={{ color: "var(--text-primary)" }}>{da.da_number}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Customer</dt>
              <dd className="mt-0.5" style={{ color: "var(--text-primary)" }}>{da.dispatch_to_name || "\u2014"}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>City</dt>
              <dd className="mt-0.5" style={{ color: "var(--text-primary)" }}>{da.dispatch_to_city || "\u2014"}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>DA Date</dt>
              <dd className="mt-0.5" style={{ color: "var(--text-primary)" }}>{new Date(da.da_date).toLocaleDateString()}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Total Value</dt>
              <dd className="mt-0.5 font-medium" style={{ color: "var(--text-primary)" }}>
                {da.total_value != null ? Number(da.total_value).toLocaleString() : "\u2014"}
              </dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Status</dt>
              <dd className="mt-0.5"><Badge variant="warning">pending approval</Badge></dd>
            </div>
            <div className="md:col-span-3">
              <dt className="text-xs uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Items</dt>
              <dd className="mt-0.5" style={{ color: "var(--text-primary)" }}>
                {da.line_items.length > 0
                  ? da.line_items.map((li, i) => `${li.description_of_goods || "Item"} (x${li.quantity || 0})`).join(", ")
                  : "No items"}
              </dd>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Approval Form */}
      <form onSubmit={handleApprove}>
        <Card>
          <CardHeader>
            <CardTitle>Approval Details</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <label className="flex items-center gap-2 text-sm" style={{ color: "var(--text-primary)" }}>
                <input
                  type="checkbox"
                  checked={approvalForm.is_fg_in_stock}
                  onChange={(e) => setApprovalForm((f) => ({ ...f, is_fg_in_stock: e.target.checked }))}
                  className="rounded"
                />
                FG in Stock
              </label>
              <div>
                <label className={labelCls} style={labelStyle}>Approved Qty</label>
                <input
                  type="number"
                  value={approvalForm.approved_qty}
                  onChange={(e) => setApprovalForm((f) => ({ ...f, approved_qty: e.target.value }))}
                  className={inputCls}
                  style={inputStyle}
                />
              </div>
              <div>
                <label className={labelCls} style={labelStyle}>Estimated Dispatch Date</label>
                <input
                  type="date"
                  value={approvalForm.estimated_dispatch_date}
                  onChange={(e) => setApprovalForm((f) => ({ ...f, estimated_dispatch_date: e.target.value }))}
                  className={inputCls}
                  style={inputStyle}
                />
              </div>
              <div>
                <label className={labelCls} style={labelStyle}>Remarks</label>
                <input
                  type="text"
                  value={approvalForm.remarks}
                  onChange={(e) => setApprovalForm((f) => ({ ...f, remarks: e.target.value }))}
                  className={inputCls}
                  style={inputStyle}
                />
              </div>
            </div>
          </CardContent>
        </Card>

        <div className="flex gap-3 mt-6">
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 text-white text-sm font-medium px-4 py-2 rounded-lg disabled:opacity-50 transition-colors duration-150"
            style={{ background: "var(--info)" }}
          >
            <CheckCircle size={14} />
            {saving ? "Approving..." : "Confirm Approval"}
          </button>
          <button
            type="button"
            onClick={() => router.push(`/operations/dispatch-advice/${daId}`)}
            className="inline-flex items-center gap-2 border text-sm px-4 py-2 rounded-lg transition-colors duration-150"
            style={{ background: "var(--bg-card)", borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
          >
            <X size={16} /> Cancel
          </button>
        </div>
      </form>
    </div>
  );
}
