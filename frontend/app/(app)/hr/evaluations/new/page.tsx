"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, getList } from "@/lib/api";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Save, Plus, Trash2, Target, TrendingUp } from "lucide-react";

interface Employee {
  id: string;
  full_name: string;
  employee_code: string;
}

interface KraItem {
  description: string;
  target: string;
  actual: string;
  rating: string;
}

interface KpiItem {
  metric: string;
  target: string;
  actual: string;
  unit: string;
}

const PERIODS = [
  "Q1 FY25-26", "Q2 FY25-26", "Q3 FY25-26", "Q4 FY25-26",
  "H1 FY25-26", "H2 FY25-26", "Annual FY25-26",
  "Q1 FY26-27", "Q2 FY26-27", "Q3 FY26-27", "Q4 FY26-27",
  "H1 FY26-27", "H2 FY26-27", "Annual FY26-27",
];

export default function NewEvaluationPage() {
  const router = useRouter();
  const { user } = useAuth();
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [saving, setSaving] = useState(false);

  const [form, setForm] = useState({
    employee_id: "",
    evaluation_period: "",
    strengths: "",
    weaknesses: "",
    training_details: "",
    skill_development: "",
    behaviour_aspects: "",
    next_position: "",
    increment_monthly: "",
  });

  const [kras, setKras] = useState<KraItem[]>([
    { description: "", target: "", actual: "", rating: "" },
  ]);
  const [kpis, setKpis] = useState<KpiItem[]>([
    { metric: "", target: "", actual: "", unit: "" },
  ]);

  useEffect(() => {
    getList<Employee>("/api/hr/employees").then(setEmployees);
  }, []);

  const inputStyle: React.CSSProperties = {
    background: "var(--bg-input)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  const handleSave = async () => {
    if (!form.employee_id || !form.evaluation_period) {
      showToast("Employee and evaluation period are required", "warning");
      return;
    }
    setSaving(true);
    try {
      const resp = await api.post("/api/hr/evaluations", {
        employee_id: form.employee_id,
        evaluation_period: form.evaluation_period,
        strengths: form.strengths,
        weaknesses: form.weaknesses,
        kra: JSON.stringify(kras.filter((k) => k.description)),
        kpi: JSON.stringify(kpis.filter((k) => k.metric)),
        training_details: form.training_details,
        skill_development: form.skill_development,
        behaviour_aspects: form.behaviour_aspects,
        next_position: form.next_position,
        increment_monthly: form.increment_monthly ? Number(form.increment_monthly) : null,
      });
      if (resp.ok) {
        showToast("Evaluation created", "success");
        router.push("/hr/evaluations");
      } else {
        const err = await resp.json().catch(() => null);
        showToast(err?.detail || "Failed to create", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Performance Evaluation"
        subtitle="Set KRAs, KPIs, and review employee performance"
        breadcrumbs={[
          { label: "HR & Payroll", href: "/hr" },
          { label: "Evaluations", href: "/hr/evaluations" },
          { label: "New" },
        ]}
        actions={
          <button
            onClick={handleSave}
            disabled={saving}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Save size={16} />
            {saving ? "Saving..." : "Save Evaluation"}
          </button>
        }
      />

      {/* Basic Info */}
      <Card className="mb-4">
        <CardContent className="p-6">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div>
              <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
                Employee
              </label>
              <select
                value={form.employee_id}
                onChange={(e) => setForm({ ...form, employee_id: e.target.value })}
                className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                style={inputStyle}
                required
              >
                <option value="">Select employee...</option>
                {employees.map((e) => (
                  <option key={e.id} value={e.id}>
                    {e.full_name} ({e.employee_code})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
                Evaluation Period
              </label>
              <select
                value={form.evaluation_period}
                onChange={(e) => setForm({ ...form, evaluation_period: e.target.value })}
                className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                style={inputStyle}
                required
              >
                <option value="">Select period...</option>
                {PERIODS.map((p) => (
                  <option key={p} value={p}>{p}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
                Recommended Increment (Monthly)
              </label>
              <input
                type="number"
                value={form.increment_monthly}
                onChange={(e) => setForm({ ...form, increment_monthly: e.target.value })}
                placeholder="e.g. 2500"
                className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                style={inputStyle}
              />
            </div>
          </div>
        </CardContent>
      </Card>

      {/* KRAs */}
      <Card className="mb-4">
        <CardHeader className="flex flex-row items-center justify-between pb-3">
          <CardTitle className="text-sm flex items-center gap-2">
            <Target size={16} style={{ color: "var(--accent)" }} />
            Key Result Areas (KRAs)
          </CardTitle>
          <button
            type="button"
            onClick={() => setKras([...kras, { description: "", target: "", actual: "", rating: "" }])}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium border rounded-lg"
            style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
          >
            <Plus size={12} /> Add KRA
          </button>
        </CardHeader>
        <CardContent className="space-y-3">
          {kras.map((kra, idx) => (
            <div key={idx} className="grid grid-cols-12 gap-2 items-start">
              <div className="col-span-5">
                {idx === 0 && <label className="block text-[10px] font-medium uppercase mb-1" style={{ color: "var(--text-faint)" }}>Description</label>}
                <input
                  value={kra.description}
                  onChange={(e) => { const n = [...kras]; n[idx].description = e.target.value; setKras(n); }}
                  placeholder="e.g. Increase customer retention rate"
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                  style={inputStyle}
                />
              </div>
              <div className="col-span-2">
                {idx === 0 && <label className="block text-[10px] font-medium uppercase mb-1" style={{ color: "var(--text-faint)" }}>Target</label>}
                <input
                  value={kra.target}
                  onChange={(e) => { const n = [...kras]; n[idx].target = e.target.value; setKras(n); }}
                  placeholder="e.g. 85%"
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                  style={inputStyle}
                />
              </div>
              <div className="col-span-2">
                {idx === 0 && <label className="block text-[10px] font-medium uppercase mb-1" style={{ color: "var(--text-faint)" }}>Actual</label>}
                <input
                  value={kra.actual}
                  onChange={(e) => { const n = [...kras]; n[idx].actual = e.target.value; setKras(n); }}
                  placeholder="e.g. 82%"
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                  style={inputStyle}
                />
              </div>
              <div className="col-span-2">
                {idx === 0 && <label className="block text-[10px] font-medium uppercase mb-1" style={{ color: "var(--text-faint)" }}>Rating</label>}
                <select
                  value={kra.rating}
                  onChange={(e) => { const n = [...kras]; n[idx].rating = e.target.value; setKras(n); }}
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                  style={inputStyle}
                >
                  <option value="">--</option>
                  <option value="5">5 - Outstanding</option>
                  <option value="4">4 - Exceeds</option>
                  <option value="3">3 - Meets</option>
                  <option value="2">2 - Below</option>
                  <option value="1">1 - Poor</option>
                </select>
              </div>
              <div className="col-span-1 flex items-end">
                {kras.length > 1 && (
                  <button
                    onClick={() => setKras(kras.filter((_, i) => i !== idx))}
                    className="p-2 rounded transition-colors"
                    style={{ color: "var(--text-muted)" }}
                  >
                    <Trash2 size={14} />
                  </button>
                )}
              </div>
            </div>
          ))}
        </CardContent>
      </Card>

      {/* KPIs */}
      <Card className="mb-4">
        <CardHeader className="flex flex-row items-center justify-between pb-3">
          <CardTitle className="text-sm flex items-center gap-2">
            <TrendingUp size={16} style={{ color: "var(--accent)" }} />
            Key Performance Indicators (KPIs)
          </CardTitle>
          <button
            type="button"
            onClick={() => setKpis([...kpis, { metric: "", target: "", actual: "", unit: "" }])}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium border rounded-lg"
            style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
          >
            <Plus size={12} /> Add KPI
          </button>
        </CardHeader>
        <CardContent className="space-y-3">
          {kpis.map((kpi, idx) => (
            <div key={idx} className="grid grid-cols-12 gap-2 items-start">
              <div className="col-span-4">
                {idx === 0 && <label className="block text-[10px] font-medium uppercase mb-1" style={{ color: "var(--text-faint)" }}>Metric</label>}
                <input
                  value={kpi.metric}
                  onChange={(e) => { const n = [...kpis]; n[idx].metric = e.target.value; setKpis(n); }}
                  placeholder="e.g. Monthly sales volume (MT)"
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                  style={inputStyle}
                />
              </div>
              <div className="col-span-3">
                {idx === 0 && <label className="block text-[10px] font-medium uppercase mb-1" style={{ color: "var(--text-faint)" }}>Target</label>}
                <input
                  value={kpi.target}
                  onChange={(e) => { const n = [...kpis]; n[idx].target = e.target.value; setKpis(n); }}
                  placeholder="e.g. 500"
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                  style={inputStyle}
                />
              </div>
              <div className="col-span-3">
                {idx === 0 && <label className="block text-[10px] font-medium uppercase mb-1" style={{ color: "var(--text-faint)" }}>Actual</label>}
                <input
                  value={kpi.actual}
                  onChange={(e) => { const n = [...kpis]; n[idx].actual = e.target.value; setKpis(n); }}
                  placeholder="e.g. 480"
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                  style={inputStyle}
                />
              </div>
              <div className="col-span-1">
                {idx === 0 && <label className="block text-[10px] font-medium uppercase mb-1" style={{ color: "var(--text-faint)" }}>Unit</label>}
                <input
                  value={kpi.unit}
                  onChange={(e) => { const n = [...kpis]; n[idx].unit = e.target.value; setKpis(n); }}
                  placeholder="MT"
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                  style={inputStyle}
                />
              </div>
              <div className="col-span-1 flex items-end">
                {kpis.length > 1 && (
                  <button
                    onClick={() => setKpis(kpis.filter((_, i) => i !== idx))}
                    className="p-2 rounded transition-colors"
                    style={{ color: "var(--text-muted)" }}
                  >
                    <Trash2 size={14} />
                  </button>
                )}
              </div>
            </div>
          ))}
        </CardContent>
      </Card>

      {/* Qualitative Assessment */}
      <Card className="mb-4">
        <CardHeader><CardTitle className="text-sm">Qualitative Assessment</CardTitle></CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {[
              { label: "Strengths", field: "strengths", placeholder: "Key strengths demonstrated during the period" },
              { label: "Areas for Improvement", field: "weaknesses", placeholder: "Areas where growth is needed" },
              { label: "Training Needs", field: "training_details", placeholder: "Recommended training programs or certifications" },
              { label: "Skill Development Plan", field: "skill_development", placeholder: "Skills to develop in the next period" },
              { label: "Behaviour & Attitude", field: "behaviour_aspects", placeholder: "Teamwork, leadership, punctuality, initiative" },
            ].map(({ label, field, placeholder }) => (
              <div key={field}>
                <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
                  {label}
                </label>
                <textarea
                  value={(form as Record<string, string>)[field] || ""}
                  onChange={(e) => setForm({ ...form, [field]: e.target.value })}
                  rows={3}
                  placeholder={placeholder}
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none resize-none"
                  style={inputStyle}
                />
              </div>
            ))}
            <div>
              <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
                Career Path / Next Position
              </label>
              <input
                type="text"
                value={form.next_position}
                onChange={(e) => setForm({ ...form, next_position: e.target.value })}
                placeholder="e.g. Senior Manager - Production"
                className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                style={inputStyle}
              />
            </div>
          </div>
        </CardContent>
      </Card>

      <div className="flex gap-3">
        <button
          onClick={handleSave}
          disabled={saving}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
          style={{ background: "var(--accent)", color: "#fff" }}
        >
          <Save size={16} />
          {saving ? "Saving..." : "Save Evaluation"}
        </button>
        <button
          onClick={() => router.push("/hr/evaluations")}
          className="px-4 py-2 rounded-lg border text-sm font-medium"
          style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
        >
          Cancel
        </button>
      </div>
    </div>
  );
}
