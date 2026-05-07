"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { StatusTimeline } from "@/components/ui/status-timeline";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { showToast } from "@/components/ui/toast";
import {
  FlaskConical,
  CheckCircle,
  Clock,
  FileCheck,
  Beaker,
  Package,
  Truck,
  HandCoins,
  Lock,
  ClipboardCheck,
  ShieldCheck,
} from "lucide-react";

const STEPS = [
  { key: "request", label: "Request", icon: FlaskConical },
  { key: "hod_approve", label: "HOD Approve", icon: CheckCircle },
  { key: "qc_spec", label: "QC Spec", icon: FileCheck },
  { key: "qc_prepare", label: "QC Prepare", icon: Beaker },
  { key: "coa", label: "COA", icon: ClipboardCheck },
  { key: "pack", label: "Pack", icon: Package },
  { key: "dispatch", label: "Dispatch", icon: Truck },
  { key: "received", label: "Received", icon: ShieldCheck },
  { key: "po", label: "PO", icon: HandCoins },
  { key: "close", label: "Close", icon: Lock },
];

const ACTION_MAP: Record<string, string> = {
  request: "Submit Request",
  hod_approve: "Approve (HOD)",
  qc_spec: "Add QC Spec",
  qc_prepare: "Mark Prepared",
  coa: "Attach COA",
  pack: "Mark Packed",
  dispatch: "Dispatch",
  received: "Confirm Received",
  po: "Attach PO",
  close: "Close Requisition",
};

interface StepDetail {
  step: string;
  completed_by: string | null;
  completed_at: string | null;
  notes: string | null;
}

interface SampleDetail {
  id: string;
  requisition_number: string;
  product_name: string;
  requested_by: string;
  customer_name: string | null;
  quantity: string;
  unit: string;
  purpose: string | null;
  special_instructions: string | null;
  delivery_address: string | null;
  expected_date: string | null;
  current_step: number;
  status: string;
  step_history: StepDetail[];
  created_at: string;
}

// Map integer current_step to the backend endpoint path
const STEP_ENDPOINT_MAP: Record<number, string> = {
  2: "hod-approve",
  3: "qc-spec-approve",
  4: "qc-prepare",
  5: "attach-coa",
  6: "stores-pack",
  7: "dispatch",
  8: "confirm-receipt",
  9: "record-po",
};

export default function SampleDetailPage() {
  const { id } = useParams();
  const [data, setData] = useState<SampleDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [acting, setActing] = useState(false);

  const fetchData = () => {
    setLoading(true);
    api
      .get(`/api/samples/requisitions/${id}`)
      .then(async (resp) => {
        if (resp.ok) setData(await resp.json());
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => { fetchData(); }, [id]);

  const handleStepAction = async () => {
    if (!data) return;
    const endpoint = STEP_ENDPOINT_MAP[data.current_step];
    if (!endpoint) {
      showToast("No action available for this step", "error");
      return;
    }
    setActing(true);
    try {
      const resp = await api.post(`/api/samples/${id}/${endpoint}`, {});
      if (resp.ok) {
        showToast("Step completed", "success");
        fetchData();
      } else {
        const err = await resp.json().catch(() => null);
        showToast(err?.detail || "Action failed", "error");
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

  const currentIdx = data.current_step - 1; // backend returns 1-based step number
  const currentStepKey = STEPS[currentIdx]?.key || "";
  const timelineSteps = STEPS.map((step, i) => ({
    label: step.label,
    icon: step.icon,
    status: i < currentIdx
      ? "completed" as const
      : i === currentIdx
        ? "active" as const
        : "pending" as const,
  }));

  const currentAction = ACTION_MAP[currentStepKey];
  const isClosed = currentStepKey === "close" && currentIdx === STEPS.length - 1;

  return (
    <div>
      <PageHeader
        title={`Sample: ${data.requisition_number}`}
        subtitle={`${data.product_name} for ${data.customer_name || "Internal"}`}
        breadcrumbs={[
          { label: "Samples", href: "/samples" },
          { label: data.requisition_number },
        ]}
        actions={
          <div className="flex items-center gap-2">
            <Badge
              variant={
                data.status === "completed"
                  ? "success"
                  : data.status === "cancelled"
                    ? "error"
                    : "warning"
              }
            >
              {data.status}
            </Badge>
            {currentAction && !isClosed && data.status !== "cancelled" && (
              <button
                onClick={handleStepAction}
                disabled={acting}
                className="px-4 py-2 rounded-lg text-sm font-medium transition-colors duration-150 disabled:opacity-50"
                style={{ background: "var(--accent)", color: "#fff" }}
              >
                {acting ? "Processing..." : currentAction}
              </button>
            )}
          </div>
        }
      />

      <div className="mb-6">
        <StatusTimeline steps={timelineSteps} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 mb-6">
        <Card>
          <CardHeader><CardTitle>Requisition Info</CardTitle></CardHeader>
          <CardContent>
            <dl className="space-y-2 text-sm">
              {[
                ["Product", data.product_name],
                ["Customer", data.customer_name],
                ["Quantity", `${data.quantity} ${data.unit}`],
                ["Purpose", data.purpose],
                ["Expected Date", data.expected_date ? new Date(data.expected_date).toLocaleDateString() : null],
                ["Requested By", data.requested_by],
                ["Created", new Date(data.created_at).toLocaleDateString()],
              ].map(([label, value]) => (
                <div key={label as string} className="flex justify-between">
                  <dt style={{ color: "var(--text-muted)" }}>{label}</dt>
                  <dd className="font-medium text-right" style={{ color: "var(--text-primary)" }}>
                    {value || "\u2014"}
                  </dd>
                </div>
              ))}
            </dl>
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader><CardTitle>Details</CardTitle></CardHeader>
          <CardContent>
            {data.delivery_address && (
              <div className="mb-3">
                <h4 className="text-xs font-medium uppercase mb-1" style={{ color: "var(--text-muted)" }}>
                  Delivery Address
                </h4>
                <p className="text-sm" style={{ color: "var(--text-secondary)" }}>{data.delivery_address}</p>
              </div>
            )}
            {data.special_instructions && (
              <div>
                <h4 className="text-xs font-medium uppercase mb-1" style={{ color: "var(--text-muted)" }}>
                  Special Instructions
                </h4>
                <p className="text-sm whitespace-pre-wrap" style={{ color: "var(--text-secondary)" }}>
                  {data.special_instructions}
                </p>
              </div>
            )}
            {!data.delivery_address && !data.special_instructions && (
              <p className="text-sm" style={{ color: "var(--text-muted)" }}>No additional details</p>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader><CardTitle>Step History</CardTitle></CardHeader>
        <CardContent>
          {data.step_history && data.step_history.length > 0 ? (
            <div className="space-y-3">
              {data.step_history.map((sh, i) => {
                const stepDef = STEPS.find((s) => s.key === sh.step);
                const Icon = stepDef?.icon || Clock;
                return (
                  <div
                    key={i}
                    className="flex items-start gap-3 p-3 rounded-lg"
                    style={{ background: "var(--bg-elevated)" }}
                  >
                    <div
                      className="flex items-center justify-center w-8 h-8 rounded-full shrink-0"
                      style={{ background: "var(--success-bg)" }}
                    >
                      <Icon size={16} style={{ color: "var(--success)" }} />
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center justify-between">
                        <span className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                          {stepDef?.label || sh.step}
                        </span>
                        <span className="text-xs" style={{ color: "var(--text-faint)" }}>
                          {sh.completed_at ? new Date(sh.completed_at).toLocaleString() : ""}
                        </span>
                      </div>
                      {sh.completed_by && (
                        <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
                          by {sh.completed_by}
                        </p>
                      )}
                      {sh.notes && (
                        <p className="text-xs mt-1" style={{ color: "var(--text-secondary)" }}>
                          {sh.notes}
                        </p>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <p className="text-sm py-4 text-center" style={{ color: "var(--text-muted)" }}>
              No steps completed yet
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
