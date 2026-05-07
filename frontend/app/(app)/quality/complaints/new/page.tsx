"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";

const inputClass = "w-full px-3 py-2 rounded-lg text-sm outline-none transition-colors duration-150";
const inputStyle = { background: "var(--bg-primary)", border: "1px solid var(--border-primary)", color: "var(--text-primary)" };
const labelClass = "block text-xs font-medium mb-1";
const labelStyle = { color: "var(--text-muted)" };

const DEPARTMENTS = ["Production", "Quality", "Warehouse", "Logistics", "R&D", "Sales", "Accounts"];
const COMPLAINT_TYPES = ["Quality Issue", "Packaging Defect", "Wrong Product", "Short Shipment", "Contamination", "Documentation Error", "Delivery Delay", "Other"];

export default function FileComplaintPage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [form, setForm] = useState({
    customer_name: "", product_name: "", batch_number: "", complaint_description: "",
    severity: "medium", departments: [] as string[], complaint_types: [] as string[],
  });

  function update(field: string, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  function toggleArrayField(field: "departments" | "complaint_types", value: string) {
    setForm((prev) => {
      const arr = prev[field];
      const next = arr.includes(value) ? arr.filter((v) => v !== value) : [...arr, value];
      return { ...prev, [field]: next };
    });
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError("");
    try {
      const resp = await api.post("/api/quality/complaints", {
        customer_name: form.customer_name,
        product_name: form.product_name,
        batch_number: form.batch_number || undefined,
        complaint_description: form.complaint_description,
        severity: form.severity,
        department: form.departments.join(", ") || undefined,
        complaint_type: form.complaint_types.join(", ") || undefined,
      });
      if (resp.ok) {
        const data = await resp.json();
        showToast("Complaint filed", "success");
        router.push(`/quality/complaints/${data.id}`);
      } else {
        const err = await resp.json().catch(() => null);
        setError(err?.detail || "Failed to file complaint");
      }
    } catch { setError("Connection error"); }
    finally { setSaving(false); }
  }

  return (
    <div>
      <PageHeader title="File Customer Complaint" breadcrumbs={[{ label: "Quality", href: "/quality" }, { label: "Complaints", href: "/quality/complaints" }, { label: "New" }]} />
      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <Card className="max-w-2xl">
        <CardContent className="p-6">
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className={labelClass} style={labelStyle}>Customer Name *</label>
              <input type="text" required value={form.customer_name} onChange={(e) => update("customer_name", e.target.value)} className={inputClass} style={inputStyle} />
            </div>

            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className={labelClass} style={labelStyle}>Product Name *</label>
                <input type="text" required value={form.product_name} onChange={(e) => update("product_name", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Batch Number</label>
                <input type="text" value={form.batch_number} onChange={(e) => update("batch_number", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
            </div>

            <div>
              <label className={labelClass} style={labelStyle}>Severity</label>
              <select value={form.severity} onChange={(e) => update("severity", e.target.value)} className={inputClass} style={inputStyle}>
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="critical">Critical</option>
              </select>
            </div>

            <div>
              <label className={labelClass} style={labelStyle}>Departments</label>
              <div className="flex flex-wrap gap-2 mt-1">
                {DEPARTMENTS.map((dept) => (
                  <label key={dept} className="flex items-center gap-1.5 text-sm" style={{ color: "var(--text-secondary)" }}>
                    <input type="checkbox" checked={form.departments.includes(dept)} onChange={() => toggleArrayField("departments", dept)} style={{ accentColor: "var(--accent)" }} />
                    {dept}
                  </label>
                ))}
              </div>
            </div>

            <div>
              <label className={labelClass} style={labelStyle}>Complaint Types</label>
              <div className="flex flex-wrap gap-2 mt-1">
                {COMPLAINT_TYPES.map((type) => (
                  <label key={type} className="flex items-center gap-1.5 text-sm" style={{ color: "var(--text-secondary)" }}>
                    <input type="checkbox" checked={form.complaint_types.includes(type)} onChange={() => toggleArrayField("complaint_types", type)} style={{ accentColor: "var(--accent)" }} />
                    {type}
                  </label>
                ))}
              </div>
            </div>

            <div>
              <label className={labelClass} style={labelStyle}>Description *</label>
              <textarea rows={4} required value={form.complaint_description} onChange={(e) => update("complaint_description", e.target.value)} className={inputClass} style={inputStyle} />
            </div>

            <div className="flex gap-3 pt-2">
              <button type="submit" disabled={saving} className="px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50" style={{ background: "var(--accent)", color: "#ffffff" }}>
                {saving ? "Filing..." : "File Complaint"}
              </button>
              <button type="button" onClick={() => router.push("/quality/complaints")} className="px-4 py-2 rounded-lg text-sm font-medium" style={{ background: "var(--bg-card)", color: "var(--text-secondary)", border: "1px solid var(--border-primary)" }}>
                Cancel
              </button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
