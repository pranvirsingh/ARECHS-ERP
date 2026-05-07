"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { TallyPdfButton } from "@/components/ui/tally-pdf-button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { StatusTimeline } from "@/components/ui/status-timeline";
import { DataTable } from "@/components/ui/data-table";
import { Modal } from "@/components/ui/modal";
import { showToast } from "@/components/ui/toast";
import { Skeleton } from "@/components/ui/loading";
import { EmptyState } from "@/components/ui/empty-state";
import {
  Send,
  CheckCircle,
  Truck,
  XCircle,
  Download,
  Package,
  Pencil,
  Bell,
  ClipboardCheck,
  MessageSquare,
} from "lucide-react";

interface LineItem {
  id: string;
  line_number: number;
  product_id: string | null;
  description_of_goods: string | null;
  packing: string | null;
  quantity: number | null;
  rate: number | null;
  basic_value: number | null;
  amount_charged_to_customer: number | null;
}

interface DA {
  id: string;
  da_number: string;
  status: string;
  da_date: string;
  da_type?: string | null;
  dispatch_to_customer_code?: string | null;
  dispatch_to_name: string | null;
  dispatch_to_address?: string | null;
  dispatch_to_city?: string | null;
  dispatch_to_country?: string | null;
  invoice_to_customer_code?: string | null;
  invoice_to_name: string | null;
  invoice_to_address?: string | null;
  invoice_to_city?: string | null;
  terms_of_payment?: string | null;
  terms_of_delivery?: string | null;
  buyers_reference?: string | null;
  po_date?: string | null;
  dispatch_through?: string | null;
  destination?: string | null;
  lr_basis?: string | null;
  delivery_basis?: string | null;
  remarks?: string | null;
  due_on?: string | null;
  dispatch_by_date?: string | null;
  total_value: number | null;
  factory_approved: boolean;
  line_items: LineItem[];
  created_at: string;
  created_by: string | null;
}

const STATUS_BADGE: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  draft: "default",
  pending_approval: "warning",
  factory_approved: "info",
  dispatched: "success",
  invoiced: "success",
  cancelled: "error",
};

const STATUS_STEPS = ["draft", "pending_approval", "factory_approved", "dispatched", "invoiced"];

const lineItemColumns = [
  { key: "line_number", label: "#" },
  { key: "product_id", label: "Product ID" },
  { key: "description_of_goods", label: "Description" },
  { key: "packing", label: "Packing" },
  {
    key: "quantity",
    label: "Qty",
    className: "text-right",
    render: (row: LineItem) => (row.quantity != null ? Number(row.quantity).toLocaleString() : "\u2014"),
  },
  {
    key: "rate",
    label: "Rate",
    className: "text-right",
    render: (row: LineItem) => (row.rate != null ? Number(row.rate).toLocaleString() : "\u2014"),
  },
  {
    key: "basic_value",
    label: "Basic Value",
    className: "text-right",
    render: (row: LineItem) => (row.basic_value != null ? Number(row.basic_value).toLocaleString() : "\u2014"),
  },
  {
    key: "amount_charged_to_customer",
    label: "Amount Charged",
    className: "text-right",
    render: (row: LineItem) =>
      row.amount_charged_to_customer != null
        ? Number(row.amount_charged_to_customer).toLocaleString()
        : "\u2014",
  },
];

function DetailRow({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex justify-between text-sm">
      <dt style={{ color: "var(--text-muted)" }}>{label}</dt>
      <dd style={{ color: "var(--text-primary)" }}>{value || "\u2014"}</dd>
    </div>
  );
}

export default function DADetailPage() {
  const params = useParams();
  const router = useRouter();
  const daId = params.id as string;

  const [da, setDa] = useState<DA | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionLoading, setActionLoading] = useState(false);
  const [showCancelModal, setShowCancelModal] = useState(false);
  const [cancelRemark, setCancelRemark] = useState("");

  useEffect(() => {
    async function load() {
      try {
        const resp = await api.get(`/api/operations/dispatch-advice/${daId}`);
        if (resp.ok) {
          setDa(await resp.json());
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
  }, [daId]);

  async function reload() {
    const resp = await api.get(`/api/operations/dispatch-advice/${daId}`);
    if (resp.ok) setDa(await resp.json());
  }

  async function handleSubmitForApproval() {
    setActionLoading(true);
    try {
      const resp = await api.post(`/api/operations/dispatch-advice/${daId}/submit`, {});
      if (resp.ok) {
        showToast("Submitted for approval", "success");
        await reload();
      } else {
        const errData = await resp.json().catch(() => null);
        showToast(errData?.detail || "Failed to submit", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setActionLoading(false);
    }
  }

  async function handleCancel() {
    if (!cancelRemark.trim()) {
      showToast("Cancellation remark is required", "warning");
      return;
    }
    setActionLoading(true);
    try {
      const resp = await api.post(
        `/api/operations/dispatch-advice/${daId}/cancel?remark=${encodeURIComponent(cancelRemark)}`,
        {}
      );
      if (resp.ok) {
        setShowCancelModal(false);
        showToast("DA cancelled", "success");
        await reload();
      } else {
        const errData = await resp.json().catch(() => null);
        showToast(errData?.detail || "Failed to cancel DA", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setActionLoading(false);
    }
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-16 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  if (error || !da) {
    return (
      <EmptyState
        icon={Package}
        title={error || "Dispatch advice not found"}
        action={
          <button
            onClick={() => router.push("/operations/dispatch-advice")}
            className="text-sm px-4 py-2 rounded-lg"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            Back to list
          </button>
        }
      />
    );
  }

  const currentStepIdx = STATUS_STEPS.indexOf(da.status);
  const timelineSteps = STATUS_STEPS.map((step, idx) => ({
    label: step.replace(/_/g, " "),
    status: (idx < currentStepIdx ? "completed" : idx === currentStepIdx ? "active" : "pending") as
      | "completed"
      | "active"
      | "pending",
  }));

  const btnStyle: React.CSSProperties = {
    background: "var(--accent)",
    color: "#fff",
  };

  const secondaryBtnStyle: React.CSSProperties = {
    background: "var(--bg-card)",
    borderColor: "var(--border-primary)",
    color: "var(--text-secondary)",
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={da.da_number}
        subtitle={`Created ${new Date(da.created_at).toLocaleDateString()} | DA Date: ${new Date(da.da_date).toLocaleDateString()}`}
        breadcrumbs={[
          { label: "Operations", href: "/operations" },
          { label: "Dispatch Advice", href: "/operations/dispatch-advice" },
          { label: da.da_number },
        ]}
        actions={
          <div className="flex items-center gap-2">
            <TallyPdfButton table="ops_dispatch_advice" arechsId={da.id} filenameHint={`DA-${da.da_number}`} />
            <Badge variant={STATUS_BADGE[da.status] || "default"}>
              {da.status.replace(/_/g, " ")}
            </Badge>
          </div>
        }
      />

      {da.status !== "cancelled" && (
        <Card>
          <CardContent className="p-4">
            <StatusTimeline steps={timelineSteps} />
          </CardContent>
        </Card>
      )}

      {/* Action Buttons */}
      <div className="flex gap-3 flex-wrap">
        {da.status === "draft" && (
          <>
            <button
              onClick={handleSubmitForApproval}
              disabled={actionLoading}
              className="inline-flex items-center gap-2 text-sm font-medium px-4 py-2 rounded-lg disabled:opacity-50 transition-colors duration-150"
              style={btnStyle}
            >
              <Send size={14} />
              {actionLoading ? "Submitting..." : "Submit for Approval"}
            </button>
            <Link
              href={`/operations/dispatch-advice/${daId}/edit`}
              className="inline-flex items-center gap-2 border text-sm px-4 py-2 rounded-lg transition-colors duration-150"
              style={secondaryBtnStyle}
            >
              <Pencil size={14} />
              Edit
            </Link>
          </>
        )}
        {da.status === "pending_approval" && (
          <Link
            href={`/operations/dispatch-advice/${daId}/approve`}
            className="inline-flex items-center gap-2 text-sm font-medium px-4 py-2 rounded-lg transition-colors duration-150"
            style={{ background: "var(--info)", color: "#fff" }}
          >
            <CheckCircle size={14} />
            Factory Approve
          </Link>
        )}
        {da.status === "factory_approved" && (
          <Link
            href={`/operations/dispatch-advice/${daId}/dispatch`}
            className="inline-flex items-center gap-2 text-sm font-medium px-4 py-2 rounded-lg transition-colors duration-150"
            style={{ background: "var(--success)", color: "#fff" }}
          >
            <Truck size={14} />
            Record Dispatch
          </Link>
        )}
        {da.status === "dispatched" && (
          <>
            <Link
              href={`/operations/dispatch-advice/${daId}/follow-up`}
              className="inline-flex items-center gap-2 border text-sm px-4 py-2 rounded-lg transition-colors duration-150"
              style={secondaryBtnStyle}
            >
              <MessageSquare size={14} />
              Follow Up
            </Link>
            <Link
              href={`/operations/dispatch-advice/${daId}/notify`}
              className="inline-flex items-center gap-2 border text-sm px-4 py-2 rounded-lg transition-colors duration-150"
              style={secondaryBtnStyle}
            >
              <Bell size={14} />
              Notify Customer
            </Link>
          </>
        )}
        {da.status !== "cancelled" && da.status !== "invoiced" && (
          <button
            onClick={() => setShowCancelModal(true)}
            className="inline-flex items-center gap-2 text-sm font-medium px-4 py-2 rounded-lg transition-colors duration-150"
            style={{ background: "var(--error-bg)", color: "var(--error)" }}
          >
            <XCircle size={14} />
            Cancel DA
          </button>
        )}
        <a
          href={`/api/operations/dispatch-advice/${daId}/pdf`}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-2 border text-sm px-4 py-2 rounded-lg transition-colors duration-150"
          style={secondaryBtnStyle}
        >
          <Download size={14} />
          Download PDF
        </a>
      </div>

      {/* Cancel Modal */}
      <Modal
        open={showCancelModal}
        onClose={() => setShowCancelModal(false)}
        title="Cancel Dispatch Advice"
        footer={
          <>
            <button
              onClick={() => setShowCancelModal(false)}
              className="border text-sm px-4 py-2 rounded-lg transition-colors duration-150"
              style={secondaryBtnStyle}
            >
              Go Back
            </button>
            <button
              onClick={handleCancel}
              disabled={actionLoading}
              className="inline-flex items-center gap-2 text-sm font-medium px-4 py-2 rounded-lg disabled:opacity-50 transition-colors duration-150"
              style={{ background: "var(--error)", color: "#fff" }}
            >
              <XCircle size={14} />
              {actionLoading ? "Cancelling..." : "Confirm Cancel"}
            </button>
          </>
        }
      >
        <div>
          <label
            className="block text-xs font-medium uppercase tracking-wider mb-1"
            style={{ color: "var(--text-muted)" }}
          >
            Cancellation Remark (required)
          </label>
          <textarea
            value={cancelRemark}
            onChange={(e) => setCancelRemark(e.target.value)}
            rows={3}
            className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
            style={{
              background: "var(--bg-card)",
              borderColor: "var(--border-primary)",
              color: "var(--text-primary)",
            }}
          />
        </div>
      </Modal>

      {/* DA Details */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <CardTitle>Dispatch To</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="space-y-2.5">
              <DetailRow label="Customer Code" value={da.dispatch_to_customer_code} />
              <DetailRow label="Name" value={da.dispatch_to_name} />
              <DetailRow label="Address" value={da.dispatch_to_address} />
              <DetailRow label="City" value={da.dispatch_to_city} />
              <DetailRow label="Country" value={da.dispatch_to_country} />
            </dl>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Invoice To</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="space-y-2.5">
              <DetailRow label="Customer Code" value={da.invoice_to_customer_code} />
              <DetailRow label="Name" value={da.invoice_to_name} />
              <DetailRow label="Address" value={da.invoice_to_address} />
              <DetailRow label="City" value={da.invoice_to_city} />
            </dl>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Commercial</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="space-y-2.5">
              <DetailRow label="Terms of Payment" value={da.terms_of_payment} />
              <DetailRow label="Terms of Delivery" value={da.terms_of_delivery} />
              <DetailRow label="Buyer's Reference" value={da.buyers_reference} />
              <DetailRow label="PO Date" value={da.po_date ? new Date(da.po_date).toLocaleDateString() : null} />
            </dl>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Transport</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="space-y-2.5">
              <DetailRow label="Dispatch Through" value={da.dispatch_through} />
              <DetailRow label="Destination" value={da.destination} />
              <DetailRow label="LR Basis" value={da.lr_basis} />
              <DetailRow label="Delivery Basis" value={da.delivery_basis} />
            </dl>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Other</CardTitle>
        </CardHeader>
        <CardContent>
          <dl className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
            <div>
              <dt className="text-xs uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>DA Type</dt>
              <dd className="mt-0.5" style={{ color: "var(--text-primary)" }}>{da.da_type || "\u2014"}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Due On</dt>
              <dd className="mt-0.5" style={{ color: "var(--text-primary)" }}>{da.due_on ? new Date(da.due_on).toLocaleDateString() : "\u2014"}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Dispatch By</dt>
              <dd className="mt-0.5" style={{ color: "var(--text-primary)" }}>{da.dispatch_by_date ? new Date(da.dispatch_by_date).toLocaleDateString() : "\u2014"}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Total Value</dt>
              <dd className="mt-0.5 font-medium" style={{ color: "var(--text-primary)" }}>{da.total_value != null ? Number(da.total_value).toLocaleString() : "\u2014"}</dd>
            </div>
            <div className="md:col-span-2">
              <dt className="text-xs uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Remarks</dt>
              <dd className="mt-0.5" style={{ color: "var(--text-primary)" }}>{da.remarks || "\u2014"}</dd>
            </div>
          </dl>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Line Items</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <DataTable
            columns={lineItemColumns}
            data={da.line_items || []}
            emptyMessage="No line items"
            emptyIcon={Package}
          />
        </CardContent>
      </Card>
    </div>
  );
}
