"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { TallyPdfButton } from "@/components/ui/tally-pdf-button";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Modal } from "@/components/ui/modal";
import { showToast } from "@/components/ui/toast";
import { Skeleton } from "@/components/ui/loading";
import {
  Receipt,
  CheckCircle,
  XCircle,
  AlertCircle,
  Check,
  X,
} from "lucide-react";

interface BillDetail {
  id: string;
  po_number: string | null;
  vendor_name: string | null;
  invoice_number: string | null;
  invoice_date: string | null;
  bill_status: string;
  basic_amount: string | null;
  gst_amount: string | null;
  other_charges: string | null;
  final_payable_amount: string | null;
  doer_name: string | null;
  remark: string | null;
  created_at: string | null;
  // Checklist fields
  has_invoice_copy: boolean;
  po_rate_matched: boolean;
  has_indent_copy: boolean;
  tally_entry_done: boolean;
  advance_adjusted: boolean;
  debit_note_checked: boolean;
  gst_hold_checked: boolean;
  retention_applied: boolean;
  grn_status_verified: boolean;
}

const STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  pending: "warning",
  approved: "success",
  rejected: "error",
  on_hold: "warning",
  paid: "info",
};

interface ChecklistItem {
  key: keyof BillDetail;
  label: string;
}

const CHECKLIST_ITEMS: ChecklistItem[] = [
  { key: "has_invoice_copy", label: "Invoice Copy Attached" },
  { key: "po_rate_matched", label: "PO Rate Matched" },
  { key: "has_indent_copy", label: "Indent Copy Attached" },
  { key: "tally_entry_done", label: "Tally Entry Done" },
  { key: "advance_adjusted", label: "Advance Adjusted" },
  { key: "debit_note_checked", label: "Debit Note Checked" },
  { key: "gst_hold_checked", label: "GST Hold Verified" },
  { key: "retention_applied", label: "Retention Applied" },
  { key: "grn_status_verified", label: "GRN Status Verified" },
];

export default function BillApprovalDetailPage() {
  const params = useParams();
  const router = useRouter();
  const id = params.id as string;

  const [bill, setBill] = useState<BillDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [confirmModal, setConfirmModal] = useState<{ action: "approve" | "reject"; title: string } | null>(null);
  const [rejectReason, setRejectReason] = useState("");

  useEffect(() => {
    async function load() {
      try {
        const resp = await api.get(`/api/procurement/bill-approvals/${id}`);
        if (resp.ok) {
          setBill(await resp.json());
        } else {
          showToast("Failed to load bill", "error");
        }
      } catch {
        showToast("Failed to load bill", "error");
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [id]);

  async function handleAction(action: "approve" | "reject") {
    setActionLoading(true);
    try {
      const payload: Record<string, string> = { bill_status: action === "approve" ? "approved" : "rejected" };
      if (action === "reject" && rejectReason) {
        payload.remark = rejectReason;
      }
      const resp = await api.put(`/api/procurement/bill-approvals/${id}/status`, payload);
      if (resp.ok) {
        showToast(action === "approve" ? "Bill approved" : "Bill rejected", "success");
        setConfirmModal(null);
        setRejectReason("");
        const reloadResp = await api.get(`/api/procurement/bill-approvals/${id}`);
        if (reloadResp.ok) setBill(await reloadResp.json());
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

  async function toggleChecklist(key: string, currentValue: boolean) {
    try {
      const resp = await api.put(`/api/procurement/bill-approvals/${id}`, { [key]: !currentValue });
      if (resp.ok) {
        setBill((prev) => prev ? { ...prev, [key]: !currentValue } : prev);
        showToast("Checklist updated", "success");
      }
    } catch {
      showToast("Failed to update checklist", "error");
    }
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-8 w-64" />
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {Array.from({ length: 8 }).map((_, i) => <Skeleton key={i} className="h-16" />)}
        </div>
      </div>
    );
  }

  if (!bill) {
    return (
      <div className="py-16 text-center" style={{ color: "var(--text-muted)" }}>
        Bill not found.
      </div>
    );
  }

  const allChecked = CHECKLIST_ITEMS.every((item) => bill[item.key]);

  return (
    <div className="space-y-6">
      <PageHeader
        title={`Bill ${bill.invoice_number || "N/A"}`}
        subtitle={`PO: ${bill.po_number || "N/A"} | Vendor: ${bill.vendor_name || "N/A"}`}
        breadcrumbs={[
          { label: "Procurement", href: "/procurement" },
          { label: "Bill Approvals", href: "/procurement/bill-approvals" },
          { label: bill.invoice_number || id },
        ]}
        actions={
          <div className="flex items-center gap-2">
            <TallyPdfButton table="proc_bill_approval" arechsId={bill.id} filenameHint={`Bill-${bill.invoice_number || id}`} />
            {bill.bill_status === "pending" && (
              <>
                <button
                  onClick={() => setConfirmModal({ action: "approve", title: "Approve Bill" })}
                  disabled={actionLoading}
                  className="flex items-center gap-1.5 px-3 py-2 text-sm font-medium rounded-lg transition-colors disabled:opacity-50"
                  style={{ background: "var(--success-bg)", color: "var(--success)" }}
                >
                  <CheckCircle size={14} /> Approve
                </button>
                <button
                  onClick={() => setConfirmModal({ action: "reject", title: "Reject Bill" })}
                  disabled={actionLoading}
                  className="flex items-center gap-1.5 px-3 py-2 text-sm font-medium rounded-lg transition-colors disabled:opacity-50"
                  style={{ background: "var(--error-bg)", color: "var(--error)" }}
                >
                  <XCircle size={14} /> Reject
                </button>
              </>
            )}
          </div>
        }
      />

      {/* Status + Amounts */}
      <Card>
        <CardContent className="p-5">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Status</p>
              <div className="mt-1">
                <Badge variant={STATUS_VARIANT[bill.bill_status] || "default"}>
                  {bill.bill_status}
                </Badge>
              </div>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Basic Amount</p>
              <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>
                {bill.basic_amount ? `INR ${Number(bill.basic_amount).toLocaleString()}` : "\u2014"}
              </p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>GST Amount</p>
              <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>
                {bill.gst_amount ? `INR ${Number(bill.gst_amount).toLocaleString()}` : "\u2014"}
              </p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Other Charges</p>
              <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>
                {bill.other_charges ? `INR ${Number(bill.other_charges).toLocaleString()}` : "\u2014"}
              </p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Final Payable</p>
              <p className="mt-1 font-bold" style={{ color: "var(--accent)" }}>
                {bill.final_payable_amount ? `INR ${Number(bill.final_payable_amount).toLocaleString()}` : "\u2014"}
              </p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Invoice Date</p>
              <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{bill.invoice_date || "\u2014"}</p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Doer</p>
              <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{bill.doer_name || "\u2014"}</p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Created</p>
              <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{bill.created_at?.slice(0, 10) || "\u2014"}</p>
            </div>
          </div>
          {bill.remark && (
            <div className="mt-4 pt-4 border-t" style={{ borderColor: "var(--border-primary)" }}>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Remark</p>
              <p className="mt-1 text-sm" style={{ color: "var(--text-secondary)" }}>{bill.remark}</p>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Approval Checklist */}
      <Card>
        <CardContent className="p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>Approval Checklist</h2>
            {allChecked ? (
              <Badge variant="success">All Verified</Badge>
            ) : (
              <Badge variant="warning">
                {CHECKLIST_ITEMS.filter((item) => bill[item.key]).length}/{CHECKLIST_ITEMS.length} Complete
              </Badge>
            )}
          </div>
          <div className="space-y-2">
            {CHECKLIST_ITEMS.map((item) => {
              const checked = !!bill[item.key];
              return (
                <button
                  key={item.key}
                  onClick={() => toggleChecklist(item.key as string, checked)}
                  className="flex items-center gap-3 w-full p-3 rounded-lg text-left transition-colors"
                  style={{ background: checked ? "var(--success-bg)" : "var(--bg-elevated)" }}
                >
                  <div
                    className="w-5 h-5 rounded flex items-center justify-center shrink-0"
                    style={{
                      background: checked ? "var(--success)" : "transparent",
                      border: checked ? "none" : "1.5px solid var(--border-primary)",
                    }}
                  >
                    {checked && <Check size={12} style={{ color: "#fff" }} />}
                  </div>
                  <span
                    className="text-sm font-medium"
                    style={{ color: checked ? "var(--success)" : "var(--text-secondary)" }}
                  >
                    {item.label}
                  </span>
                </button>
              );
            })}
          </div>
        </CardContent>
      </Card>

      {/* Confirm Modal */}
      <Modal
        open={!!confirmModal}
        onClose={() => { setConfirmModal(null); setRejectReason(""); }}
        title={confirmModal?.title || ""}
        footer={
          <>
            <button
              onClick={() => { setConfirmModal(null); setRejectReason(""); }}
              className="px-3 py-2 text-sm rounded-lg transition-colors"
              style={{ color: "var(--text-muted)", background: "var(--bg-elevated)" }}
            >
              Cancel
            </button>
            <button
              onClick={() => confirmModal && handleAction(confirmModal.action)}
              disabled={actionLoading}
              className="px-3 py-2 text-sm font-medium rounded-lg transition-colors disabled:opacity-50"
              style={{
                background: confirmModal?.action === "approve" ? "var(--success)" : "var(--error)",
                color: "#fff",
              }}
            >
              {actionLoading ? "Processing..." : confirmModal?.action === "approve" ? "Approve" : "Reject"}
            </button>
          </>
        }
      >
        {confirmModal?.action === "approve" ? (
          <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
            Approve this bill for payment processing?
            {!allChecked && (
              <span className="block mt-2" style={{ color: "var(--warning)" }}>
                <AlertCircle size={14} className="inline mr-1" />
                Not all checklist items are verified.
              </span>
            )}
          </p>
        ) : (
          <div className="space-y-3">
            <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
              Reject this bill? Please provide a reason.
            </p>
            <textarea
              value={rejectReason}
              onChange={(e) => setRejectReason(e.target.value)}
              rows={3}
              placeholder="Reason for rejection"
              className="w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors"
              style={{
                background: "var(--bg-elevated)",
                borderColor: "var(--border-primary)",
                color: "var(--text-primary)",
              }}
            />
          </div>
        )}
      </Modal>
    </div>
  );
}
