"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Save, Plus, X } from "lucide-react";

const inputClass = "w-full px-3 py-2 rounded-lg border text-sm outline-none transition-colors duration-150";
const inputStyle = { borderColor: "var(--border-primary)", background: "var(--bg-card)", color: "var(--text-primary)" };
const labelClass = "block text-sm font-medium mb-1";
const labelStyle = { color: "var(--text-secondary)" };

interface VisitRow {
  company_name: string;
  contact_name: string;
  city: string;
  visit_date: string;
  objective: string;
}

const emptyVisit: VisitRow = { company_name: "", contact_name: "", city: "", visit_date: "", objective: "" };

export default function NewTourPlanPage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({
    title: "",
    region: "",
    start_date: "",
    end_date: "",
    notes: "",
  });
  const [visits, setVisits] = useState<VisitRow[]>([{ ...emptyVisit }]);

  function updateField(field: string, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  function updateVisit(idx: number, field: keyof VisitRow, value: string) {
    setVisits((prev) => prev.map((v, i) => (i === idx ? { ...v, [field]: value } : v)));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!form.title.trim()) { showToast("Title is required", "error"); return; }
    if (!form.start_date || !form.end_date) { showToast("Start and end dates are required", "error"); return; }
    setSaving(true);
    try {
      const resp = await api.post("/api/sales/tour-plans", {
        ...form,
        visits: visits.filter((v) => v.company_name.trim()),
      });
      if (resp.ok) {
        showToast("Tour plan created", "success");
        router.push("/sales/tour-plans");
      } else {
        const data = await resp.json().catch(() => null);
        showToast(data?.detail || "Failed to create tour plan", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div>
      <PageHeader
        title="New Tour Plan"
        breadcrumbs={[
          { label: "Sales", href: "/sales" },
          { label: "Tour Plans", href: "/sales/tour-plans" },
          { label: "New" },
        ]}
        actions={<Link href="/sales/tour-plans" className="text-sm" style={{ color: "var(--text-muted)" }}>Cancel</Link>}
      />

      <form onSubmit={handleSubmit} className="space-y-6">
        <Card>
          <CardHeader><CardTitle>Plan Details</CardTitle></CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="md:col-span-2">
                <label className={labelClass} style={labelStyle}>Title *</label>
                <input type="text" value={form.title} onChange={(e) => updateField("title", e.target.value)} placeholder="e.g. Maharashtra Week 2 Visit" className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Region</label>
                <input type="text" value={form.region} onChange={(e) => updateField("region", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div />
              <div>
                <label className={labelClass} style={labelStyle}>Start Date *</label>
                <input type="date" value={form.start_date} onChange={(e) => updateField("start_date", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>End Date *</label>
                <input type="date" value={form.end_date} onChange={(e) => updateField("end_date", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div className="md:col-span-2">
                <label className={labelClass} style={labelStyle}>Notes</label>
                <textarea value={form.notes} onChange={(e) => updateField("notes", e.target.value)} rows={2} className={inputClass} style={inputStyle} />
              </div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between w-full">
              <CardTitle>Planned Visits</CardTitle>
              <button type="button" onClick={() => setVisits((p) => [...p, { ...emptyVisit }])} className="inline-flex items-center gap-1 text-sm font-medium" style={{ color: "var(--accent)" }}>
                <Plus size={14} /> Add Visit
              </button>
            </div>
          </CardHeader>
          <CardContent>
            <div className="space-y-4">
              {visits.map((v, i) => (
                <div key={i} className="rounded-lg border p-4" style={{ borderColor: "var(--border-primary)" }}>
                  <div className="flex justify-between items-center mb-3">
                    <span className="text-sm font-medium" style={{ color: "var(--text-secondary)" }}>Visit {i + 1}</span>
                    {visits.length > 1 && (
                      <button type="button" onClick={() => setVisits((p) => p.filter((_, idx) => idx !== i))} style={{ color: "var(--error)" }}><X size={16} /></button>
                    )}
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                    <div>
                      <label className="block text-xs mb-1" style={{ color: "var(--text-muted)" }}>Company</label>
                      <input type="text" value={v.company_name} onChange={(e) => updateVisit(i, "company_name", e.target.value)} className={inputClass} style={inputStyle} />
                    </div>
                    <div>
                      <label className="block text-xs mb-1" style={{ color: "var(--text-muted)" }}>Contact</label>
                      <input type="text" value={v.contact_name} onChange={(e) => updateVisit(i, "contact_name", e.target.value)} className={inputClass} style={inputStyle} />
                    </div>
                    <div>
                      <label className="block text-xs mb-1" style={{ color: "var(--text-muted)" }}>City</label>
                      <input type="text" value={v.city} onChange={(e) => updateVisit(i, "city", e.target.value)} className={inputClass} style={inputStyle} />
                    </div>
                    <div>
                      <label className="block text-xs mb-1" style={{ color: "var(--text-muted)" }}>Visit Date</label>
                      <input type="date" value={v.visit_date} onChange={(e) => updateVisit(i, "visit_date", e.target.value)} className={inputClass} style={inputStyle} />
                    </div>
                    <div className="md:col-span-2">
                      <label className="block text-xs mb-1" style={{ color: "var(--text-muted)" }}>Objective</label>
                      <input type="text" value={v.objective} onChange={(e) => updateVisit(i, "objective", e.target.value)} placeholder="Purpose of visit" className={inputClass} style={inputStyle} />
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>

        <div className="flex justify-end">
          <button type="submit" disabled={saving} className="inline-flex items-center gap-1.5 rounded-lg px-6 py-2 text-sm font-medium text-white disabled:opacity-50 transition-colors duration-150" style={{ background: "var(--accent)" }}>
            <Save size={16} /> {saving ? "Creating..." : "Create Tour Plan"}
          </button>
        </div>
      </form>
    </div>
  );
}
