"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { TallyPdfButton } from "@/components/ui/tally-pdf-button";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { DataTable } from "@/components/ui/data-table";
import { StatusTimeline } from "@/components/ui/status-timeline";
import { Modal } from "@/components/ui/modal";
import { showToast } from "@/components/ui/toast";
import { Skeleton } from "@/components/ui/loading";
import {
  ShoppingCart,
  Send,
  CheckCircle,
  Truck,
  FileText,
  ExternalLink,
} from "lucide-react";

interface PODetail {
  id: string;
  po_number: string;
  po_date: string;
  vendor_id: string;
  vendor_name: string | null;
  vendor_company: string | null;
  indent_id: string | null;
  indent_no: string | null;
  total_amount: string | null;
  status: string;
  department: string | null;
  category: string | null;
  credit_period: number | null;
  terms_and_conditions: string | null;
  doer_name: string | null;
  comparative_path: string | null;
  technical_assessment_path: string | null;
  coa_path: string | null;
  created_at: string | null;
  items: POItem[];
}

interface POItem {
  id: string;
  item_description: string;
  quantity: number;
  unit_price: number | null;
  uom: string | null;
  expected_delivery: string | null;
  remark: string | null;
}

const STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  draft: "default",
  submitted: "info",
  pending_approval: "warning",
  approved: "success",
  partially_received: "warning",
  completed: "success",
  cancelled: "error",
};

const TIMELINE_STEPS = ["draft", "submitted", "approved", "partially_received", "completed"];

function getTimelineSteps(currentStatus: string) {
  const currentIdx = TIMELINE_STEPS.indexOf(currentStatus);
  return TIMELINE_STEPS.map((step, idx) => ({
    label: step.replace(/_/g, " "),
    status: (idx < currentIdx ? "completed" : idx === currentIdx ? "active" : "pending") as "completed" | "active" | "pending",
  }));
}

export default function PODetailPage() {
  const params = useParams();
  const id = params.id as string;

  const [po, setPo] = useState<PODetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [confirmModal, setConfirmModal] = useState<{ action: string; title: string; message: string } | null>(null);

  useEffect(() => {
    async function load() {
      try {
        const resp = await api.get(`/api/procurement/purchase-orders/${id}`);
        if (resp.ok) {
          setPo(await resp.json());
        } else {
          showToast("Failed to load purchase order", "error");
        }
      } catch {
        showToast("Failed to load purchase order", "error");
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [id]);

  async function handleAction(action: string) {
    setActionLoading(true);
    setConfirmModal(null);
    try {
      const newStatus = action === "submit" ? "submitted" : "approved";
      const resp = await api.put(`/api/procurement/purchase-orders/${id}/status`, { status: newStatus });
      if (resp.ok) {
        showToast(action === "submit" ? "PO submitted" : "PO approved", "success");
        const reloadResp = await api.get(`/api/procurement/purchase-orders/${id}`);
        if (reloadResp.ok) setPo(await reloadResp.json());
      } else {
        const body = await resp.json().catch(() => null);
        showToast(body?.detail || "Action failed", "error");
      }
    } catch {
      showToast("Action failed", "error");
    } finally {
      setActionLoading(false);
    }
  }

  const itemColumns = [
    { key: "item_description", label: "Description", sortable: true },
    { key: "quantity", label: "Qty", sortable: true },
    {
      key: "unit_price",
      label: "Unit Price",
      sortable: true,
      render: (row: Record<string, unknown>) =>
        row.unit_price != null ? `INR ${Number(row.unit_price).toLocaleString()}` : "\u2014",
    },
    {
      key: "line_total",
      label: "Line Total",
      render: (row: Record<string, unknown>) => {
        const qty = Number(row.quantity) || 0;
        const price = Number(row.unit_price) || 0;
        return qty * price > 0 ? `INR ${(qty * price).toLocaleString()}` : "\u2014";
      },
    },
    { key: "uom", label: "UOM" },
    { key: "expected_delivery", label: "Expected Delivery" },
    { key: "remark", label: "Remark" },
  ];

  const documents = [
    { label: "Comparative Sheet", path: po?.comparative_path },
    { label: "Technical Assessment", path: po?.technical_assessment_path },
    { label: "COA", path: po?.coa_path },
  ].filter((d) => d.path);

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-4 w-96" />
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {Array.from({ length: 8 }).map((_, i) => <Skeleton key={i} className="h-16" />)}
        </div>
      </div>
    );
  }

  if (!po) {
    return (
      <div className="py-16 text-center" style={{ color: "var(--text-muted)" }}>
        Purchase order not found.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={`PO ${po.po_number}`}
        subtitle={`Date: ${po.po_date} | Vendor: ${po.vendor_company || po.vendor_name || "N/A"}`}
        breadcrumbs={[
          { label: "Procurement", href: "/procurement" },
          { label: "Purchase Orders", href: "/procurement/purchase-orders" },
          { label: po.po_number },
        ]}
        actions={
          <div className="flex items-center gap-2">
            <TallyPdfButton table="proc_purchase_order" arechsId={po.id} filenameHint={`PO-${po.po_number}`} />
            {po.status === "draft" && (
              <button
                onClick={() => setConfirmModal({ action: "submit", title: "Submit PO", message: "Submit this purchase order for approval?" })}
                disabled={actionLoading}
                className="flex items-center gap-1.5 px-3 py-2 text-sm font-medium rounded-lg transition-colors disabled:opacity-50"
                style={{ background: "var(--info-bg)", color: "var(--info)" }}
              >
                <Send size={14} /> Submit
              </button>
            )}
            {(po.status === "submitted" || po.status === "pending_approval") && (
              <button
                onClick={() => setConfirmModal({ action: "approve", title: "Approve PO", message: "Approve this purchase order?" })}
                disabled={actionLoading}
                className="flex items-center gap-1.5 px-3 py-2 text-sm font-medium rounded-lg transition-colors disabled:opacity-50"
                style={{ background: "var(--success-bg)", color: "var(--success)" }}
              >
                <CheckCircle size={14} /> Approve
              </button>
            )}
            {po.status === "approved" && (
              <Link
                href={`/procurement/purchase-orders/${id}/follow-up`}
                className="flex items-center gap-1.5 px-3 py-2 text-sm font-medium rounded-lg transition-colors"
                style={{ background: "var(--warning-bg)", color: "var(--warning)" }}
              >
                <Truck size={14} /> Follow Up
              </Link>
            )}
          </div>
        }
      />

      {/* Status Timeline */}
      <Card>
        <CardContent className="p-5">
          <StatusTimeline steps={getTimelineSteps(po.status)} />
        </CardContent>
      </Card>

      {/* Info Grid */}
      <Card>
        <CardContent className="p-5">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Status</p>
              <div className="mt-1">
                <Badge variant={STATUS_VARIANT[po.status] || "default"}>
                  {po.status.replace(/_/g, " ")}
                </Badge>
              </div>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Total Amount</p>
              <p className="mt-1 font-medium" style={{ color: "var(--accent)" }}>
                {po.total_amount ? `INR ${Number(po.total_amount).toLocaleString()}` : "\u2014"}
              </p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Department</p>
              <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{po.department || "\u2014"}</p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Category</p>
              <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{po.category?.replace(/_/g, " ") || "\u2014"}</p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Credit Period</p>
              <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{po.credit_period ? `${po.credit_period} days` : "\u2014"}</p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Doer</p>
              <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{po.doer_name || "\u2014"}</p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Linked Indent</p>
              {po.indent_id ? (
                <Link
                  href={`/procurement/indents/${po.indent_id}`}
                  className="mt-1 inline-block text-sm font-medium transition-colors hover:underline"
                  style={{ color: "var(--accent)" }}
                >
                  {po.indent_no || "View"}
                </Link>
              ) : (
                <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{"\u2014"}</p>
              )}
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Vendor</p>
              {po.vendor_id ? (
                <Link
                  href={`/procurement/vendors/${po.vendor_id}`}
                  className="mt-1 inline-block text-sm font-medium transition-colors hover:underline"
                  style={{ color: "var(--accent)" }}
                >
                  {po.vendor_company || po.vendor_name || "View"}
                </Link>
              ) : (
                <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{"\u2014"}</p>
              )}
            </div>
          </div>
          {po.terms_and_conditions && (
            <div className="mt-4 pt-4 border-t" style={{ borderColor: "var(--border-primary)" }}>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Terms & Conditions</p>
              <p className="mt-1 text-sm whitespace-pre-wrap" style={{ color: "var(--text-secondary)" }}>{po.terms_and_conditions}</p>
            </div>
          )}
        </CardContent>
      </Card>

      {/* PO Items */}
      <div>
        <h2 className="text-sm font-semibold mb-3" style={{ color: "var(--text-primary)" }}>PO Items</h2>
        <DataTable
          columns={itemColumns}
          data={(po.items || [])}
          emptyMessage="No items"
          emptyIcon={ShoppingCart}
        />
      </div>

      {/* Documents */}
      {documents.length > 0 && (
        <Card>
          <CardContent className="p-5">
            <h2 className="text-sm font-semibold mb-3" style={{ color: "var(--text-primary)" }}>Documents</h2>
            <div className="space-y-2">
              {documents.map((doc) => (
                <div
                  key={doc.label}
                  className="flex items-center gap-3 p-3 rounded-lg"
                  style={{ background: "var(--bg-elevated)" }}
                >
                  <FileText size={16} style={{ color: "var(--text-muted)" }} />
                  <span className="text-sm font-medium flex-1" style={{ color: "var(--text-primary)" }}>{doc.label}</span>
                  <a
                    href={doc.path!}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="flex items-center gap-1 text-xs transition-colors hover:underline"
                    style={{ color: "var(--accent)" }}
                  >
                    <ExternalLink size={12} /> Open
                  </a>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {/* Confirm Modal */}
      <Modal
        open={!!confirmModal}
        onClose={() => setConfirmModal(null)}
        title={confirmModal?.title || ""}
        footer={
          <>
            <button
              onClick={() => setConfirmModal(null)}
              className="px-3 py-2 text-sm rounded-lg transition-colors"
              style={{ color: "var(--text-muted)", background: "var(--bg-elevated)" }}
            >
              Cancel
            </button>
            <button
              onClick={() => confirmModal && handleAction(confirmModal.action)}
              disabled={actionLoading}
              className="px-3 py-2 text-sm font-medium rounded-lg transition-colors disabled:opacity-50"
              style={{ background: "var(--accent)", color: "#fff" }}
            >
              {actionLoading ? "Processing..." : "Confirm"}
            </button>
          </>
        }
      >
        <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
          {confirmModal?.message}
        </p>
      </Modal>
    </div>
  );
}
