"use client";

import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/loading";
import { showToast } from "@/components/ui/toast";
import { FileText, Plus, Trash2, X, Save } from "lucide-react";

interface Template { id: string; name: string; subject: string; body: string; category: string | null; created_at: string; updated_at: string; }

const VARIABLE_TOKENS = ["{{first_name}}", "{{last_name}}", "{{full_name}}", "{{company_name}}", "{{title}}", "{{city}}", "{{country}}"];
const inputClass = "w-full px-3 py-2 rounded-lg border text-sm outline-none transition-colors duration-150";
const inputStyle = { borderColor: "var(--border-primary)", background: "var(--bg-card)", color: "var(--text-primary)" };

export default function TemplatesPage() {
  const [templates, setTemplates] = useState<Template[]>([]);
  const [loading, setLoading] = useState(true);
  const [categoryFilter, setCategoryFilter] = useState("");
  const [editing, setEditing] = useState<Template | null>(null);
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState({ name: "", subject: "", body: "", category: "" });
  const [saving, setSaving] = useState(false);

  function loadTemplates() {
    setLoading(true);
    const params = new URLSearchParams();
    if (categoryFilter) params.set("category", categoryFilter);
    api.get(`/api/outreach/templates?${params.toString()}`).then(async (resp) => { if (resp.ok) setTemplates(unwrapList<Template>(await resp.json())); }).catch(() => {}).finally(() => setLoading(false));
  }

  useEffect(() => { loadTemplates(); }, [categoryFilter]);

  function startCreate() { setForm({ name: "", subject: "", body: "", category: "" }); setCreating(true); setEditing(null); }
  function startEdit(t: Template) { setForm({ name: t.name, subject: t.subject, body: t.body, category: t.category || "" }); setEditing(t); setCreating(false); }
  function cancelEdit() { setEditing(null); setCreating(false); }

  async function handleSave() {
    if (!form.name.trim()) { showToast("Template name is required", "error"); return; }
    setSaving(true);
    try {
      const resp = editing ? await api.put(`/api/outreach/templates/${editing.id}`, form) : await api.post("/api/outreach/templates", form);
      if (resp.ok) { cancelEdit(); showToast(editing ? "Template updated" : "Template created", "success"); loadTemplates(); }
      else { const data = await resp.json().catch(() => null); showToast(data?.detail || "Failed to save template", "error"); }
    } catch { showToast("Connection error", "error"); } finally { setSaving(false); }
  }

  async function deleteTemplate(id: string) {
    const resp = await api.delete(`/api/outreach/templates/${id}`);
    if (resp.ok) { setTemplates((prev) => prev.filter((t) => t.id !== id)); if (editing?.id === id) cancelEdit(); showToast("Template deleted", "success"); }
  }

  const categories = Array.from(new Set(templates.map((t) => t.category).filter(Boolean)));

  return (
    <div>
      <PageHeader title="Email Templates" breadcrumbs={[{ label: "Outreach", href: "/outreach" }, { label: "Templates" }]} actions={
        <button onClick={startCreate} className="inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium text-white" style={{ background: "var(--accent)" }}><Plus size={16} /> New Template</button>
      } />

      {categories.length > 0 && (
        <div className="flex gap-2 mb-4">
          <button onClick={() => setCategoryFilter("")} className="px-3 py-1.5 text-sm rounded-lg border transition-colors duration-150" style={{ background: !categoryFilter ? "var(--accent)" : "var(--bg-card)", color: !categoryFilter ? "#ffffff" : "var(--text-secondary)", borderColor: !categoryFilter ? "var(--accent)" : "var(--border-primary)" }}>All</button>
          {categories.map((cat) => <button key={cat} onClick={() => setCategoryFilter(cat!)} className="px-3 py-1.5 text-sm rounded-lg border transition-colors duration-150" style={{ background: categoryFilter === cat ? "var(--accent)" : "var(--bg-card)", color: categoryFilter === cat ? "#ffffff" : "var(--text-secondary)", borderColor: categoryFilter === cat ? "var(--accent)" : "var(--border-primary)" }}>{cat}</button>)}
        </div>
      )}

      <div className="flex gap-6">
        <div className={editing || creating ? "w-1/2" : "w-full"}>
          {loading ? (
            <div className="space-y-3">{Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-20 w-full" />)}</div>
          ) : templates.length === 0 ? (
            <EmptyState icon={FileText} title="No templates yet" action={<button onClick={startCreate} className="text-sm font-medium" style={{ color: "var(--accent)" }}>Create your first template</button>} />
          ) : (
            <div className="space-y-3">
              {templates.map((t) => (
                <Card key={t.id} className="cursor-pointer" onClick={() => startEdit(t)} style={{ borderColor: editing?.id === t.id ? "var(--accent)" : undefined }}>
                  <CardContent className="p-4">
                    <div className="flex justify-between items-start">
                      <div>
                        <p className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>{t.name}</p>
                        <p className="text-sm mt-0.5" style={{ color: "var(--text-secondary)" }}>{t.subject}</p>
                        {t.category && <Badge variant="outline" className="mt-1">{t.category}</Badge>}
                      </div>
                      <button onClick={(e) => { e.stopPropagation(); deleteTemplate(t.id); }} style={{ color: "var(--error)" }}><Trash2 size={14} /></button>
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </div>

        {(editing || creating) && (
          <Card className="w-1/2">
            <CardContent className="p-6">
              <div className="flex justify-between items-center mb-4">
                <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>{creating ? "New Template" : "Edit Template"}</h2>
                <button onClick={cancelEdit} style={{ color: "var(--text-muted)" }}><X size={18} /></button>
              </div>
              <div className="space-y-3">
                <div><label className="block text-xs font-medium mb-1" style={{ color: "var(--text-secondary)" }}>Name</label><input type="text" value={form.name} onChange={(e) => setForm((p) => ({ ...p, name: e.target.value }))} className={inputClass} style={inputStyle} /></div>
                <div><label className="block text-xs font-medium mb-1" style={{ color: "var(--text-secondary)" }}>Category</label><input type="text" value={form.category} onChange={(e) => setForm((p) => ({ ...p, category: e.target.value }))} placeholder="e.g. Introduction, Follow-up" className={inputClass} style={inputStyle} /></div>
                <div><label className="block text-xs font-medium mb-1" style={{ color: "var(--text-secondary)" }}>Subject</label><input type="text" value={form.subject} onChange={(e) => setForm((p) => ({ ...p, subject: e.target.value }))} className={inputClass} style={inputStyle} /></div>
                <div><label className="block text-xs font-medium mb-1" style={{ color: "var(--text-secondary)" }}>Body</label><textarea value={form.body} onChange={(e) => setForm((p) => ({ ...p, body: e.target.value }))} rows={10} className={`${inputClass} font-mono`} style={inputStyle} /></div>
                <div><p className="text-xs mb-1" style={{ color: "var(--text-muted)" }}>Insert variable:</p><div className="flex flex-wrap gap-1">{VARIABLE_TOKENS.map((v) => <button key={v} type="button" onClick={() => setForm((p) => ({ ...p, body: p.body + v }))} className="px-2 py-1 text-xs rounded" style={{ background: "var(--bg-elevated)", color: "var(--text-secondary)" }}>{v}</button>)}</div></div>
                <div className="border-t pt-3" style={{ borderColor: "var(--border-primary)" }}>
                  <p className="text-xs font-medium mb-2" style={{ color: "var(--text-secondary)" }}>Preview</p>
                  <div className="rounded-lg p-4 text-sm" style={{ background: "var(--bg-elevated)" }}>
                    <p className="font-medium mb-2" style={{ color: "var(--text-primary)" }}>Subject: {form.subject || "(empty)"}</p>
                    <div className="whitespace-pre-wrap" style={{ color: "var(--text-secondary)" }}>{form.body || "(empty body)"}</div>
                  </div>
                </div>
                <div className="flex justify-end pt-2">
                  <button onClick={handleSave} disabled={saving} className="inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium text-white disabled:opacity-50" style={{ background: "var(--accent)" }}><Save size={16} /> {saving ? "Saving..." : creating ? "Create" : "Save Changes"}</button>
                </div>
              </div>
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}
