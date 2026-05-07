"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusTimeline } from "@/components/ui/status-timeline";
import { showToast } from "@/components/ui/toast";
import { Skeleton } from "@/components/ui/loading";
import { EmptyState } from "@/components/ui/empty-state";
import { Truck, Package, X } from "lucide-react";

interface DA {
  id: string;
  da_number: string;
  status: string;
  da_date: string;
  dispatch_to_name: string | null;
  dispatch_to_city: string | null;
  total_value: number | null;
}

const STATUS_STEPS = ["draft", "pending_approval", "factory_approved", "dispatched", "invoiced"];

const inputCls = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors duration-150";
const inputStyle: React.CSSProperties = {
  background: "var(--bg-card)",
  borderColor: "var(--border-primary)",
  color: "var(--text-primary)",
};
const labelCls = "block text-xs font-medium uppercase tracking-wider mb-1";
const labelStyle: React.CSSProperties = { color: "var(--text-muted)" };

export default function DADispatchPage() {
  const params = useParams();
  const router = useRouter();
  const daId = params.id as string;

  const [da, setDa] = useState<DA | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [dispatchForm, setDispatchForm] = useState({
    mode_of_dispatch: "",
    lr_number: "",
    lr_date: "",
    vehicle_number: "",
    transporter_name: "",
    invoice_number: "",
    remarks: "",
  });

  useEffect(() => {
    async function load() {
      try {
        const resp = await api.get(`/api/operations/dispatch-advice/${daId}`);
        if (resp.ok) setDa(await resp.json());
      } catch {
        // handled below
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [daId]);

  async function handleDispatch(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      const payload = {
        mode_of_dispatch: dispatchForm.mode_of_dispatch || null,
        lr_number: dispatchForm.lr_number || null,
        lr_date: dispatchForm.lr_date || null,
        vehicle_number: dispatchForm.vehicle_number || null,
        transporter_name: dispatchForm.transporter_name || null,
        invoice_number: dispatchForm.invoice_number || null,
        remarks: dispatchForm.remarks || null,
      };
      const resp = await api.post(`/api/operations/dispatch-advice/${daId}/dispatch`, payload);
      if (resp.ok) {
        showToast("Dispatch recorded successfully", "success");
        router.push(`/operations/dispatch-advice/${daId}`);
      } else {
        const errData = await resp.json().catch(() => null);
        showToast(errData?.detail || "Failed to record dispatch", "error");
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

  if (da.status !== "factory_approved") {
    return (
      <EmptyState
        icon={Package}
        title="This DA is not ready for dispatch"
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

  const currentStepIdx = STATUS_STEPS.indexOf(da.status);
  const timelineSteps = STATUS_STEPS.map((step, idx) => ({
    label: step.replace(/_/g, " "),
    status: (idx < currentStepIdx ? "completed" : idx === currentStepIdx ? "active" : "pending") as
      | "completed"
      | "active"
      | "pending",
  }));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Record Dispatch"
        subtitle={`Dispatch confirmation for ${da.da_number}`}
        breadcrumbs={[
          { label: "Operations", href: "/operations" },
          { label: "Dispatch Advice", href: "/operations/dispatch-advice" },
          { label: da.da_number, href: `/operations/dispatch-advice/${daId}` },
          { label: "Dispatch" },
        ]}
      />

      <Card>
        <CardContent className="p-4">
          <StatusTimeline steps={timelineSteps} />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>DA Summary</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4 text-sm">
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
              <dt className="text-xs uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Total Value</dt>
              <dd className="mt-0.5 font-medium" style={{ color: "var(--text-primary)" }}>
                {da.total_value != null ? Number(da.total_value).toLocaleString() : "\u2014"}
              </dd>
            </div>
          </div>
        </CardContent>
      </Card>

      <form onSubmit={handleDispatch}>
        <Card>
          <CardHeader>
            <CardTitle>Dispatch Details</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className={labelCls} style={labelStyle}>Mode of Dispatch</label>
                <select
                  value={dispatchForm.mode_of_dispatch}
                  onChange={(e) => setDispatchForm((f) => ({ ...f, mode_of_dispatch: e.target.value }))}
                  className={inputCls}
                  style={inputStyle}
                >
                  <option value="">Select mode</option>
                  <option value="road">Road</option>
                  <option value="rail">Rail</option>
                  <option value="air">Air</option>
                  <option value="sea">Sea</option>
                  <option value="courier">Courier</option>
                </select>
              </div>
              <div>
                <label className={labelCls} style={labelStyle}>Transporter Name</label>
                <input type="text" value={dispatchForm.transporter_name} onChange={(e) => setDispatchForm((f) => ({ ...f, transporter_name: e.target.value }))} className={inputCls} style={inputStyle} />
              </div>
              <div>
                <label className={labelCls} style={labelStyle}>LR Number</label>
                <input type="text" value={dispatchForm.lr_number} onChange={(e) => setDispatchForm((f) => ({ ...f, lr_number: e.target.value }))} className={inputCls} style={inputStyle} />
              </div>
              <div>
                <label className={labelCls} style={labelStyle}>LR Date</label>
                <input type="date" value={dispatchForm.lr_date} onChange={(e) => setDispatchForm((f) => ({ ...f, lr_date: e.target.value }))} className={inputCls} style={inputStyle} />
              </div>
              <div>
                <label className={labelCls} style={labelStyle}>Vehicle Number</label>
                <input type="text" value={dispatchForm.vehicle_number} onChange={(e) => setDispatchForm((f) => ({ ...f, vehicle_number: e.target.value }))} className={inputCls} style={inputStyle} />
              </div>
              <div>
                <label className={labelCls} style={labelStyle}>Invoice Number</label>
                <input type="text" value={dispatchForm.invoice_number} onChange={(e) => setDispatchForm((f) => ({ ...f, invoice_number: e.target.value }))} className={inputCls} style={inputStyle} />
              </div>
              <div className="md:col-span-2">
                <label className={labelCls} style={labelStyle}>Remarks</label>
                <textarea value={dispatchForm.remarks} onChange={(e) => setDispatchForm((f) => ({ ...f, remarks: e.target.value }))} rows={2} className={inputCls} style={inputStyle} />
              </div>
            </div>
          </CardContent>
        </Card>

        <div className="flex gap-3 mt-6">
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 text-white text-sm font-medium px-4 py-2 rounded-lg disabled:opacity-50 transition-colors duration-150"
            style={{ background: "var(--success)" }}
          >
            <Truck size={14} />
            {saving ? "Recording..." : "Confirm Dispatch"}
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
