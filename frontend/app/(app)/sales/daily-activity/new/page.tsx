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

interface ActivityEntry {
  activity_type: string;
  company_name: string;
  contact_name: string;
  description: string;
  outcome: string;
}

const emptyEntry: ActivityEntry = { activity_type: "call", company_name: "", contact_name: "", description: "", outcome: "" };

export default function NewDailyActivityPage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({
    report_date: new Date().toISOString().split("T")[0],
    summary: "",
    total_collections: 0,
  });
  const [entries, setEntries] = useState<ActivityEntry[]>([{ ...emptyEntry }]);

  function updateField(field: string, value: string | number) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  function updateEntry(idx: number, field: keyof ActivityEntry, value: string) {
    setEntries((prev) => prev.map((e, i) => (i === idx ? { ...e, [field]: value } : e)));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!form.report_date) { showToast("Report date is required", "error"); return; }
    setSaving(true);
    try {
      const resp = await api.post("/api/sales/daily-activity", {
        ...form,
        entries: entries.filter((e) => e.company_name.trim() || e.description.trim()),
      });
      if (resp.ok) {
        showToast("Report submitted", "success");
        router.push("/sales/daily-activity");
      } else {
        const data = await resp.json().catch(() => null);
        showToast(data?.detail || "Failed to submit report", "error");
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
        title="Submit Daily Activity"
        breadcrumbs={[
          { label: "Sales", href: "/sales" },
          { label: "Daily Activity", href: "/sales/daily-activity" },
          { label: "New" },
        ]}
        actions={<Link href="/sales/daily-activity" className="text-sm" style={{ color: "var(--text-muted)" }}>Cancel</Link>}
      />

      <form onSubmit={handleSubmit} className="space-y-6">
        <Card>
          <CardHeader><CardTitle>Report Details</CardTitle></CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <label className={labelClass} style={labelStyle}>Report Date *</label>
                <input type="date" value={form.report_date} onChange={(e) => updateField("report_date", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Collections (INR)</label>
                <input type="number" value={form.total_collections} onChange={(e) => updateField("total_collections", parseFloat(e.target.value) || 0)} className={inputClass} style={inputStyle} />
              </div>
              <div />
              <div className="md:col-span-3">
                <label className={labelClass} style={labelStyle}>Day Summary</label>
                <textarea value={form.summary} onChange={(e) => updateField("summary", e.target.value)} rows={2} placeholder="Key highlights of the day" className={inputClass} style={inputStyle} />
              </div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between w-full">
              <CardTitle>Activities</CardTitle>
              <button type="button" onClick={() => setEntries((p) => [...p, { ...emptyEntry }])} className="inline-flex items-center gap-1 text-sm font-medium" style={{ color: "var(--accent)" }}>
                <Plus size={14} /> Add Entry
              </button>
            </div>
          </CardHeader>
          <CardContent>
            <div className="space-y-4">
              {entries.map((entry, i) => (
                <div key={i} className="rounded-lg border p-4" style={{ borderColor: "var(--border-primary)" }}>
                  <div className="flex justify-between items-center mb-3">
                    <span className="text-sm font-medium" style={{ color: "var(--text-secondary)" }}>Activity {i + 1}</span>
                    {entries.length > 1 && (
                      <button type="button" onClick={() => setEntries((p) => p.filter((_, idx) => idx !== i))} style={{ color: "var(--error)" }}><X size={16} /></button>
                    )}
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                    <div>
                      <label className="block text-xs mb-1" style={{ color: "var(--text-muted)" }}>Type</label>
                      <select value={entry.activity_type} onChange={(e) => updateEntry(i, "activity_type", e.target.value)} className={inputClass} style={inputStyle}>
                        <option value="call">Call</option>
                        <option value="visit">Visit</option>
                        <option value="email">Email</option>
                        <option value="meeting">Meeting</option>
                        <option value="order">Order</option>
                        <option value="collection">Collection</option>
                        <option value="other">Other</option>
                      </select>
                    </div>
                    <div>
                      <label className="block text-xs mb-1" style={{ color: "var(--text-muted)" }}>Company</label>
                      <input type="text" value={entry.company_name} onChange={(e) => updateEntry(i, "company_name", e.target.value)} className={inputClass} style={inputStyle} />
                    </div>
                    <div>
                      <label className="block text-xs mb-1" style={{ color: "var(--text-muted)" }}>Contact</label>
                      <input type="text" value={entry.contact_name} onChange={(e) => updateEntry(i, "contact_name", e.target.value)} className={inputClass} style={inputStyle} />
                    </div>
                    <div className="md:col-span-2">
                      <label className="block text-xs mb-1" style={{ color: "var(--text-muted)" }}>Description</label>
                      <input type="text" value={entry.description} onChange={(e) => updateEntry(i, "description", e.target.value)} placeholder="What was discussed/done" className={inputClass} style={inputStyle} />
                    </div>
                    <div>
                      <label className="block text-xs mb-1" style={{ color: "var(--text-muted)" }}>Outcome</label>
                      <input type="text" value={entry.outcome} onChange={(e) => updateEntry(i, "outcome", e.target.value)} placeholder="Result/next step" className={inputClass} style={inputStyle} />
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>

        <div className="flex justify-end">
          <button type="submit" disabled={saving} className="inline-flex items-center gap-1.5 rounded-lg px-6 py-2 text-sm font-medium text-white disabled:opacity-50 transition-colors duration-150" style={{ background: "var(--accent)" }}>
            <Save size={16} /> {saving ? "Submitting..." : "Submit Report"}
          </button>
        </div>
      </form>
    </div>
  );
}
