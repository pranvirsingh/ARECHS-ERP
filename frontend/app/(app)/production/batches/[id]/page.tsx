"use client";

import { useEffect, useState, useCallback } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { DataTable } from "@/components/ui/data-table";
import { StatusTimeline } from "@/components/ui/status-timeline";
import { showToast } from "@/components/ui/toast";
import { Skeleton } from "@/components/ui/loading";
import {
  Play,
  ClipboardCheck,
  Send,
  Package,
  MapPin,
  Calendar,
  Tag,
  ShieldCheck,
  Percent,
  FlaskConical,
  FileBarChart,
  Beaker as BeakerIcon,
} from "lucide-react";

interface Batch {
  id: string;
  batch_no: string;
  product_name: string | null;
  product_id: string | null;
  reactor_id: string | null;
  sop_id: string | null;
  recipe_id: string | null;
  status: string;
  planned_qty: string | null;
  actual_produced: string | null;
  yield_percent: string | null;
  production_date: string | null;
  location: string | null;
  fp_id: string | null;
  date_of_mfg: string | null;
  shelf_life_date: string | null;
  is_batch_created_in_qc: boolean;
  qa_approved: boolean;
  qa_approval_date: string | null;
  appr_or_reject: string | null;
}

interface RawMaterial {
  id: string;
  raw_material_name: string;
  raw_material_id: string | null;
  quantity: string;
  unit: string | null;
}

interface SampleTest {
  id: string;
  sample_name: string | null;
  sample_time: string | null;
  parameter_name: string | null;
  parameter_value: string | null;
  parameter_unit: string | null;
}

const STATUS_BADGE: Record<string, "info" | "warning" | "success" | "default"> = {
  planned: "info",
  in_progress: "warning",
  produced: "success",
  sent_to_qc: "default",
};

const TIMELINE_STEPS = ["planned", "in_progress", "produced", "sent_to_qc"];
const TIMELINE_LABELS: Record<string, string> = {
  planned: "Planned",
  in_progress: "In Progress",
  produced: "Produced",
  sent_to_qc: "Sent to QC",
};

function getTimelineSteps(currentStatus: string) {
  const currentIdx = TIMELINE_STEPS.indexOf(currentStatus);
  return TIMELINE_STEPS.map((step, idx) => ({
    label: TIMELINE_LABELS[step],
    status: idx < currentIdx ? "completed" as const : idx === currentIdx ? "active" as const : "pending" as const,
  }));
}

export default function BatchDetailPage() {
  const params = useParams();
  const batchId = params.id as string;

  const [batch, setBatch] = useState<Batch | null>(null);
  const [rawMaterials, setRawMaterials] = useState<RawMaterial[]>([]);
  const [sampleTests, setSampleTests] = useState<SampleTest[]>([]);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [activeTab, setActiveTab] = useState<"materials" | "samples" | "qa">("materials");

  const [outputForm, setOutputForm] = useState({ actual_produced: "", production_date: "" });
  const [showOutputForm, setShowOutputForm] = useState(false);

  const loadBatch = useCallback(async () => {
    try {
      const [bRes, rmRes, stRes] = await Promise.all([
        api.get(`/api/production/batches/${batchId}`),
        api.get(`/api/production/batches/${batchId}/raw-materials`).catch(() => null),
        api.get(`/api/production/batches/${batchId}/sample-tests`),
      ]);
      if (bRes.ok) setBatch(await bRes.json());
      if (rmRes?.ok) setRawMaterials(await rmRes.json());
      if (stRes.ok) setSampleTests(await stRes.json());
    } catch {
      // handle silently
    } finally {
      setLoading(false);
    }
  }, [batchId]);

  useEffect(() => {
    loadBatch();
  }, [loadBatch]);

  async function handleStartProduction() {
    setActionLoading(true);
    try {
      const res = await api.post(`/api/production/batches/${batchId}/start`, {});
      if (res.ok) {
        showToast("Production started", "success");
        await loadBatch();
      } else {
        showToast("Failed to start production", "error");
      }
    } finally {
      setActionLoading(false);
    }
  }

  async function handleRecordOutput(e: React.FormEvent) {
    e.preventDefault();
    if (!outputForm.actual_produced) return;
    setActionLoading(true);
    try {
      const body: Record<string, unknown> = {
        actual_produced: Number(outputForm.actual_produced),
      };
      if (outputForm.production_date) body.production_date = outputForm.production_date;
      const res = await api.post(`/api/production/batches/${batchId}/record-output`, body);
      if (res.ok) {
        showToast("Output recorded successfully", "success");
        setShowOutputForm(false);
        setOutputForm({ actual_produced: "", production_date: "" });
        await loadBatch();
      } else {
        showToast("Failed to record output", "error");
      }
    } finally {
      setActionLoading(false);
    }
  }

  async function handleSendToQC() {
    setActionLoading(true);
    try {
      const res = await api.post(`/api/production/batches/${batchId}/send-to-qc`, {});
      if (res.ok) {
        showToast("Batch sent to QC", "success");
        await loadBatch();
      } else {
        showToast("Failed to send to QC", "error");
      }
    } finally {
      setActionLoading(false);
    }
  }

  if (loading) {
    return (
      <div>
        <PageHeader
          title="Loading..."
          breadcrumbs={[
            { label: "Production", href: "/production" },
            { label: "Batches", href: "/production/batches" },
          ]}
        />
        <Card>
          <CardContent className="p-6 space-y-4">
            <Skeleton className="h-8 w-48" />
            <Skeleton className="h-4 w-64" />
            <div className="grid grid-cols-4 gap-4">
              {Array.from({ length: 8 }).map((_, i) => (
                <Skeleton key={i} className="h-12 w-full" />
              ))}
            </div>
          </CardContent>
        </Card>
      </div>
    );
  }

  if (!batch) {
    return (
      <div>
        <PageHeader
          title="Batch Not Found"
          breadcrumbs={[
            { label: "Production", href: "/production" },
            { label: "Batches", href: "/production/batches" },
          ]}
        />
        <p className="text-sm" style={{ color: "var(--error)" }}>
          The requested batch could not be found.
        </p>
      </div>
    );
  }

  const inputCls = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors duration-150";
  const inputStyle: React.CSSProperties = {
    background: "var(--bg-elevated)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  const detailFields = [
    { label: "Planned Qty", value: batch.planned_qty || "\u2014", icon: Package },
    { label: "Actual Produced", value: batch.actual_produced || "\u2014", icon: ClipboardCheck },
    { label: "Yield %", value: batch.yield_percent ? `${batch.yield_percent}%` : "\u2014", icon: Percent },
    { label: "Date of Mfg", value: batch.date_of_mfg || batch.production_date || "\u2014", icon: Calendar },
    { label: "Location", value: batch.location || "\u2014", icon: MapPin },
    { label: "FP Code", value: batch.fp_id || "\u2014", icon: Tag },
    { label: "Shelf Life", value: batch.shelf_life_date || "\u2014", icon: Calendar },
    { label: "Sent to QC", value: batch.is_batch_created_in_qc ? "Yes" : "No", icon: Send },
  ];

  const tabs = [
    { key: "materials" as const, label: "Raw Materials" },
    { key: "samples" as const, label: "Sample Tests" },
    { key: "qa" as const, label: "QA Status" },
  ];

  const rmColumns = [
    { key: "raw_material_name", label: "Material", sortable: true },
    { key: "raw_material_id", label: "Material ID" },
    { key: "quantity", label: "Quantity", sortable: true },
    { key: "unit", label: "Unit" },
  ];

  const sampleColumns = [
    { key: "sample_name", label: "Sample" },
    { key: "sample_time", label: "Time" },
    { key: "parameter_name", label: "Parameter" },
    { key: "parameter_value", label: "Value" },
    { key: "parameter_unit", label: "Unit" },
  ];

  return (
    <div>
      <PageHeader
        title={`Batch ${batch.batch_no}`}
        subtitle={batch.product_name || "No product assigned"}
        breadcrumbs={[
          { label: "Production", href: "/production" },
          { label: "Batches", href: "/production/batches" },
          { label: batch.batch_no },
        ]}
        actions={
          <div className="flex items-center gap-2">
            <Badge variant={STATUS_BADGE[batch.status] || "default"} className="text-sm px-3 py-1">
              {batch.status.replace(/_/g, " ")}
            </Badge>
            <Link
              href={`/production/batches/${batchId}/variance`}
              className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors duration-150"
              style={{
                borderColor: "var(--border-primary)",
                color: "var(--text-muted)",
              }}
            >
              <FileBarChart size={13} />
              Variance
            </Link>
            <Link
              href={`/production/batches/${batchId}/ms-detail`}
              className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors duration-150"
              style={{
                borderColor: "var(--border-primary)",
                color: "var(--text-muted)",
              }}
            >
              <BeakerIcon size={13} />
              MS Detail
            </Link>
          </div>
        }
      />

      {/* Status Timeline */}
      <Card className="mb-6">
        <CardContent className="p-6">
          <StatusTimeline steps={getTimelineSteps(batch.status)} className="mb-6" />

          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            {detailFields.map((f) => (
              <div key={f.label} className="flex items-start gap-2.5">
                <div
                  className="p-1.5 rounded mt-0.5"
                  style={{ background: "var(--bg-elevated)" }}
                >
                  <f.icon size={14} style={{ color: "var(--text-muted)" }} />
                </div>
                <div>
                  <p className="text-[11px] uppercase tracking-wider" style={{ color: "var(--text-faint)" }}>
                    {f.label}
                  </p>
                  <p className="text-sm font-medium mt-0.5" style={{ color: "var(--text-primary)" }}>
                    {f.value}
                  </p>
                </div>
              </div>
            ))}
          </div>

          {/* Action buttons */}
          <div className="mt-6 flex gap-3">
            {batch.status === "planned" && (
              <button
                onClick={handleStartProduction}
                disabled={actionLoading}
                className="inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium text-white disabled:opacity-50 transition-colors duration-150"
                style={{ background: "var(--accent)" }}
              >
                <Play size={14} />
                {actionLoading ? "Starting..." : "Start Production"}
              </button>
            )}
            {batch.status === "in_progress" && (
              <button
                onClick={() => setShowOutputForm(!showOutputForm)}
                className="inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium text-white transition-colors duration-150"
                style={{ background: "var(--accent)" }}
              >
                <ClipboardCheck size={14} />
                Record Output
              </button>
            )}
            {batch.status === "produced" && (
              <button
                onClick={handleSendToQC}
                disabled={actionLoading}
                className="inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium text-white disabled:opacity-50 transition-colors duration-150"
                style={{ background: "var(--info)" }}
              >
                <Send size={14} />
                {actionLoading ? "Sending..." : "Send to QC"}
              </button>
            )}
          </div>

          {/* Record output form */}
          {showOutputForm && (
            <form
              onSubmit={handleRecordOutput}
              className="mt-4 p-4 rounded-lg border"
              style={{
                background: "var(--bg-elevated)",
                borderColor: "var(--border-primary)",
              }}
            >
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                    Actual Produced *
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    value={outputForm.actual_produced}
                    onChange={(e) => setOutputForm((prev) => ({ ...prev, actual_produced: e.target.value }))}
                    className={inputCls}
                    style={inputStyle}
                    onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                    onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                    required
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                    Production Date
                  </label>
                  <input
                    type="date"
                    value={outputForm.production_date}
                    onChange={(e) => setOutputForm((prev) => ({ ...prev, production_date: e.target.value }))}
                    className={inputCls}
                    style={inputStyle}
                    onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                    onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                  />
                </div>
              </div>
              <div className="mt-3 flex gap-2">
                <button
                  type="submit"
                  disabled={actionLoading}
                  className="rounded-lg px-4 py-2 text-sm font-medium text-white disabled:opacity-50 transition-colors duration-150"
                  style={{ background: "var(--accent)" }}
                >
                  {actionLoading ? "Saving..." : "Save Output"}
                </button>
                <button
                  type="button"
                  onClick={() => setShowOutputForm(false)}
                  className="rounded-lg border px-4 py-2 text-sm transition-colors duration-150"
                  style={{
                    background: "var(--bg-elevated)",
                    borderColor: "var(--border-primary)",
                    color: "var(--text-secondary)",
                  }}
                >
                  Cancel
                </button>
              </div>
            </form>
          )}
        </CardContent>
      </Card>

      {/* Tabs card */}
      <Card>
        <div className="border-b" style={{ borderColor: "var(--border-primary)" }}>
          <nav className="flex -mb-px">
            {tabs.map((tab) => (
              <button
                key={tab.key}
                onClick={() => setActiveTab(tab.key)}
                className="px-6 py-3 text-sm font-medium border-b-2 transition-colors duration-150"
                style={{
                  borderColor: activeTab === tab.key ? "var(--accent)" : "transparent",
                  color: activeTab === tab.key ? "var(--accent)" : "var(--text-muted)",
                }}
              >
                {tab.label}
              </button>
            ))}
          </nav>
        </div>

        <CardContent className="p-0">
          {activeTab === "materials" && (
            <DataTable
              columns={rmColumns}
              data={rawMaterials}
              emptyMessage="No raw materials recorded for this batch"
              emptyIcon={Package}
            />
          )}

          {activeTab === "samples" && (
            <DataTable
              columns={sampleColumns}
              data={sampleTests}
              emptyMessage="No sample tests recorded for this batch"
              emptyIcon={FlaskConical}
            />
          )}

          {activeTab === "qa" && (
            <div className="p-6">
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                <div className="flex items-start gap-2.5">
                  <div className="p-1.5 rounded" style={{ background: "var(--bg-elevated)" }}>
                    <ShieldCheck size={14} style={{ color: "var(--text-muted)" }} />
                  </div>
                  <div>
                    <p className="text-[11px] uppercase tracking-wider" style={{ color: "var(--text-faint)" }}>QA Approved</p>
                    <Badge variant={batch.qa_approved ? "success" : "default"} className="mt-1">
                      {batch.qa_approved ? "Yes" : "No"}
                    </Badge>
                  </div>
                </div>
                <div className="flex items-start gap-2.5">
                  <div className="p-1.5 rounded" style={{ background: "var(--bg-elevated)" }}>
                    <FlaskConical size={14} style={{ color: "var(--text-muted)" }} />
                  </div>
                  <div>
                    <p className="text-[11px] uppercase tracking-wider" style={{ color: "var(--text-faint)" }}>Approval/Rejection</p>
                    <p className="text-sm font-medium mt-1" style={{ color: "var(--text-primary)" }}>
                      {batch.appr_or_reject || "\u2014"}
                    </p>
                  </div>
                </div>
                <div className="flex items-start gap-2.5">
                  <div className="p-1.5 rounded" style={{ background: "var(--bg-elevated)" }}>
                    <Calendar size={14} style={{ color: "var(--text-muted)" }} />
                  </div>
                  <div>
                    <p className="text-[11px] uppercase tracking-wider" style={{ color: "var(--text-faint)" }}>QA Approval Date</p>
                    <p className="text-sm font-medium mt-1" style={{ color: "var(--text-primary)" }}>
                      {batch.qa_approval_date || "\u2014"}
                    </p>
                  </div>
                </div>
                <div className="flex items-start gap-2.5">
                  <div className="p-1.5 rounded" style={{ background: "var(--bg-elevated)" }}>
                    <Send size={14} style={{ color: "var(--text-muted)" }} />
                  </div>
                  <div>
                    <p className="text-[11px] uppercase tracking-wider" style={{ color: "var(--text-faint)" }}>Sent to QC</p>
                    <Badge variant={batch.is_batch_created_in_qc ? "info" : "default"} className="mt-1">
                      {batch.is_batch_created_in_qc ? "Yes" : "No"}
                    </Badge>
                  </div>
                </div>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
