"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { StatusTimeline } from "@/components/ui/status-timeline";
import { showToast } from "@/components/ui/toast";
import { Badge } from "@/components/ui/badge";
import { Save, Plus } from "lucide-react";

const inputClass = "w-full px-3 py-2 rounded-lg border text-sm outline-none transition-colors duration-150";
const inputStyle = { borderColor: "var(--border-primary)", background: "var(--bg-card)", color: "var(--text-primary)" };
const labelClass = "block text-sm font-medium mb-1";
const labelStyle = { color: "var(--text-secondary)" };

const VARIABLE_TOKENS = ["{{first_name}}", "{{last_name}}", "{{full_name}}", "{{company_name}}", "{{title}}", "{{city}}", "{{country}}"];

interface EmailAccount { id: string; email: string; provider: string; }

export default function NewCampaignPage() {
  const router = useRouter();
  const [step, setStep] = useState(1);
  const [saving, setSaving] = useState(false);
  const [accounts, setAccounts] = useState<EmailAccount[]>([]);
  const [form, setForm] = useState({ name: "", sender_account_id: "", business_unit: "", subject: "", body: "", is_ab_test: false, daily_limit: 50, skip_weekends: true, schedule_type: "now", scheduled_at: "" });
  const [variants, setVariants] = useState<Array<{ subject: string; body: string; traffic_percent: number }>>([]);
  const totalSteps = 6;

  useEffect(() => { api.get("/api/outreach/accounts").then(async (resp) => { if (resp.ok) setAccounts(unwrapList<EmailAccount>(await resp.json())); }); }, []);

  function updateField(field: string, value: unknown) { setForm((prev) => ({ ...prev, [field]: value })); }

  async function handleSubmit() {
    if (!form.name.trim()) { showToast("Campaign name is required", "error"); return; }
    setSaving(true);
    try {
      const resp = await api.post("/api/outreach/campaigns", { ...form, variants: form.is_ab_test ? variants : undefined });
      if (resp.ok) { const created = await resp.json(); showToast("Campaign created", "success"); router.push(`/outreach/campaigns/${created.id}`); }
      else { const data = await resp.json().catch(() => null); showToast(data?.detail || "Failed to create campaign", "error"); }
    } catch { showToast("Connection error", "error"); } finally { setSaving(false); }
  }

  const steps = ["Details", "Template", "A/B Test", "Recipients", "Schedule", "Review"].map((label, i) => ({
    label,
    status: (i + 1 < step ? "completed" : i + 1 === step ? "active" : "pending") as "completed" | "active" | "pending",
  }));

  return (
    <div>
      <PageHeader title="New Campaign" breadcrumbs={[{ label: "Outreach", href: "/outreach" }, { label: "Campaigns", href: "/outreach/campaigns" }, { label: "New" }]} actions={<Link href="/outreach/campaigns" className="text-sm" style={{ color: "var(--text-muted)" }}>Cancel</Link>} />

      <StatusTimeline steps={steps} className="mb-6" />

      <Card>
        <CardContent className="p-6">
          {step === 1 && (
            <div className="space-y-4">
              <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>Campaign Details</h2>
              <div><label className={labelClass} style={labelStyle}>Campaign Name *</label><input type="text" value={form.name} onChange={(e) => updateField("name", e.target.value)} className={inputClass} style={inputStyle} /></div>
              <div><label className={labelClass} style={labelStyle}>Sender Account</label><select value={form.sender_account_id} onChange={(e) => updateField("sender_account_id", e.target.value)} className={inputClass} style={inputStyle}><option value="">Select account</option>{accounts.map((a) => <option key={a.id} value={a.id}>{a.email} ({a.provider})</option>)}</select></div>
              <div><label className={labelClass} style={labelStyle}>Business Unit</label><select value={form.business_unit} onChange={(e) => updateField("business_unit", e.target.value)} className={inputClass} style={inputStyle}><option value="">Select BU</option><option value="Paper & Pulp">Paper &amp; Pulp</option><option value="Environment & Water">Environment &amp; Water</option><option value="Textiles">Textiles</option><option value="Pharmaceutical">Pharmaceutical</option><option value="Home & Personal Care">Home &amp; Personal Care</option><option value="Flavors & Fragrances">Flavors &amp; Fragrances</option></select></div>
            </div>
          )}

          {step === 2 && (
            <div className="space-y-4">
              <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>Email Template</h2>
              <div><label className={labelClass} style={labelStyle}>Subject</label><input type="text" value={form.subject} onChange={(e) => updateField("subject", e.target.value)} className={inputClass} style={inputStyle} /></div>
              <div><label className={labelClass} style={labelStyle}>Body</label><textarea value={form.body} onChange={(e) => updateField("body", e.target.value)} rows={10} className={`${inputClass} font-mono`} style={inputStyle} /></div>
              <div><p className="text-xs mb-2" style={{ color: "var(--text-muted)" }}>Insert variable:</p><div className="flex flex-wrap gap-1">{VARIABLE_TOKENS.map((v) => <button key={v} type="button" onClick={() => updateField("body", form.body + v)} className="px-2 py-1 text-xs rounded" style={{ background: "var(--bg-elevated)", color: "var(--text-secondary)" }}>{v}</button>)}</div></div>
            </div>
          )}

          {step === 3 && (
            <div className="space-y-4">
              <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>A/B Testing</h2>
              <label className="flex items-center gap-2"><input type="checkbox" checked={form.is_ab_test} onChange={(e) => updateField("is_ab_test", e.target.checked)} className="rounded" /><span className="text-sm" style={{ color: "var(--text-secondary)" }}>Enable A/B testing</span></label>
              {form.is_ab_test && (
                <div className="space-y-4">
                  {variants.map((v, i) => (
                    <Card key={i}><CardContent className="p-4 space-y-2">
                      <p className="text-sm font-medium" style={{ color: "var(--text-secondary)" }}>Variant {String.fromCharCode(66 + i)}</p>
                      <input type="text" value={v.subject} onChange={(e) => { const u = [...variants]; u[i] = { ...u[i], subject: e.target.value }; setVariants(u); }} placeholder="Subject" className={inputClass} style={inputStyle} />
                      <textarea value={v.body} onChange={(e) => { const u = [...variants]; u[i] = { ...u[i], body: e.target.value }; setVariants(u); }} placeholder="Body" rows={4} className={`${inputClass} font-mono`} style={inputStyle} />
                      <div className="flex items-center gap-2"><label className="text-xs" style={{ color: "var(--text-muted)" }}>Traffic %</label><input type="number" value={v.traffic_percent} onChange={(e) => { const u = [...variants]; u[i] = { ...u[i], traffic_percent: parseInt(e.target.value) || 0 }; setVariants(u); }} className="w-20 px-2 py-1 rounded border text-sm" style={inputStyle} /></div>
                    </CardContent></Card>
                  ))}
                  <button type="button" onClick={() => setVariants((p) => [...p, { subject: "", body: "", traffic_percent: Math.floor(100 / (p.length + 2)) }])} className="inline-flex items-center gap-1 text-sm font-medium" style={{ color: "var(--accent)" }}><Plus size={14} /> Add Variant</button>
                </div>
              )}
            </div>
          )}

          {step === 4 && (
            <div className="space-y-4">
              <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>Recipients</h2>
              <p className="text-sm" style={{ color: "var(--text-muted)" }}>Recipients will be selected from the unified contact database or uploaded via CSV.</p>
              <p className="text-sm" style={{ color: "var(--text-faint)" }}>Recipient picker integration pending. Contacts can be added after campaign creation.</p>
            </div>
          )}

          {step === 5 && (
            <div className="space-y-4">
              <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>Scheduling</h2>
              <div><label className={labelClass} style={labelStyle}>Send Type</label><select value={form.schedule_type} onChange={(e) => updateField("schedule_type", e.target.value)} className={inputClass} style={inputStyle}><option value="now">Send Now</option><option value="scheduled">Schedule</option></select></div>
              {form.schedule_type === "scheduled" && <div><label className={labelClass} style={labelStyle}>Schedule Date/Time</label><input type="datetime-local" value={form.scheduled_at} onChange={(e) => updateField("scheduled_at", e.target.value)} className={inputClass} style={inputStyle} /></div>}
              <div><label className={labelClass} style={labelStyle}>Daily Limit</label><input type="number" value={form.daily_limit} onChange={(e) => updateField("daily_limit", parseInt(e.target.value) || 0)} className="w-32 px-3 py-2 rounded-lg border text-sm outline-none" style={inputStyle} /></div>
              <label className="flex items-center gap-2"><input type="checkbox" checked={form.skip_weekends} onChange={(e) => updateField("skip_weekends", e.target.checked)} className="rounded" /><span className="text-sm" style={{ color: "var(--text-secondary)" }}>Skip weekends</span></label>
            </div>
          )}

          {step === 6 && (
            <div className="space-y-4">
              <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>Review &amp; Submit</h2>
              <dl className="space-y-2 text-sm">
                {[
                  { label: "Name", value: form.name },
                  { label: "Subject", value: form.subject },
                  { label: "A/B Test", value: form.is_ab_test ? `Yes (${variants.length} variants)` : "No" },
                  { label: "Schedule", value: form.schedule_type === "now" ? "Send immediately" : form.scheduled_at || "Not set" },
                  { label: "Daily Limit", value: String(form.daily_limit) },
                ].map(({ label, value }) => (
                  <div key={label} className="flex gap-4"><dt className="w-32" style={{ color: "var(--text-muted)" }}>{label}</dt><dd style={{ color: "var(--text-primary)" }}>{value || "\u2014"}</dd></div>
                ))}
              </dl>
            </div>
          )}

          {/* Navigation */}
          <div className="flex justify-between mt-6 pt-4 border-t" style={{ borderColor: "var(--border-primary)" }}>
            <button type="button" onClick={() => setStep(Math.max(1, step - 1))} disabled={step === 1} className="px-4 py-2 text-sm disabled:opacity-30" style={{ color: "var(--text-secondary)" }}>Back</button>
            {step < totalSteps ? (
              <button type="button" onClick={() => setStep(Math.min(totalSteps, step + 1))} className="rounded-lg px-4 py-2 text-sm font-medium text-white" style={{ background: "var(--accent)" }}>Next</button>
            ) : (
              <button type="button" onClick={handleSubmit} disabled={saving} className="inline-flex items-center gap-1.5 rounded-lg px-6 py-2 text-sm font-medium text-white disabled:opacity-50" style={{ background: "var(--accent)" }}><Save size={16} /> {saving ? "Creating..." : "Create Campaign"}</button>
            )}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
