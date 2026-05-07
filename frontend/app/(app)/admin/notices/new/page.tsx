"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Save } from "lucide-react";

const inputClass =
  "w-full px-3 py-2 rounded-lg border text-sm outline-none transition-colors duration-150";
const inputStyle = {
  borderColor: "var(--border-primary)",
  background: "var(--bg-card)",
  color: "var(--text-primary)",
};
const labelClass = "block text-sm font-medium mb-1";
const labelStyle = { color: "var(--text-secondary)" };

export default function NewNoticePage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);

  const [form, setForm] = useState({
    title: "",
    body: "",
    publish_date: new Date().toISOString().slice(0, 10),
    expiry_date: "",
    is_pinned: false,
  });

  function updateField(field: string, value: string | boolean) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();

    if (!form.title.trim()) {
      showToast("Title is required", "error");
      return;
    }
    if (!form.publish_date) {
      showToast("Publish date is required", "error");
      return;
    }

    setSaving(true);
    try {
      const resp = await api.post("/api/admin/notices", {
        title: form.title,
        body: form.body || null,
        category: null,
        is_pinned: form.is_pinned,
        publish_date: form.publish_date,
        expiry_date: form.expiry_date || null,
      });
      if (resp.ok) {
        showToast("Notice created", "success");
        router.push("/admin/notices");
      } else {
        const data = await resp.json().catch(() => null);
        showToast(data?.detail || "Failed to create notice", "error");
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
        title="New Notice"
        breadcrumbs={[
          { label: "Admin", href: "/admin" },
          { label: "Notices", href: "/admin/notices" },
          { label: "New" },
        ]}
        actions={
          <Link
            href="/admin/notices"
            className="text-sm transition-colors duration-150"
            style={{ color: "var(--text-muted)" }}
          >
            Cancel
          </Link>
        }
      />

      <form onSubmit={handleSubmit}>
        <Card>
          <CardContent className="p-6">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="md:col-span-2">
                <label className={labelClass} style={labelStyle}>
                  Title *
                </label>
                <input
                  type="text"
                  value={form.title}
                  onChange={(e) => updateField("title", e.target.value)}
                  placeholder="Notice title"
                  className={inputClass}
                  style={inputStyle}
                />
              </div>

              <div className="md:col-span-2">
                <label className={labelClass} style={labelStyle}>
                  Body
                </label>
                <textarea
                  value={form.body}
                  onChange={(e) => updateField("body", e.target.value)}
                  rows={5}
                  placeholder="Notice content"
                  className={inputClass}
                  style={inputStyle}
                />
              </div>

              <div>
                <label className={labelClass} style={labelStyle}>
                  Publish Date *
                </label>
                <input
                  type="date"
                  value={form.publish_date}
                  onChange={(e) => updateField("publish_date", e.target.value)}
                  className={inputClass}
                  style={inputStyle}
                />
              </div>

              <div>
                <label className={labelClass} style={labelStyle}>
                  Expiry Date
                </label>
                <input
                  type="date"
                  value={form.expiry_date}
                  onChange={(e) => updateField("expiry_date", e.target.value)}
                  className={inputClass}
                  style={inputStyle}
                />
              </div>

              <div className="flex items-center gap-2 pt-5">
                <input
                  type="checkbox"
                  id="is_pinned"
                  checked={form.is_pinned}
                  onChange={(e) => updateField("is_pinned", e.target.checked)}
                  className="rounded"
                  style={{ accentColor: "var(--accent)" }}
                />
                <label
                  htmlFor="is_pinned"
                  className="text-sm"
                  style={{ color: "var(--text-primary)" }}
                >
                  Pin this notice
                </label>
              </div>
            </div>

            <div className="mt-6 flex justify-end">
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center gap-1.5 rounded-lg px-6 py-2 text-sm font-medium text-white disabled:opacity-50 transition-colors duration-150"
                style={{ background: "var(--accent)" }}
              >
                <Save size={16} />
                {saving ? "Publishing..." : "Publish Notice"}
              </button>
            </div>
          </CardContent>
        </Card>
      </form>
    </div>
  );
}
