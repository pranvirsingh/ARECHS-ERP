"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";

const inputClass =
  "w-full px-3 py-2 rounded-lg text-sm outline-none transition-colors duration-150";
const inputStyle = {
  background: "var(--bg-primary)",
  border: "1px solid var(--border-primary)",
  color: "var(--text-primary)",
};
const labelClass = "block text-xs font-medium mb-1";
const labelStyle = { color: "var(--text-muted)" };

export default function CreateImportPage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const [form, setForm] = useState({
    po_number: "",
    po_date: "",
    vendor_name: "",
    product_description: "",
    vendor_sales_contact: "",
    quantity: "",
    quantity_unit: "MT",
    value: "",
    currency: "USD",
    payment_term: "",
    incoterm: "CIF",
    high_seas_sale: false,
    sales_contract_date: "",
    notes: "",
  });

  function update(field: string, value: string | boolean) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError("");

    const payload = {
      ...form,
      quantity: Number(form.quantity),
      value: Number(form.value),
      po_date: form.po_date || undefined,
      sales_contract_date: form.sales_contract_date || undefined,
      vendor_sales_contact: form.vendor_sales_contact || undefined,
      payment_term: form.payment_term || undefined,
      notes: form.notes || undefined,
    };

    try {
      const resp = await api.post("/api/trade/imports", payload);
      if (resp.ok) {
        const data = await resp.json();
        showToast("Import shipment created", "success");
        router.push(`/trade/imports/${data.id}`);
      } else {
        const err = await resp.json().catch(() => null);
        setError(err?.detail || "Failed to create import shipment");
      }
    } catch {
      setError("Connection error");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div>
      <PageHeader
        title="New Import Shipment"
        breadcrumbs={[
          { label: "Trade", href: "/trade" },
          { label: "Imports", href: "/trade/imports" },
          { label: "New" },
        ]}
      />

      {error && (
        <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>
          {error}
        </p>
      )}

      <Card className="max-w-2xl">
        <CardContent className="p-6">
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className={labelClass} style={labelStyle}>PO Number *</label>
                <input type="text" required value={form.po_number} onChange={(e) => update("po_number", e.target.value)}
                  className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>PO Date *</label>
                <input type="date" required value={form.po_date} onChange={(e) => update("po_date", e.target.value)}
                  className={inputClass} style={inputStyle} />
              </div>
            </div>

            <div>
              <label className={labelClass} style={labelStyle}>Vendor Name *</label>
              <input type="text" required value={form.vendor_name} onChange={(e) => update("vendor_name", e.target.value)}
                className={inputClass} style={inputStyle} />
            </div>

            <div>
              <label className={labelClass} style={labelStyle}>Product Description *</label>
              <input type="text" required value={form.product_description} onChange={(e) => update("product_description", e.target.value)}
                className={inputClass} style={inputStyle} />
            </div>

            <div>
              <label className={labelClass} style={labelStyle}>Vendor Sales Contact</label>
              <input type="text" value={form.vendor_sales_contact} onChange={(e) => update("vendor_sales_contact", e.target.value)}
                className={inputClass} style={inputStyle} />
            </div>

            <div className="grid grid-cols-3 gap-4">
              <div>
                <label className={labelClass} style={labelStyle}>Quantity *</label>
                <input type="number" step="0.01" required value={form.quantity} onChange={(e) => update("quantity", e.target.value)}
                  className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Unit</label>
                <select value={form.quantity_unit} onChange={(e) => update("quantity_unit", e.target.value)}
                  className={inputClass} style={inputStyle}>
                  <option value="MT">MT</option>
                  <option value="KG">KG</option>
                  <option value="LTR">LTR</option>
                  <option value="NOS">NOS</option>
                </select>
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Currency</label>
                <select value={form.currency} onChange={(e) => update("currency", e.target.value)}
                  className={inputClass} style={inputStyle}>
                  <option value="USD">USD</option>
                  <option value="EUR">EUR</option>
                  <option value="GBP">GBP</option>
                  <option value="INR">INR</option>
                  <option value="JPY">JPY</option>
                  <option value="CNY">CNY</option>
                </select>
              </div>
            </div>

            <div>
              <label className={labelClass} style={labelStyle}>Value *</label>
              <input type="number" step="0.01" required value={form.value} onChange={(e) => update("value", e.target.value)}
                className={inputClass} style={inputStyle} />
            </div>

            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className={labelClass} style={labelStyle}>Payment Term</label>
                <input type="text" value={form.payment_term} onChange={(e) => update("payment_term", e.target.value)}
                  placeholder="e.g. 90 days LC" className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Incoterm</label>
                <select value={form.incoterm} onChange={(e) => update("incoterm", e.target.value)}
                  className={inputClass} style={inputStyle}>
                  <option value="CIF">CIF</option>
                  <option value="FOB">FOB</option>
                  <option value="CFR">CFR</option>
                  <option value="EXW">EXW</option>
                  <option value="DDP">DDP</option>
                  <option value="DAP">DAP</option>
                </select>
              </div>
            </div>

            <div>
              <label className={labelClass} style={labelStyle}>Sales Contract Date</label>
              <input type="date" value={form.sales_contract_date} onChange={(e) => update("sales_contract_date", e.target.value)}
                className={inputClass} style={inputStyle} />
            </div>

            <div className="flex items-center gap-2">
              <input
                type="checkbox"
                id="high_seas"
                checked={form.high_seas_sale}
                onChange={(e) => update("high_seas_sale", e.target.checked)}
                className="rounded"
                style={{ accentColor: "var(--accent)" }}
              />
              <label htmlFor="high_seas" className="text-sm" style={{ color: "var(--text-secondary)" }}>
                High Seas Sale
              </label>
            </div>

            <div>
              <label className={labelClass} style={labelStyle}>Notes</label>
              <textarea
                rows={3}
                value={form.notes}
                onChange={(e) => update("notes", e.target.value)}
                className={inputClass}
                style={inputStyle}
              />
            </div>

            <div className="flex gap-3 pt-2">
              <button
                type="submit"
                disabled={saving}
                className="px-4 py-2 rounded-lg text-sm font-medium transition-colors duration-150 disabled:opacity-50"
                style={{ background: "var(--accent)", color: "#ffffff" }}
              >
                {saving ? "Creating..." : "Create Import"}
              </button>
              <button
                type="button"
                onClick={() => router.push("/trade/imports")}
                className="px-4 py-2 rounded-lg text-sm font-medium transition-colors duration-150"
                style={{
                  background: "var(--bg-card)",
                  color: "var(--text-secondary)",
                  border: "1px solid var(--border-primary)",
                }}
              >
                Cancel
              </button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
