"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Plus, Trash2 } from "lucide-react";

const inputClass = "w-full px-3 py-2 rounded-lg text-sm outline-none transition-colors duration-150";
const inputStyle = { background: "var(--bg-primary)", border: "1px solid var(--border-primary)", color: "var(--text-primary)" };
const labelClass = "block text-xs font-medium mb-1";
const labelStyle = { color: "var(--text-muted)" };

interface ParamRow {
  parameter_name: string;
  unit: string;
  range_from: string;
  range_to: string;
  range_rule: string;
}

export default function CreateSpecificationPage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const [form, setForm] = useState({
    spec_name: "",
    spec_type: "product",
    product_name: "",
    notes: "",
  });

  const [parameters, setParameters] = useState<ParamRow[]>([
    { parameter_name: "", unit: "", range_from: "", range_to: "", range_rule: "between" },
  ]);

  function update(field: string, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  function updateParam(idx: number, field: keyof ParamRow, value: string) {
    setParameters((prev) => prev.map((p, i) => (i === idx ? { ...p, [field]: value } : p)));
  }

  function addParam() {
    setParameters((prev) => [...prev, { parameter_name: "", unit: "", range_from: "", range_to: "", range_rule: "between" }]);
  }

  function removeParam(idx: number) {
    setParameters((prev) => prev.filter((_, i) => i !== idx));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError("");

    const payload = {
      spec_name: form.spec_name,
      spec_type: form.spec_type,
      product_name: form.product_name || undefined,
      notes: form.notes || undefined,
      parameters: parameters
        .filter((p) => p.parameter_name.trim())
        .map((p) => ({
          parameter_name: p.parameter_name,
          unit: p.unit || undefined,
          range_from: p.range_from ? Number(p.range_from) : undefined,
          range_to: p.range_to ? Number(p.range_to) : undefined,
          range_rule: p.range_rule,
        })),
    };

    try {
      const resp = await api.post("/api/quality/specifications", payload);
      if (resp.ok) {
        showToast("Specification created", "success");
        router.push("/quality/specifications");
      } else {
        const err = await resp.json().catch(() => null);
        setError(err?.detail || "Failed to create specification");
      }
    } catch {
      setError("Connection error");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div>
      <PageHeader
        title="New Specification"
        breadcrumbs={[{ label: "Quality", href: "/quality" }, { label: "Specifications", href: "/quality/specifications" }, { label: "New" }]}
      />

      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <Card className="max-w-3xl">
        <CardContent className="p-6">
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className={labelClass} style={labelStyle}>Specification Name *</label>
                <input type="text" required value={form.spec_name} onChange={(e) => update("spec_name", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Type *</label>
                <select value={form.spec_type} onChange={(e) => update("spec_type", e.target.value)} className={inputClass} style={inputStyle}>
                  <option value="product">Product</option>
                  <option value="factory">Factory</option>
                  <option value="marketing">Marketing</option>
                  <option value="raw_material">Raw Material</option>
                </select>
              </div>
            </div>

            <div>
              <label className={labelClass} style={labelStyle}>Product Name</label>
              <input type="text" value={form.product_name} onChange={(e) => update("product_name", e.target.value)} className={inputClass} style={inputStyle} />
            </div>

            <div>
              <label className={labelClass} style={labelStyle}>Notes</label>
              <textarea rows={2} value={form.notes} onChange={(e) => update("notes", e.target.value)} className={inputClass} style={inputStyle} />
            </div>

            <div>
              <div className="flex items-center justify-between mb-3">
                <h3 className="text-sm font-medium" style={{ color: "var(--text-secondary)" }}>Parameter Ranges</h3>
                <button type="button" onClick={addParam} className="inline-flex items-center gap-1 px-2 py-1 rounded text-xs font-medium" style={{ color: "var(--accent)" }}>
                  <Plus size={14} /> Add Parameter
                </button>
              </div>

              <div className="space-y-3">
                {parameters.map((p, idx) => (
                  <div key={idx} className="flex items-end gap-2 p-3 rounded-lg" style={{ background: "var(--bg-elevated)" }}>
                    <div className="flex-1">
                      <label className={labelClass} style={labelStyle}>Parameter *</label>
                      <input type="text" value={p.parameter_name} onChange={(e) => updateParam(idx, "parameter_name", e.target.value)} className={inputClass} style={inputStyle} placeholder="e.g. pH" />
                    </div>
                    <div className="w-20">
                      <label className={labelClass} style={labelStyle}>Unit</label>
                      <input type="text" value={p.unit} onChange={(e) => updateParam(idx, "unit", e.target.value)} className={inputClass} style={inputStyle} placeholder="%" />
                    </div>
                    <div className="w-24">
                      <label className={labelClass} style={labelStyle}>Min</label>
                      <input type="number" step="any" value={p.range_from} onChange={(e) => updateParam(idx, "range_from", e.target.value)} className={inputClass} style={inputStyle} />
                    </div>
                    <div className="w-24">
                      <label className={labelClass} style={labelStyle}>Max</label>
                      <input type="number" step="any" value={p.range_to} onChange={(e) => updateParam(idx, "range_to", e.target.value)} className={inputClass} style={inputStyle} />
                    </div>
                    <div className="w-28">
                      <label className={labelClass} style={labelStyle}>Rule</label>
                      <select value={p.range_rule} onChange={(e) => updateParam(idx, "range_rule", e.target.value)} className={inputClass} style={inputStyle}>
                        <option value="between">Between</option>
                        <option value="min">Min Only</option>
                        <option value="max">Max Only</option>
                        <option value="exact">Exact</option>
                      </select>
                    </div>
                    {parameters.length > 1 && (
                      <button type="button" onClick={() => removeParam(idx)} className="p-2 rounded" style={{ color: "var(--error)" }}>
                        <Trash2 size={16} />
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>

            <div className="flex gap-3 pt-2">
              <button type="submit" disabled={saving} className="px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50" style={{ background: "var(--accent)", color: "#ffffff" }}>
                {saving ? "Creating..." : "Create Specification"}
              </button>
              <button type="button" onClick={() => router.push("/quality/specifications")} className="px-4 py-2 rounded-lg text-sm font-medium" style={{ background: "var(--bg-card)", color: "var(--text-secondary)", border: "1px solid var(--border-primary)" }}>
                Cancel
              </button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
