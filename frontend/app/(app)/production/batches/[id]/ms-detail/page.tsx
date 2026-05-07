"use client";

import { useEffect, useState, useCallback } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { showToast } from "@/components/ui/toast";
import { Skeleton } from "@/components/ui/loading";
import { Beaker, Save, FlaskConical, Droplets, Waves, Wind, Flame } from "lucide-react";
import { LucideIcon } from "lucide-react";

interface Batch {
  id: string;
  batch_no: string;
  product_name: string | null;
  status: string;
}

interface MSDetail {
  reaction: SectionData;
  acid_wash: SectionData;
  caustic_wash: SectionData;
  final_wash: SectionData;
  distillation: SectionData;
}

interface SectionData {
  input_qty: string;
  output_qty: string;
  loss: string;
  yield_percent: string;
  temperature: string;
  duration: string;
  remarks: string;
}

const STATUS_BADGE: Record<string, "info" | "warning" | "success" | "default"> = {
  planned: "info",
  in_progress: "warning",
  produced: "success",
  sent_to_qc: "default",
};

const SECTIONS: { key: keyof MSDetail; label: string; icon: LucideIcon }[] = [
  { key: "reaction", label: "Reaction", icon: FlaskConical },
  { key: "acid_wash", label: "Acid Wash", icon: Droplets },
  { key: "caustic_wash", label: "Caustic Wash", icon: Waves },
  { key: "final_wash", label: "Final Wash", icon: Wind },
  { key: "distillation", label: "Distillation", icon: Flame },
];

const EMPTY_SECTION: SectionData = {
  input_qty: "",
  output_qty: "",
  loss: "",
  yield_percent: "",
  temperature: "",
  duration: "",
  remarks: "",
};

export default function MSDetailPage() {
  const params = useParams();
  const batchId = params.id as string;

  const [batch, setBatch] = useState<Batch | null>(null);
  const [detail, setDetail] = useState<MSDetail>({
    reaction: { ...EMPTY_SECTION },
    acid_wash: { ...EMPTY_SECTION },
    caustic_wash: { ...EMPTY_SECTION },
    final_wash: { ...EMPTY_SECTION },
    distillation: { ...EMPTY_SECTION },
  });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const loadData = useCallback(async () => {
    try {
      const [bRes, dRes] = await Promise.all([
        api.get(`/api/production/batches/${batchId}`),
        api.get(`/api/production/batches/${batchId}/ms-detail`).catch(() => null),
      ]);
      if (bRes.ok) setBatch(await bRes.json());
      if (dRes?.ok) {
        const data = await dRes.json();
        setDetail((prev) => ({
          reaction: data.reaction || prev.reaction,
          acid_wash: data.acid_wash || prev.acid_wash,
          caustic_wash: data.caustic_wash || prev.caustic_wash,
          final_wash: data.final_wash || prev.final_wash,
          distillation: data.distillation || prev.distillation,
        }));
      }
    } catch {
      // handle silently
    } finally {
      setLoading(false);
    }
  }, [batchId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  function updateSection(section: keyof MSDetail, field: keyof SectionData, value: string) {
    setDetail((prev) => ({
      ...prev,
      [section]: { ...prev[section], [field]: value },
    }));
  }

  // Auto-calculate yield when input/output change
  function recalcYield(section: keyof MSDetail) {
    const s = detail[section];
    const input = parseFloat(s.input_qty);
    const output = parseFloat(s.output_qty);
    if (input > 0 && output >= 0) {
      const y = ((output / input) * 100).toFixed(1);
      const loss = (input - output).toFixed(2);
      setDetail((prev) => ({
        ...prev,
        [section]: { ...prev[section], yield_percent: y, loss: loss },
      }));
    }
  }

  async function handleSave() {
    setSaving(true);
    try {
      const res = await api.post(`/api/production/batches/${batchId}/ms-detail`, detail);
      if (res.ok) {
        showToast("MS Plant detail saved", "success");
      } else {
        const errData = await res.json().catch(() => null);
        showToast(errData?.detail || "Failed to save", "error");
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
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-48 w-full" />
          ))}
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
        title={`MS Plant Detail: ${batch.batch_no}`}
        subtitle="Chemical process sections for MS Plant batch."
        breadcrumbs={[
          { label: "Production", href: "/production" },
          { label: "Batches", href: "/production/batches" },
          { label: batch.batch_no, href: `/production/batches/${batchId}` },
          { label: "MS Detail" },
        ]}
        actions={
          <div className="flex items-center gap-2">
            <Badge variant={STATUS_BADGE[batch.status] || "default"}>
              {batch.status.replace(/_/g, " ")}
            </Badge>
            <button
              onClick={handleSave}
              disabled={saving}
              className="inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium text-white disabled:opacity-50 transition-colors duration-150"
              style={{ background: "var(--accent)" }}
            >
              <Save size={14} />
              {saving ? "Saving..." : "Save All"}
            </button>
          </div>
        }
      />

      <div className="space-y-6">
        {SECTIONS.map(({ key, label, icon: Icon }) => {
          const s = detail[key];
          return (
            <Card key={key}>
              <CardHeader>
                <CardTitle>
                  <span className="inline-flex items-center gap-2">
                    <Icon size={16} style={{ color: "var(--accent)" }} />
                    {label}
                    {s.yield_percent && (
                      <Badge
                        variant={
                          parseFloat(s.yield_percent) >= 95
                            ? "success"
                            : parseFloat(s.yield_percent) >= 85
                              ? "warning"
                              : "error"
                        }
                      >
                        {s.yield_percent}% yield
                      </Badge>
                    )}
                  </span>
                </CardTitle>
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
                  <div>
                    <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                      Input Qty
                    </label>
                    <input
                      type="number"
                      step="0.01"
                      value={s.input_qty}
                      onChange={(e) => updateSection(key, "input_qty", e.target.value)}
                      onBlur={() => recalcYield(key)}
                      className={inputCls}
                      style={inputStyle}
                      onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                      Output Qty
                    </label>
                    <input
                      type="number"
                      step="0.01"
                      value={s.output_qty}
                      onChange={(e) => updateSection(key, "output_qty", e.target.value)}
                      onBlur={() => recalcYield(key)}
                      className={inputCls}
                      style={inputStyle}
                      onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                      Loss
                    </label>
                    <input
                      type="number"
                      step="0.01"
                      value={s.loss}
                      readOnly
                      className={inputCls}
                      style={{ ...inputStyle, opacity: 0.7 }}
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                      Yield %
                    </label>
                    <input
                      type="text"
                      value={s.yield_percent}
                      readOnly
                      className={inputCls}
                      style={{ ...inputStyle, opacity: 0.7 }}
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                      Temperature
                    </label>
                    <input
                      type="text"
                      value={s.temperature}
                      onChange={(e) => updateSection(key, "temperature", e.target.value)}
                      className={inputCls}
                      style={inputStyle}
                      onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                      onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                      placeholder="e.g. 85 C"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                      Duration
                    </label>
                    <input
                      type="text"
                      value={s.duration}
                      onChange={(e) => updateSection(key, "duration", e.target.value)}
                      className={inputCls}
                      style={inputStyle}
                      onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                      onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                      placeholder="e.g. 2 hrs"
                    />
                  </div>
                </div>
                <div className="mt-3">
                  <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                    Remarks
                  </label>
                  <input
                    type="text"
                    value={s.remarks}
                    onChange={(e) => updateSection(key, "remarks", e.target.value)}
                    className={inputCls}
                    style={inputStyle}
                    onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                    onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                  />
                </div>
              </CardContent>
            </Card>
          );
        })}
      </div>
    </div>
  );
}
