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

interface LineItem {
  product_name: string;
  description: string;
  quantity: number;
  unit: string;
  unit_price: number;
  discount_percent: number;
}

const emptyLine: LineItem = { product_name: "", description: "", quantity: 1, unit: "kg", unit_price: 0, discount_percent: 0 };

export default function NewQuotationPage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({
    enquiry_id: "",
    company: "",
    contact_name: "",
    currency: "INR",
    valid_days: 30,
    payment_terms: "Net 30",
    delivery_terms: "",
    notes: "",
  });
  const [lines, setLines] = useState<LineItem[]>([{ ...emptyLine }]);

  function updateField(field: string, value: string | number) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  function updateLine(idx: number, field: keyof LineItem, value: string | number) {
    setLines((prev) => prev.map((l, i) => (i === idx ? { ...l, [field]: value } : l)));
  }

  function lineTotal(line: LineItem) {
    const subtotal = line.quantity * line.unit_price;
    return subtotal - subtotal * (line.discount_percent / 100);
  }

  const grandTotal = lines.reduce((sum, l) => sum + lineTotal(l), 0);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (lines.every((l) => !l.product_name.trim())) {
      showToast("Add at least one line item", "error");
      return;
    }
    setSaving(true);
    try {
      const resp = await api.post("/api/sales/quotations", {
        ...form,
        line_items: lines.filter((l) => l.product_name.trim()),
        total_amount: grandTotal,
      });
      if (resp.ok) {
        const created = await resp.json();
        showToast("Quotation created", "success");
        router.push(`/sales/quotations/${created.id}`);
      } else {
        const data = await resp.json().catch(() => null);
        showToast(data?.detail || "Failed to create quotation", "error");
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
        title="New Quotation"
        breadcrumbs={[
          { label: "Sales", href: "/sales" },
          { label: "Quotations", href: "/sales/quotations" },
          { label: "New" },
        ]}
        actions={<Link href="/sales/quotations" className="text-sm" style={{ color: "var(--text-muted)" }}>Cancel</Link>}
      />

      <form onSubmit={handleSubmit} className="space-y-6">
        <Card>
          <CardHeader><CardTitle>Quote Details</CardTitle></CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className={labelClass} style={labelStyle}>Company</label>
                <input type="text" value={form.company} onChange={(e) => updateField("company", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Contact Name</label>
                <input type="text" value={form.contact_name} onChange={(e) => updateField("contact_name", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Currency</label>
                <select value={form.currency} onChange={(e) => updateField("currency", e.target.value)} className={inputClass} style={inputStyle}>
                  <option value="INR">INR</option>
                  <option value="USD">USD</option>
                  <option value="EUR">EUR</option>
                </select>
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Valid for (days)</label>
                <input type="number" value={form.valid_days} onChange={(e) => updateField("valid_days", parseInt(e.target.value) || 0)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Payment Terms</label>
                <input type="text" value={form.payment_terms} onChange={(e) => updateField("payment_terms", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Delivery Terms</label>
                <input type="text" value={form.delivery_terms} onChange={(e) => updateField("delivery_terms", e.target.value)} placeholder="e.g. FOB, CIF" className={inputClass} style={inputStyle} />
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
              <CardTitle>Line Items</CardTitle>
              <button type="button" onClick={() => setLines((p) => [...p, { ...emptyLine }])} className="inline-flex items-center gap-1 text-sm font-medium" style={{ color: "var(--accent)" }}>
                <Plus size={14} /> Add Line
              </button>
            </div>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b" style={{ borderColor: "var(--border-primary)" }}>
                    {["Product", "Description", "Qty", "Unit", "Unit Price", "Disc %", "Line Total", ""].map((h) => (
                      <th key={h} className="text-left px-2 py-2 text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {lines.map((line, i) => (
                    <tr key={i} className="border-b" style={{ borderColor: "var(--border-subtle)" }}>
                      <td className="px-2 py-2"><input type="text" value={line.product_name} onChange={(e) => updateLine(i, "product_name", e.target.value)} placeholder="Product" className="w-full px-2 py-1 rounded border text-sm" style={inputStyle} /></td>
                      <td className="px-2 py-2"><input type="text" value={line.description} onChange={(e) => updateLine(i, "description", e.target.value)} placeholder="Description" className="w-full px-2 py-1 rounded border text-sm" style={inputStyle} /></td>
                      <td className="px-2 py-2 w-20"><input type="number" value={line.quantity} onChange={(e) => updateLine(i, "quantity", parseFloat(e.target.value) || 0)} className="w-full px-2 py-1 rounded border text-sm" style={inputStyle} /></td>
                      <td className="px-2 py-2 w-20"><select value={line.unit} onChange={(e) => updateLine(i, "unit", e.target.value)} className="w-full px-1 py-1 rounded border text-sm" style={inputStyle}><option value="kg">kg</option><option value="mt">MT</option><option value="ltr">Ltr</option><option value="pcs">Pcs</option></select></td>
                      <td className="px-2 py-2 w-28"><input type="number" value={line.unit_price} onChange={(e) => updateLine(i, "unit_price", parseFloat(e.target.value) || 0)} className="w-full px-2 py-1 rounded border text-sm" style={inputStyle} /></td>
                      <td className="px-2 py-2 w-20"><input type="number" value={line.discount_percent} onChange={(e) => updateLine(i, "discount_percent", parseFloat(e.target.value) || 0)} className="w-full px-2 py-1 rounded border text-sm" style={inputStyle} /></td>
                      <td className="px-2 py-2 w-28 font-medium" style={{ color: "var(--text-primary)" }}>{lineTotal(line).toLocaleString("en-IN", { style: "currency", currency: form.currency, maximumFractionDigits: 0 })}</td>
                      <td className="px-2 py-2 w-8">{lines.length > 1 && <button type="button" onClick={() => setLines((p) => p.filter((_, idx) => idx !== i))} style={{ color: "var(--error)" }}><X size={16} /></button>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="flex justify-end mt-4 pt-4 border-t" style={{ borderColor: "var(--border-primary)" }}>
              <div className="text-right">
                <p className="text-sm" style={{ color: "var(--text-muted)" }}>Grand Total</p>
                <p className="text-2xl font-bold" style={{ color: "var(--text-primary)" }}>
                  {grandTotal.toLocaleString("en-IN", { style: "currency", currency: form.currency, maximumFractionDigits: 0 })}
                </p>
              </div>
            </div>
          </CardContent>
        </Card>

        <div className="flex justify-end">
          <button type="submit" disabled={saving} className="inline-flex items-center gap-1.5 rounded-lg px-6 py-2 text-sm font-medium text-white disabled:opacity-50 transition-colors duration-150" style={{ background: "var(--accent)" }}>
            <Save size={16} /> {saving ? "Creating..." : "Create Quotation"}
          </button>
        </div>
      </form>
    </div>
  );
}
