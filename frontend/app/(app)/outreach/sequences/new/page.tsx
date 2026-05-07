"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { showToast } from "@/components/ui/toast";
import { Save, Mail, Clock, GitBranch, X } from "lucide-react";

const inputClass = "w-full px-3 py-2 rounded-lg border text-sm outline-none transition-colors duration-150";
const inputStyle = { borderColor: "var(--border-primary)", background: "var(--bg-card)", color: "var(--text-primary)" };

interface StepDraft { step_type: "email" | "wait" | "condition"; subject: string; body: string; wait_days: number; condition: string; }
const EMPTY_STEP: StepDraft = { step_type: "email", subject: "", body: "", wait_days: 1, condition: "" };

export default function NewSequencePage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [name, setName] = useState("");
  const [steps, setSteps] = useState<StepDraft[]>([{ ...EMPTY_STEP }]);

  function updateStep(index: number, field: keyof StepDraft, value: unknown) { setSteps((prev) => prev.map((s, i) => (i === index ? { ...s, [field]: value } : s))); }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) { showToast("Sequence name is required", "error"); return; }
    setSaving(true);
    try {
      const resp = await api.post("/api/outreach/sequences", { name, steps: steps.map((s, i) => ({ step_order: i + 1, step_type: s.step_type, subject: s.step_type === "email" ? s.subject : null, body: s.step_type === "email" ? s.body : null, wait_days: s.step_type === "wait" ? s.wait_days : null, condition: s.step_type === "condition" ? s.condition : null })) });
      if (resp.ok) { const created = await resp.json(); showToast("Sequence created", "success"); router.push(`/outreach/sequences/${created.id}`); }
      else { const data = await resp.json().catch(() => null); showToast(data?.detail || "Failed to create sequence", "error"); }
    } catch { showToast("Connection error", "error"); } finally { setSaving(false); }
  }

  const stepIcons = { email: Mail, wait: Clock, condition: GitBranch };

  return (
    <div>
      <PageHeader title="New Sequence" breadcrumbs={[{ label: "Outreach", href: "/outreach" }, { label: "Sequences", href: "/outreach/sequences" }, { label: "New" }]} actions={<Link href="/outreach/sequences" className="text-sm" style={{ color: "var(--text-muted)" }}>Cancel</Link>} />

      <form onSubmit={handleSubmit} className="space-y-6">
        <Card>
          <CardContent className="p-6">
            <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-secondary)" }}>Sequence Name *</label>
            <input type="text" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Paper & Pulp Intro Series" className={inputClass} style={inputStyle} />
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Steps</CardTitle></CardHeader>
          <CardContent>
            <div className="space-y-3">
              {steps.map((step, i) => {
                const Icon = stepIcons[step.step_type];
                return (
                  <div key={i}>
                    <div className="rounded-lg border p-4" style={{ borderColor: "var(--border-primary)" }}>
                      <div className="flex justify-between items-center mb-3">
                        <div className="flex items-center gap-2">
                          <span className="w-6 h-6 rounded-full flex items-center justify-center text-xs font-medium" style={{ background: "var(--bg-elevated)", color: "var(--text-secondary)" }}>{i + 1}</span>
                          <select value={step.step_type} onChange={(e) => updateStep(i, "step_type", e.target.value)} className="px-2 py-1 rounded border text-sm" style={inputStyle}>
                            <option value="email">Email</option><option value="wait">Wait</option><option value="condition">Condition</option>
                          </select>
                        </div>
                        {steps.length > 1 && <button type="button" onClick={() => setSteps((p) => p.filter((_, idx) => idx !== i))} style={{ color: "var(--error)" }}><X size={16} /></button>}
                      </div>
                      {step.step_type === "email" && (
                        <div className="space-y-2">
                          <input type="text" value={step.subject} onChange={(e) => updateStep(i, "subject", e.target.value)} placeholder="Email subject" className={inputClass} style={inputStyle} />
                          <textarea value={step.body} onChange={(e) => updateStep(i, "body", e.target.value)} placeholder="Email body (supports {{first_name}}, {{company_name}}, etc.)" rows={4} className={`${inputClass} font-mono`} style={inputStyle} />
                        </div>
                      )}
                      {step.step_type === "wait" && (
                        <div className="flex items-center gap-2"><span className="text-sm" style={{ color: "var(--text-secondary)" }}>Wait</span><input type="number" value={step.wait_days} onChange={(e) => updateStep(i, "wait_days", parseInt(e.target.value) || 1)} min={1} className="w-20 px-2 py-1 rounded border text-sm" style={inputStyle} /><span className="text-sm" style={{ color: "var(--text-secondary)" }}>day(s) before next step</span></div>
                      )}
                      {step.step_type === "condition" && (
                        <select value={step.condition} onChange={(e) => updateStep(i, "condition", e.target.value)} className={inputClass} style={inputStyle}>
                          <option value="">Select condition</option><option value="opened">If opened previous email</option><option value="not_opened">If NOT opened</option><option value="replied">If replied</option><option value="not_replied">If NOT replied</option><option value="clicked">If clicked a link</option>
                        </select>
                      )}
                    </div>
                    {i < steps.length - 1 && <div className="flex justify-center py-1"><div className="w-0.5 h-4" style={{ background: "var(--border-primary)" }} /></div>}
                  </div>
                );
              })}
            </div>
            <div className="flex gap-2 mt-4">
              <button type="button" onClick={() => setSteps((p) => [...p, { ...EMPTY_STEP }])} className="px-3 py-1.5 text-sm rounded-lg border" style={{ color: "var(--accent)", borderColor: "var(--accent)" }}>+ Email Step</button>
              <button type="button" onClick={() => setSteps((p) => [...p, { ...EMPTY_STEP, step_type: "wait" }])} className="px-3 py-1.5 text-sm rounded-lg border" style={{ color: "var(--text-secondary)", borderColor: "var(--border-primary)" }}>+ Wait Step</button>
              <button type="button" onClick={() => setSteps((p) => [...p, { ...EMPTY_STEP, step_type: "condition" }])} className="px-3 py-1.5 text-sm rounded-lg border" style={{ color: "var(--text-secondary)", borderColor: "var(--border-primary)" }}>+ Condition</button>
            </div>
          </CardContent>
        </Card>

        <div className="flex justify-end">
          <button type="submit" disabled={saving} className="inline-flex items-center gap-1.5 rounded-lg px-6 py-2 text-sm font-medium text-white disabled:opacity-50" style={{ background: "var(--accent)" }}><Save size={16} /> {saving ? "Creating..." : "Create Sequence"}</button>
        </div>
      </form>
    </div>
  );
}
