"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Save } from "lucide-react";

const SOURCES = [
  { value: "", label: "Select source" },
  { value: "website", label: "Website" },
  { value: "referral", label: "Referral" },
  { value: "trade_show", label: "Trade Show" },
  { value: "cold_call", label: "Cold Call" },
  { value: "email_campaign", label: "Email Campaign" },
  { value: "linkedin", label: "LinkedIn" },
  { value: "advertisement", label: "Advertisement" },
  { value: "other", label: "Other" },
];

const inputClass =
  "w-full px-3 py-2 rounded-lg border text-sm outline-none transition-colors duration-150";
const inputStyle = {
  borderColor: "var(--border-primary)",
  background: "var(--bg-card)",
  color: "var(--text-primary)",
};
const labelClass = "block text-sm font-medium mb-1";
const labelStyle = { color: "var(--text-secondary)" };

export default function NewLeadPage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({
    contact_name: "",
    company_name: "",
    email: "",
    phone: "",
    title: "",
    source: "",
    notes: "",
  });

  function updateField(field: string, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();

    if (!form.contact_name.trim()) {
      showToast("Contact name is required", "error");
      return;
    }

    setSaving(true);
    try {
      const resp = await api.post("/api/sales/leads", {
        contact_name: form.contact_name,
        company_name: form.company_name || null,
        email: form.email || null,
        phone: form.phone || null,
        title: form.title || null,
        source: form.source || null,
        notes: form.notes || null,
      });
      if (resp.ok) {
        showToast("Lead created", "success");
        router.push("/sales/leads");
      } else {
        const data = await resp.json().catch(() => null);
        showToast(data?.detail || "Failed to create lead", "error");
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
        title="New Lead"
        breadcrumbs={[
          { label: "Sales", href: "/sales" },
          { label: "Leads", href: "/sales/leads" },
          { label: "New" },
        ]}
        actions={
          <Link
            href="/sales/leads"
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
              <div>
                <label className={labelClass} style={labelStyle}>
                  Contact Name *
                </label>
                <input
                  type="text"
                  value={form.contact_name}
                  onChange={(e) => updateField("contact_name", e.target.value)}
                  className={inputClass}
                  style={inputStyle}
                />
              </div>

              <div>
                <label className={labelClass} style={labelStyle}>
                  Company Name
                </label>
                <input
                  type="text"
                  value={form.company_name}
                  onChange={(e) => updateField("company_name", e.target.value)}
                  className={inputClass}
                  style={inputStyle}
                />
              </div>

              <div>
                <label className={labelClass} style={labelStyle}>
                  Email
                </label>
                <input
                  type="email"
                  value={form.email}
                  onChange={(e) => updateField("email", e.target.value)}
                  className={inputClass}
                  style={inputStyle}
                />
              </div>

              <div>
                <label className={labelClass} style={labelStyle}>
                  Phone
                </label>
                <input
                  type="tel"
                  value={form.phone}
                  onChange={(e) => updateField("phone", e.target.value)}
                  className={inputClass}
                  style={inputStyle}
                />
              </div>

              <div>
                <label className={labelClass} style={labelStyle}>
                  Title / Designation
                </label>
                <input
                  type="text"
                  value={form.title}
                  onChange={(e) => updateField("title", e.target.value)}
                  className={inputClass}
                  style={inputStyle}
                />
              </div>

              <div>
                <label className={labelClass} style={labelStyle}>
                  Source
                </label>
                <select
                  value={form.source}
                  onChange={(e) => updateField("source", e.target.value)}
                  className={inputClass}
                  style={inputStyle}
                >
                  {SOURCES.map((s) => (
                    <option key={s.value} value={s.value}>
                      {s.label}
                    </option>
                  ))}
                </select>
              </div>

              <div className="md:col-span-2">
                <label className={labelClass} style={labelStyle}>
                  Notes
                </label>
                <textarea
                  value={form.notes}
                  onChange={(e) => updateField("notes", e.target.value)}
                  rows={3}
                  placeholder="Additional notes about this lead"
                  className={inputClass}
                  style={inputStyle}
                />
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
                {saving ? "Saving..." : "Create Lead"}
              </button>
            </div>
          </CardContent>
        </Card>
      </form>
    </div>
  );
}
