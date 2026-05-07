"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Plus } from "lucide-react";

export default function RdProjectCreatePage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const [form, setForm] = useState({
    project_name: "",
    product: "",
    priority_level: "medium",
    duration_days: "",
    start_date: "",
    completion_date: "",
    consultant: "",
    description: "",
  });

  function updateField(field: string, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (!form.project_name.trim()) {
      setError("Project name is required.");
      return;
    }
    setSaving(true);
    try {
      const body: Record<string, unknown> = {
        project_name: form.project_name,
        priority_level: form.priority_level,
        product: form.product || null,
        duration_days: form.duration_days ? Number(form.duration_days) : null,
        start_date: form.start_date || null,
        completion_date: form.completion_date || null,
        consultant: form.consultant || null,
      };

      const res = await api.post("/api/quality/research/projects", body);
      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        setError(errData?.detail || "Failed to create project.");
        return;
      }
      showToast("R&D project created successfully", "success");
      router.push("/quality/research");
    } catch {
      setError("Network error. Please try again.");
    } finally {
      setSaving(false);
    }
  }

  const inputStyle: React.CSSProperties = {
    background: "var(--bg-elevated)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  const inputCls = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors duration-150";

  return (
    <div>
      <PageHeader
        title="New R&D Project"
        subtitle="Create a new research and development project."
        breadcrumbs={[
          { label: "Quality", href: "/quality" },
          { label: "R&D Projects", href: "/quality/research" },
          { label: "New" },
        ]}
      />

      <Card className="max-w-2xl">
        <CardContent className="p-6">
          {error && (
            <div
              className="mb-4 p-3 rounded-lg border text-sm"
              style={{
                background: "var(--error-bg)",
                borderColor: "var(--error)",
                color: "var(--error)",
              }}
            >
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit}>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="md:col-span-2">
                <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                  Project Name *
                </label>
                <input
                  type="text"
                  value={form.project_name}
                  onChange={(e) => updateField("project_name", e.target.value)}
                  className={inputCls}
                  style={inputStyle}
                  onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                  onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                  required
                />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                  Product
                </label>
                <input
                  type="text"
                  value={form.product}
                  onChange={(e) => updateField("product", e.target.value)}
                  className={inputCls}
                  style={inputStyle}
                  onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                  onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                  Priority Level
                </label>
                <select
                  value={form.priority_level}
                  onChange={(e) => updateField("priority_level", e.target.value)}
                  className={inputCls}
                  style={inputStyle}
                  onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                  onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                >
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                  <option value="critical">Critical</option>
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                  Duration (days)
                </label>
                <input
                  type="number"
                  value={form.duration_days}
                  onChange={(e) => updateField("duration_days", e.target.value)}
                  className={inputCls}
                  style={inputStyle}
                  onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                  onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                  Start Date
                </label>
                <input
                  type="date"
                  value={form.start_date}
                  onChange={(e) => updateField("start_date", e.target.value)}
                  className={inputCls}
                  style={inputStyle}
                  onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                  onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                  Completion Date
                </label>
                <input
                  type="date"
                  value={form.completion_date}
                  onChange={(e) => updateField("completion_date", e.target.value)}
                  className={inputCls}
                  style={inputStyle}
                  onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                  onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                  Consultant
                </label>
                <input
                  type="text"
                  value={form.consultant}
                  onChange={(e) => updateField("consultant", e.target.value)}
                  className={inputCls}
                  style={inputStyle}
                  onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                  onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                />
              </div>
            </div>

            <div className="mt-4">
              <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                Remarks / Description
              </label>
              <textarea
                value={form.description}
                onChange={(e) => updateField("description", e.target.value)}
                rows={3}
                className={inputCls}
                style={inputStyle}
                onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
              />
            </div>

            <div className="mt-6 flex gap-3">
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium text-white disabled:opacity-50 transition-colors duration-150"
                style={{ background: "var(--accent)" }}
              >
                <Plus size={16} />
                {saving ? "Creating..." : "Create Project"}
              </button>
              <Link
                href="/quality/research"
                className="rounded-lg border px-4 py-2 text-sm transition-colors duration-150"
                style={{
                  background: "var(--bg-elevated)",
                  borderColor: "var(--border-primary)",
                  color: "var(--text-secondary)",
                }}
              >
                Cancel
              </Link>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
