"use client";

import { useEffect, useState } from "react";
import { humanize } from "@/lib/utils";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { DataTable } from "@/components/ui/data-table";
import { StatusTimeline } from "@/components/ui/status-timeline";
import { Modal } from "@/components/ui/modal";
import { showToast } from "@/components/ui/toast";
import { Skeleton } from "@/components/ui/loading";
import {
  ClipboardList,
  Send,
  CheckCircle,
  ArrowRightLeft,
  FileText,
} from "lucide-react";

interface IndentDetail {
  id: string;
  indent_no: string;
  indent_date: string | null;
  indent_type: string | null;
  indent_for: string | null;
  priority: string;
  status: string;
  indenter_name: string | null;
  department_name: string | null;
  project_name: string | null;
  special_remark: string | null;
  total_req_qty: string | null;
  created_at: string | null;
  items: IndentItem[];
  linked_pos: LinkedPO[];
}

interface IndentItem {
  id: string;
  item_name: string;
  item_specifications: string | null;
  required_qty: number | null;
  unit: string | null;
}

interface LinkedPO {
  id: string;
  po_number: string;
  status: string;
}

const STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  draft: "default",
  submitted: "info",
  pending_approval: "warning",
  approved: "success",
  rejected: "error",
  converted_to_po: "success",
};

const PRIORITY_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  low: "default",
  normal: "info",
  high: "warning",
  urgent: "error",
};

const TIMELINE_STEPS = ["draft", "submitted", "approved", "converted_to_po"];

function getTimelineSteps(currentStatus: string) {
  const currentIdx = TIMELINE_STEPS.indexOf(currentStatus);
  return TIMELINE_STEPS.map((step, idx) => ({
    label: step.replace(/_/g, " "),
    status: (idx < currentIdx ? "completed" : idx === currentIdx ? "active" : "pending") as "completed" | "active" | "pending",
  }));
}

export default function IndentDetailPage() {
  const params = useParams();
  const router = useRouter();
  const id = params.id as string;

  const [indent, setIndent] = useState<IndentDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [confirmModal, setConfirmModal] = useState<{ action: string; title: string; message: string } | null>(null);

  useEffect(() => {
    async function load() {
      try {
        const resp = await api.get(`/api/procurement/indents/${id}`);
        if (resp.ok) {
          setIndent(await resp.json());
        } else {
          showToast("Failed to load indent", "error");
        }
      } catch {
        showToast("Failed to load indent", "error");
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
      let resp;
      if (action === "submit") {
        resp = await api.put(`/api/procurement/indents/${id}/status`, { status: "submitted" });
      } else if (action === "approve") {
        resp = await api.put(`/api/procurement/indents/${id}/status`, { status: "approved" });
      } else if (action === "convert") {
        resp = await api.post(`/api/procurement/indents/${id}/convert-to-po`, {});
      }
      if (resp?.ok) {
        showToast(
          action === "submit" ? "Indent submitted" :
          action === "approve" ? "Indent approved" :
          "Indent converted to PO",
          "success"
        );
        const reloadResp = await api.get(`/api/procurement/indents/${id}`);
        if (reloadResp.ok) setIndent(await reloadResp.json());
        if (action === "convert") router.push("/procurement/purchase-orders");
      } else {
        const body = await resp?.json().catch(() => null);
        showToast(body?.detail || "Action failed", "error");
      }
    } catch {
      showToast("Action failed", "error");
    } finally {
      setActionLoading(false);
    }
  }

  const itemColumns = [
    { key: "item_name", label: "Item Name", sortable: true },
    { key: "item_specifications", label: "Specifications" },
    { key: "required_qty", label: "Qty", sortable: true, render: (row: IndentItem) => row.required_qty ?? "\u2014" },
    { key: "unit", label: "Unit" },
  ];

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

  if (!indent) {
    return (
      <div className="py-16 text-center" style={{ color: "var(--text-muted)" }}>
        Indent not found.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={`Indent ${indent.indent_no}`}
        subtitle={`Created ${indent.indent_date || indent.created_at?.slice(0, 10) || "N/A"}`}
        breadcrumbs={[
          { label: "Procurement", href: "/procurement" },
          { label: "Indents", href: "/procurement/indents" },
          { label: indent.indent_no },
        ]}
        actions={
          <div className="flex items-center gap-2">
            {indent.status === "draft" && (
              <button
                onClick={() => setConfirmModal({ action: "submit", title: "Submit Indent", message: "Submit this indent for approval?" })}
                disabled={actionLoading}
                className="flex items-center gap-1.5 px-3 py-2 text-sm font-medium rounded-lg transition-colors disabled:opacity-50"
                style={{ background: "var(--info-bg)", color: "var(--info)" }}
              >
                <Send size={14} /> Submit
              </button>
            )}
            {(indent.status === "submitted" || indent.status === "pending_approval") && (
              <button
                onClick={() => setConfirmModal({ action: "approve", title: "Approve Indent", message: "Approve this indent?" })}
                disabled={actionLoading}
                className="flex items-center gap-1.5 px-3 py-2 text-sm font-medium rounded-lg transition-colors disabled:opacity-50"
                style={{ background: "var(--success-bg)", color: "var(--success)" }}
              >
                <CheckCircle size={14} /> Approve
              </button>
            )}
            {indent.status === "approved" && (
              <button
                onClick={() => setConfirmModal({ action: "convert", title: "Convert to PO", message: "Convert this approved indent into a purchase order?" })}
                disabled={actionLoading}
                className="flex items-center gap-1.5 px-3 py-2 text-sm font-medium rounded-lg transition-colors disabled:opacity-50"
                style={{ background: "var(--accent)", color: "#fff" }}
              >
                <ArrowRightLeft size={14} /> Convert to PO
              </button>
            )}
          </div>
        }
      />

      {/* Status Timeline */}
      <Card>
        <CardContent className="p-5">
          <StatusTimeline steps={getTimelineSteps(indent.status)} />
        </CardContent>
      </Card>

      {/* Info Grid */}
      <Card>
        <CardContent className="p-5">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Status</p>
              <div className="mt-1">
                <Badge variant={STATUS_VARIANT[indent.status] || "default"}>
                  {indent.status.replace(/_/g, " ")}
                </Badge>
              </div>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Priority</p>
              <div className="mt-1">
                <Badge variant={PRIORITY_VARIANT[indent.priority] || "default"}>
                  {indent.priority}
                </Badge>
              </div>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Type</p>
              <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{indent.indent_type?.replace(/_/g, " ") || "\u2014"}</p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>For</p>
              <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{indent.indent_for || "\u2014"}</p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Indenter</p>
              <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{indent.indenter_name || "\u2014"}</p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Department</p>
              <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{indent.department_name || "\u2014"}</p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Project</p>
              <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{indent.project_name || "\u2014"}</p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Total Qty</p>
              <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{indent.total_req_qty || "\u2014"}</p>
            </div>
          </div>
          {indent.special_remark && (
            <div className="mt-4 pt-4 border-t" style={{ borderColor: "var(--border-primary)" }}>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Remarks</p>
              <p className="mt-1 text-sm" style={{ color: "var(--text-secondary)" }}>{indent.special_remark}</p>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Line Items */}
      <div>
        <h2 className="text-sm font-semibold mb-3" style={{ color: "var(--text-primary)" }}>Line Items</h2>
        <DataTable
          columns={itemColumns}
          data={(indent.items || [])}
          emptyMessage="No line items"
          emptyIcon={ClipboardList}
        />
      </div>

      {/* Linked POs */}
      {indent.linked_pos && indent.linked_pos.length > 0 && (
        <div>
          <h2 className="text-sm font-semibold mb-3" style={{ color: "var(--text-primary)" }}>Linked Purchase Orders</h2>
          <DataTable
            columns={[
              {
                key: "po_number",
                label: "PO Number",
                render: (row: Record<string, unknown>) => (
                  <Link
                    href={`/procurement/purchase-orders/${row.id}`}
                    className="transition-colors hover:underline"
                    style={{ color: "var(--accent)" }}
                  >
                    {row.po_number as string}
                  </Link>
                ),
              },
              {
                key: "status",
                label: "Status",
                render: (row: Record<string, unknown>) => (
                  <Badge variant={STATUS_VARIANT[row.status as string] || "default"}>
                    {(row.status as string).replace(/_/g, " ")}
                  </Badge>
                ),
              },
            ]}
            data={indent.linked_pos}
            emptyMessage="No linked POs"
            emptyIcon={FileText}
          />
        </div>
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
