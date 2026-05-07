"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { StatusTimeline } from "@/components/ui/status-timeline";
import { showToast } from "@/components/ui/toast";
import { Skeleton } from "@/components/ui/loading";
import { EmptyState } from "@/components/ui/empty-state";
import { Truck, CheckCircle, XCircle } from "lucide-react";

interface TransportLog {
  id: string;
  direction: string;
  dispatch_advice_id: string | null;
  transporter_name: string | null;
  vehicle_number: string | null;
  lr_number: string | null;
  lr_date: string | null;
  destination: string | null;
  weight: number | null;
  freight_amount: number | null;
  bill_status: string | null;
  lr_amount: number | null;
  approved_amount: number | null;
  remarks: string | null;
  created_at: string;
}

const DIRECTION_BADGE: Record<string, "info" | "warning"> = {
  inward: "info",
  outward: "warning",
};

const BILL_STEPS = ["none", "submitted", "approved", "charges_paid", "payment_released", "cheque_handed"];

const inputCls = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors duration-150";
const inputStyle: React.CSSProperties = {
  background: "var(--bg-card)",
  borderColor: "var(--border-primary)",
  color: "var(--text-primary)",
};
const labelCls = "block text-xs font-medium uppercase tracking-wider mb-1";
const labelStyle: React.CSSProperties = { color: "var(--text-muted)" };

function DetailRow({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex justify-between text-sm">
      <dt style={{ color: "var(--text-muted)" }}>{label}</dt>
      <dd style={{ color: "var(--text-primary)" }}>{value || "\u2014"}</dd>
    </div>
  );
}

export default function TransportDetailPage() {
  const params = useParams();
  const router = useRouter();
  const logId = params.id as string;

  const [log, setLog] = useState<TransportLog | null>(null);
  const [loading, setLoading] = useState(true);
  const [billLoading, setBillLoading] = useState(false);
  const [billForm, setBillForm] = useState({
    lr_amount: "",
    approved_amount: "",
    remarks: "",
  });

  useEffect(() => {
    async function load() {
      try {
        const resp = await api.get(`/api/operations/transport-logs/${logId}`);
        if (resp.ok) setLog(await resp.json());
      } catch {
        // handled below
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [logId]);

  async function reload() {
    const resp = await api.get(`/api/operations/transport-logs/${logId}`);
    if (resp.ok) setLog(await resp.json());
  }

  async function handleSubmitBill() {
    setBillLoading(true);
    try {
      const payload = {
        lr_amount: billForm.lr_amount ? Number(billForm.lr_amount) : null,
        approved_amount: billForm.approved_amount ? Number(billForm.approved_amount) : null,
        remarks: billForm.remarks || null,
      };
      const resp = await api.post(`/api/operations/transport-logs/${logId}/submit-bill`, payload);
      if (resp.ok) {
        showToast("Bill submitted", "success");
        setBillForm({ lr_amount: "", approved_amount: "", remarks: "" });
        await reload();
      } else {
        const errData = await resp.json().catch(() => null);
        showToast(errData?.detail || "Failed to submit bill", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setBillLoading(false);
    }
  }

  async function handleApproveBill(action: "approved" | "rejected") {
    setBillLoading(true);
    try {
      const resp = await api.post(`/api/operations/transport-logs/${logId}/approve-bill`, {
        action,
        remarks: billForm.remarks || null,
      });
      if (resp.ok) {
        showToast(`Bill ${action}`, action === "approved" ? "success" : "warning");
        setBillForm({ lr_amount: "", approved_amount: "", remarks: "" });
        await reload();
      } else {
        const errData = await resp.json().catch(() => null);
        showToast(errData?.detail || "Failed to process bill", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setBillLoading(false);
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

  if (!log) {
    return (
      <EmptyState
        icon={Truck}
        title="Transport log not found"
        action={
          <button
            onClick={() => router.push("/operations/transport")}
            className="text-sm px-4 py-2 rounded-lg"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            Back to list
          </button>
        }
      />
    );
  }

  const billStatus = log.bill_status || "none";
  const currentBillIdx = BILL_STEPS.indexOf(billStatus);
  const billTimelineSteps = BILL_STEPS.map((step, idx) => ({
    label: step.replace(/_/g, " "),
    status: (idx < currentBillIdx ? "completed" : idx === currentBillIdx ? "active" : "pending") as
      | "completed"
      | "active"
      | "pending",
  }));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Transport Log Detail"
        subtitle={`${log.transporter_name || "Unknown transporter"} - ${log.vehicle_number || "No vehicle"}`}
        breadcrumbs={[
          { label: "Operations", href: "/operations" },
          { label: "Transport Logs", href: "/operations/transport" },
          { label: log.id.slice(0, 8) + "..." },
        ]}
      />

      {/* Full Info */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <CardTitle>Transport Info</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="space-y-2.5">
              <DetailRow
                label="Direction"
                value={<Badge variant={DIRECTION_BADGE[log.direction] || "default"}>{log.direction}</Badge>}
              />
              <DetailRow label="Transporter" value={log.transporter_name} />
              <DetailRow label="Vehicle Number" value={log.vehicle_number} />
              <DetailRow label="LR Number" value={log.lr_number} />
              <DetailRow label="LR Date" value={log.lr_date ? new Date(log.lr_date).toLocaleDateString() : null} />
              <DetailRow label="Destination" value={log.destination} />
              <DetailRow label="Weight" value={log.weight != null ? `${Number(log.weight)} kg` : null} />
              <DetailRow
                label="Freight Amount"
                value={log.freight_amount != null ? Number(log.freight_amount).toLocaleString() : null}
              />
              <DetailRow label="Remarks" value={log.remarks} />
              <DetailRow label="Created" value={new Date(log.created_at).toLocaleString()} />
            </dl>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Bill Info</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="space-y-2.5">
              <DetailRow
                label="Bill Status"
                value={
                  <Badge
                    variant={
                      billStatus === "rejected"
                        ? "error"
                        : billStatus === "approved" || billStatus === "charges_paid"
                          ? "success"
                          : billStatus === "submitted"
                            ? "warning"
                            : "default"
                    }
                  >
                    {billStatus}
                  </Badge>
                }
              />
              <DetailRow
                label="LR Amount"
                value={log.lr_amount != null ? Number(log.lr_amount).toLocaleString() : null}
              />
              <DetailRow
                label="Approved Amount"
                value={log.approved_amount != null ? Number(log.approved_amount).toLocaleString() : null}
              />
            </dl>
          </CardContent>
        </Card>
      </div>

      {/* Bill Approval Timeline */}
      {billStatus !== "rejected" && (
        <Card>
          <CardHeader>
            <CardTitle>Bill Approval History</CardTitle>
          </CardHeader>
          <CardContent>
            <StatusTimeline steps={billTimelineSteps} />
          </CardContent>
        </Card>
      )}

      {/* Bill Actions */}
      {(!log.bill_status || log.bill_status === "none") && (
        <Card>
          <CardHeader>
            <CardTitle>Submit Bill</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className={labelCls} style={labelStyle}>LR Amount</label>
                <input
                  type="number"
                  step="0.01"
                  value={billForm.lr_amount}
                  onChange={(e) => setBillForm((f) => ({ ...f, lr_amount: e.target.value }))}
                  className={inputCls}
                  style={inputStyle}
                />
              </div>
              <div>
                <label className={labelCls} style={labelStyle}>Remarks</label>
                <input
                  type="text"
                  value={billForm.remarks}
                  onChange={(e) => setBillForm((f) => ({ ...f, remarks: e.target.value }))}
                  className={inputCls}
                  style={inputStyle}
                />
              </div>
            </div>
            <button
              onClick={handleSubmitBill}
              disabled={billLoading}
              className="mt-4 inline-flex items-center gap-2 text-white text-sm font-medium px-4 py-2 rounded-lg disabled:opacity-50 transition-colors duration-150"
              style={{ background: "var(--accent)" }}
            >
              {billLoading ? "Submitting..." : "Submit Bill"}
            </button>
          </CardContent>
        </Card>
      )}

      {log.bill_status === "submitted" && (
        <Card>
          <CardHeader>
            <CardTitle>Approve / Reject Bill</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="mb-4">
              <label className={labelCls} style={labelStyle}>Remarks</label>
              <input
                type="text"
                value={billForm.remarks}
                onChange={(e) => setBillForm((f) => ({ ...f, remarks: e.target.value }))}
                className={inputCls}
                style={inputStyle}
              />
            </div>
            <div className="flex gap-3">
              <button
                onClick={() => handleApproveBill("approved")}
                disabled={billLoading}
                className="inline-flex items-center gap-2 text-white text-sm font-medium px-4 py-2 rounded-lg disabled:opacity-50 transition-colors duration-150"
                style={{ background: "var(--success)" }}
              >
                <CheckCircle size={14} />
                {billLoading ? "Processing..." : "Approve"}
              </button>
              <button
                onClick={() => handleApproveBill("rejected")}
                disabled={billLoading}
                className="inline-flex items-center gap-2 text-sm font-medium px-4 py-2 rounded-lg disabled:opacity-50 transition-colors duration-150"
                style={{ background: "var(--error-bg)", color: "var(--error)" }}
              >
                <XCircle size={14} />
                Reject
              </button>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
