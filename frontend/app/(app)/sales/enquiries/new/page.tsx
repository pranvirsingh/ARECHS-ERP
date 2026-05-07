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

interface ProductRow {
  category: string;
  sub_category: string;
  product: string;
  quantity: string;
  unit: string;
}

export default function NewEnquiryPage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({
    subject: "", company: "", contact_name: "", status: "open", priority: "medium",
    source: "", business_unit: "", notes: "", next_follow_up: "",
  });
  const [products, setProducts] = useState<ProductRow[]>([
    { category: "", sub_category: "", product: "", quantity: "", unit: "kg" },
  ]);

  function updateField(field: string, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  function updateProduct(index: number, field: keyof ProductRow, value: string) {
    setProducts((prev) => prev.map((p, i) => (i === index ? { ...p, [field]: value } : p)));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!form.subject.trim()) { showToast("Subject is required", "error"); return; }
    setSaving(true);
    try {
      const resp = await api.post("/api/sales/enquiries", {
        ...form,
        products: products.filter((p) => p.product.trim()),
      });
      if (resp.ok) {
        const created = await resp.json();
        showToast("Enquiry created", "success");
        router.push(`/sales/enquiries/${created.id}`);
      } else {
        const data = await resp.json().catch(() => null);
        showToast(data?.detail || "Failed to create enquiry", "error");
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
        title="New Enquiry"
        breadcrumbs={[
          { label: "Sales", href: "/sales" },
          { label: "Enquiries", href: "/sales/enquiries" },
          { label: "New" },
        ]}
        actions={<Link href="/sales/enquiries" className="text-sm" style={{ color: "var(--text-muted)" }}>Cancel</Link>}
      />

      <form onSubmit={handleSubmit} className="space-y-6">
        <Card>
          <CardHeader><CardTitle>Enquiry Details</CardTitle></CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="md:col-span-2">
                <label className={labelClass} style={labelStyle}>Subject *</label>
                <input type="text" value={form.subject} onChange={(e) => updateField("subject", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Company</label>
                <input type="text" value={form.company} onChange={(e) => updateField("company", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Contact Name</label>
                <input type="text" value={form.contact_name} onChange={(e) => updateField("contact_name", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Status</label>
                <select value={form.status} onChange={(e) => updateField("status", e.target.value)} className={inputClass} style={inputStyle}>
                  <option value="open">Open</option>
                  <option value="in_progress">In Progress</option>
                  <option value="quoted">Quoted</option>
                  <option value="won">Won</option>
                  <option value="lost">Lost</option>
                  <option value="closed">Closed</option>
                </select>
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Priority</label>
                <select value={form.priority} onChange={(e) => updateField("priority", e.target.value)} className={inputClass} style={inputStyle}>
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                </select>
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Source</label>
                <input type="text" value={form.source} onChange={(e) => updateField("source", e.target.value)} placeholder="e.g. CPHI, Website, Referral" className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Business Unit</label>
                <select value={form.business_unit} onChange={(e) => updateField("business_unit", e.target.value)} className={inputClass} style={inputStyle}>
                  <option value="">Select BU</option>
                  <option value="Paper & Pulp">Paper &amp; Pulp</option>
                  <option value="Environment & Water">Environment &amp; Water</option>
                  <option value="Textiles">Textiles</option>
                  <option value="Pharmaceutical">Pharmaceutical</option>
                  <option value="Home & Personal Care">Home &amp; Personal Care</option>
                  <option value="Flavors & Fragrances">Flavors &amp; Fragrances</option>
                </select>
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Next Follow-up</label>
                <input type="date" value={form.next_follow_up} onChange={(e) => updateField("next_follow_up", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div className="md:col-span-2">
                <label className={labelClass} style={labelStyle}>Notes</label>
                <textarea value={form.notes} onChange={(e) => updateField("notes", e.target.value)} rows={3} className={inputClass} style={inputStyle} />
              </div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between w-full">
              <CardTitle>Product Requirements</CardTitle>
              <button type="button" onClick={() => setProducts((p) => [...p, { category: "", sub_category: "", product: "", quantity: "", unit: "kg" }])} className="inline-flex items-center gap-1 text-sm font-medium" style={{ color: "var(--accent)" }}>
                <Plus size={14} /> Add Row
              </button>
            </div>
          </CardHeader>
          <CardContent>
            <div className="space-y-3">
              {products.map((p, i) => (
                <div key={i} className="grid grid-cols-12 gap-2 items-end">
                  <div className="col-span-3">
                    {i === 0 && <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Category</label>}
                    <input type="text" value={p.category} onChange={(e) => updateProduct(i, "category", e.target.value)} placeholder="Category" className={inputClass} style={inputStyle} />
                  </div>
                  <div className="col-span-2">
                    {i === 0 && <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Sub-Cat</label>}
                    <input type="text" value={p.sub_category} onChange={(e) => updateProduct(i, "sub_category", e.target.value)} placeholder="Sub-Cat" className={inputClass} style={inputStyle} />
                  </div>
                  <div className="col-span-3">
                    {i === 0 && <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Product</label>}
                    <input type="text" value={p.product} onChange={(e) => updateProduct(i, "product", e.target.value)} placeholder="Product name" className={inputClass} style={inputStyle} />
                  </div>
                  <div className="col-span-2">
                    {i === 0 && <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Qty</label>}
                    <input type="text" value={p.quantity} onChange={(e) => updateProduct(i, "quantity", e.target.value)} placeholder="Qty" className={inputClass} style={inputStyle} />
                  </div>
                  <div className="col-span-1">
                    {i === 0 && <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Unit</label>}
                    <select value={p.unit} onChange={(e) => updateProduct(i, "unit", e.target.value)} className={inputClass} style={inputStyle}>
                      <option value="kg">kg</option>
                      <option value="mt">MT</option>
                      <option value="ltr">Ltr</option>
                      <option value="pcs">Pcs</option>
                    </select>
                  </div>
                  <div className="col-span-1 flex justify-center">
                    {i === 0 && <label className="block text-xs font-medium mb-1">&nbsp;</label>}
                    {products.length > 1 && (
                      <button type="button" onClick={() => setProducts((prev) => prev.filter((_, idx) => idx !== i))} style={{ color: "var(--error)" }}><X size={16} /></button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>

        <div className="flex justify-end">
          <button type="submit" disabled={saving} className="inline-flex items-center gap-1.5 rounded-lg px-6 py-2 text-sm font-medium text-white disabled:opacity-50 transition-colors duration-150" style={{ background: "var(--accent)" }}>
            <Save size={16} /> {saving ? "Creating..." : "Create Enquiry"}
          </button>
        </div>
      </form>
    </div>
  );
}
