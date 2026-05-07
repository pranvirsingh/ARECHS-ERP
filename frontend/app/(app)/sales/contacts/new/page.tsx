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

export default function NewContactPage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({
    first_name: "",
    last_name: "",
    email: "",
    phone: "",
    title: "",
    company: "",
    website: "",
    linkedin_url: "",
    contact_type: "lead",
    address: "",
    city: "",
    state: "",
    country: "",
    notes: "",
  });

  function updateField(field: string, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!form.first_name.trim()) {
      showToast("First name is required", "error");
      return;
    }
    setSaving(true);
    try {
      const resp = await api.post("/api/sales/contacts", {
        ...form,
        full_name: [form.first_name, form.last_name].filter(Boolean).join(" "),
      });
      if (resp.ok) {
        const created = await resp.json();
        showToast("Contact created", "success");
        router.push(`/sales/contacts/${created.id}`);
      } else {
        const data = await resp.json().catch(() => null);
        showToast(data?.detail || "Failed to create contact", "error");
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
        title="New Contact"
        breadcrumbs={[
          { label: "Sales", href: "/sales" },
          { label: "Contacts", href: "/sales/contacts" },
          { label: "New" },
        ]}
        actions={
          <Link
            href="/sales/contacts"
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
                <label className={labelClass} style={labelStyle}>First Name *</label>
                <input type="text" value={form.first_name} onChange={(e) => updateField("first_name", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Last Name</label>
                <input type="text" value={form.last_name} onChange={(e) => updateField("last_name", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Email</label>
                <input type="email" value={form.email} onChange={(e) => updateField("email", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Phone</label>
                <input type="tel" value={form.phone} onChange={(e) => updateField("phone", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Title / Designation</label>
                <input type="text" value={form.title} onChange={(e) => updateField("title", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Company</label>
                <input type="text" value={form.company} onChange={(e) => updateField("company", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Website</label>
                <input type="url" value={form.website} onChange={(e) => updateField("website", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>LinkedIn URL</label>
                <input type="url" value={form.linkedin_url} onChange={(e) => updateField("linkedin_url", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Contact Type</label>
                <select value={form.contact_type} onChange={(e) => updateField("contact_type", e.target.value)} className={inputClass} style={inputStyle}>
                  <option value="lead">Lead</option>
                  <option value="customer">Customer</option>
                  <option value="distributor_contact">Distributor Contact</option>
                  <option value="field_contact">Field Contact</option>
                  <option value="prospect">Prospect</option>
                </select>
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Country</label>
                <input type="text" value={form.country} onChange={(e) => updateField("country", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>State</label>
                <input type="text" value={form.state} onChange={(e) => updateField("state", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>City</label>
                <input type="text" value={form.city} onChange={(e) => updateField("city", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div className="md:col-span-2">
                <label className={labelClass} style={labelStyle}>Address</label>
                <input type="text" value={form.address} onChange={(e) => updateField("address", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div className="md:col-span-2">
                <label className={labelClass} style={labelStyle}>Notes</label>
                <textarea value={form.notes} onChange={(e) => updateField("notes", e.target.value)} rows={3} className={inputClass} style={inputStyle} />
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
                {saving ? "Saving..." : "Create Contact"}
              </button>
            </div>
          </CardContent>
        </Card>
      </form>
    </div>
  );
}
