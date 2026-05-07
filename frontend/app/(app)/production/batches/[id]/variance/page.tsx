"use client";

import { useEffect, useState, useCallback } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { KpiCard } from "@/components/ui/kpi-card";
import { Badge } from "@/components/ui/badge";
import { showToast } from "@/components/ui/toast";
import { Skeleton } from "@/components/ui/loading";
import { FileBarChart, Package, Percent, TrendingDown, Save } from "lucide-react";

interface Batch {
  id: string;
  batch_no: string;
  product_name: string | null;
  status: string;
  planned_qty: string | null;
  actual_produced: string | null;
  yield_percent: string | null;
  production_date: string | null;
}

const STATUS_BADGE: Record<string, "info" | "warning" | "success" | "default"> = {
  planned: "info",
  in_progress: "warning",
  produced: "success",
  sent_to_qc: "default",
};

export default function VariancePage() {
  const params = useParams();
  const batchId = params.id as string;

  const [batch, setBatch] = useState<Batch | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const [form, setForm] = useState({
    actual_produced: "",
    production_date: "",
    evaporation_loss: "",
    handling_loss: "",
    residue_loss: "",
    other_loss: "",
    remarks: "",
  });

  const loadBatch = useCallback(async () => {
    try {
      const res = await api.get(`/api/production/batches/${batchId}`);
      if (res.ok) {
        const data = await res.json();
        setBatch(data);
        if (data.actual_produced) {
          setForm((prev) => ({
            ...prev,
            actual_produced: String(data.actual_produced),
            production_date: data.production_date || "",
          }));
        }
      }
    } catch {
      // handle silently
    } finally {
      setLoading(false);
    }
  }, [batchId]);

  useEffect(() => {
    loadBatch();
  }, [loadBatch]);

  const planned = batch?.planned_qty ? parseFloat(batch.planned_qty) : 0;
  const actual = form.actual_produced ? parseFloat(form.actual_produced) : 0;
  const yieldPercent = planned > 0 ? ((actual / planned) * 100) : 0;
  const variance = actual - planned;

  const totalLoss =
    (parseFloat(form.evaporation_loss) || 0) +
    (parseFloat(form.handling_loss) || 0) +
    (parseFloat(form.residue_loss) || 0) +
    (parseFloat(form.other_loss) || 0);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!form.actual_produced) {
      showToast("Actual produced quantity is required", "warning");
      return;
    }
    setSaving(true);
    try {
      const body: Record<string, unknown> = {
        actual_produced: Number(form.actual_produced),
      };
      if (form.production_date) body.production_date = form.production_date;

      const res = await api.post(`/api/production/batches/${batchId}/record-output`, body);
      if (res.ok) {
        showToast("Output recorded and variance saved", "success");
        await loadBatch();
      } else {
        const errData = await res.json().catch(() => null);
        showToast(errData?.detail || "Failed to record output", "error");
      }
    } catch {
      showToast("Network error", "error");
    } finally {
      setSaving(false);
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
        <div className="space-y-4">
          <Skeleton className="h-32 w-full" />
          <Skeleton className="h-64 w-full" />
        </div>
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
        <p className="text-sm" style={{ color: "var(--error)" }}>Batch not found.</p>
      </div>
    );
  }

  const inputCls = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors duration-150";
  const inputStyle: React.CSSProperties = {
    background: "var(--bg-elevated)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  return (
    <div>
      <PageHeader
        title={`Variance: ${batch.batch_no}`}
        subtitle="Planned vs actual output, yield calculation, and loss breakdown."
        breadcrumbs={[
          { label: "Production", href: "/production" },
          { label: "Batches", href: "/production/batches" },
          { label: batch.batch_no, href: `/production/batches/${batchId}` },
          { label: "Variance" },
        ]}
      />

      {/* Batch info card */}
      <Card className="mb-6">
        <CardContent className="p-4">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                {batch.product_name || "No product"}
              </p>
              <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
                Batch {batch.batch_no}
              </p>
            </div>
            <Badge variant={STATUS_BADGE[batch.status] || "default"}>
              {batch.status.replace(/_/g, " ")}
            </Badge>
          </div>
        </CardContent>
      </Card>

      {/* KPI row */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-6">
        <KpiCard title="Planned Qty" value={planned || "\u2014"} icon={Package} />
        <KpiCard title="Actual Produced" value={actual || "\u2014"} icon={FileBarChart} />
        <KpiCard
          title="Yield %"
          value={planned > 0 ? `${yieldPercent.toFixed(1)}%` : "\u2014"}
          icon={Percent}
        />
        <KpiCard
          title="Variance"
          value={planned > 0 ? `${variance >= 0 ? "+" : ""}${variance.toFixed(2)}` : "\u2014"}
          icon={TrendingDown}
        />
      </div>

      {/* Variance form */}
      <Card>
        <CardHeader>
          <CardTitle>Record Output and Losses</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit}>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                  Actual Produced *
                </label>
                <input
                  type="number"
                  step="0.01"
                  value={form.actual_produced}
                  onChange={(e) => setForm((prev) => ({ ...prev, actual_produced: e.target.value }))}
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
                  value={form.production_date}
                  onChange={(e) => setForm((prev) => ({ ...prev, production_date: e.target.value }))}
                  className={inputCls}
                  style={inputStyle}
                  onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                  onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                />
              </div>
            </div>

            <div className="mt-6">
              <h4 className="text-sm font-medium mb-3" style={{ color: "var(--text-secondary)" }}>
                Loss Breakdown
              </h4>
              <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
                <div>
                  <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                    Evaporation Loss
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    value={form.evaporation_loss}
                    onChange={(e) => setForm((prev) => ({ ...prev, evaporation_loss: e.target.value }))}
                    className={inputCls}
                    style={inputStyle}
                    onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                    onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                    Handling Loss
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    value={form.handling_loss}
                    onChange={(e) => setForm((prev) => ({ ...prev, handling_loss: e.target.value }))}
                    className={inputCls}
                    style={inputStyle}
                    onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                    onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                    Residue Loss
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    value={form.residue_loss}
                    onChange={(e) => setForm((prev) => ({ ...prev, residue_loss: e.target.value }))}
                    className={inputCls}
                    style={inputStyle}
                    onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                    onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                    Other Loss
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    value={form.other_loss}
                    onChange={(e) => setForm((prev) => ({ ...prev, other_loss: e.target.value }))}
                    className={inputCls}
                    style={inputStyle}
                    onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                    onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                  />
                </div>
              </div>
              {totalLoss > 0 && (
                <p className="text-xs mt-2" style={{ color: "var(--text-muted)" }}>
                  Total recorded loss: <span style={{ color: "var(--warning)" }}>{totalLoss.toFixed(2)}</span>
                </p>
              )}
            </div>

            <div className="mt-4">
              <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                Remarks
              </label>
              <textarea
                value={form.remarks}
                onChange={(e) => setForm((prev) => ({ ...prev, remarks: e.target.value }))}
                rows={3}
                className={inputCls}
                style={inputStyle}
                onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
              />
            </div>

            <div className="mt-6">
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium text-white disabled:opacity-50 transition-colors duration-150"
                style={{ background: "var(--accent)" }}
              >
                <Save size={14} />
                {saving ? "Saving..." : "Save Variance"}
              </button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
