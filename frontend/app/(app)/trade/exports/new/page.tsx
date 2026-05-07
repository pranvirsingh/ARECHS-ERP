"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";

const inputClass = "w-full px-3 py-2 rounded-lg text-sm outline-none transition-colors duration-150";
const inputStyle = { background: "var(--bg-primary)", border: "1px solid var(--border-primary)", color: "var(--text-primary)" };
const labelClass = "block text-xs font-medium mb-1";
const labelStyle = { color: "var(--text-muted)" };

export default function CreateExportPage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const [form, setForm] = useState({
    export_number: "", export_date: "", buyer_name: "", buyer_country: "",
    product_description: "", quantity: "", quantity_unit: "MT", value: "",
    currency: "USD", incoterm: "FOB", port_of_loading: "", port_of_discharge: "",
    hts_code: "", hsn_code: "", notes: "",
  });

  function update(field: string, value: string) {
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
      export_date: form.export_date || undefined,
      buyer_country: form.buyer_country || undefined,
      port_of_loading: form.port_of_loading || undefined,
      port_of_discharge: form.port_of_discharge || undefined,
      hts_code: form.hts_code || undefined,
      hsn_code: form.hsn_code || undefined,
      notes: form.notes || undefined,
    };

    try {
      const resp = await api.post("/api/trade/exports", payload);
      if (resp.ok) {
        const data = await resp.json();
        showToast("Export shipment created", "success");
        router.push(`/trade/exports/${data.id}`);
      } else {
        const err = await resp.json().catch(() => null);
        setError(err?.detail || "Failed to create export shipment");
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
        title="New Export Shipment"
        breadcrumbs={[{ label: "Trade", href: "/trade" }, { label: "Exports", href: "/trade/exports" }, { label: "New" }]}
      />

      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <Card className="max-w-2xl">
        <CardContent className="p-6">
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className={labelClass} style={labelStyle}>Export Number *</label>
                <input type="text" required value={form.export_number} onChange={(e) => update("export_number", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Export Date *</label>
                <input type="date" required value={form.export_date} onChange={(e) => update("export_date", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className={labelClass} style={labelStyle}>Buyer Name *</label>
                <input type="text" required value={form.buyer_name} onChange={(e) => update("buyer_name", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Buyer Country</label>
                <input type="text" value={form.buyer_country} onChange={(e) => update("buyer_country", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
            </div>

            <div>
              <label className={labelClass} style={labelStyle}>Product Description *</label>
              <input type="text" required value={form.product_description} onChange={(e) => update("product_description", e.target.value)} className={inputClass} style={inputStyle} />
            </div>

            <div className="grid grid-cols-3 gap-4">
              <div>
                <label className={labelClass} style={labelStyle}>Quantity *</label>
                <input type="number" step="0.01" required value={form.quantity} onChange={(e) => update("quantity", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Unit</label>
                <select value={form.quantity_unit} onChange={(e) => update("quantity_unit", e.target.value)} className={inputClass} style={inputStyle}>
                  <option value="MT">MT</option><option value="KG">KG</option><option value="LTR">LTR</option><option value="NOS">NOS</option>
                </select>
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Currency</label>
                <select value={form.currency} onChange={(e) => update("currency", e.target.value)} className={inputClass} style={inputStyle}>
                  <option value="USD">USD</option><option value="EUR">EUR</option><option value="GBP">GBP</option><option value="INR">INR</option>
                </select>
              </div>
            </div>

            <div>
              <label className={labelClass} style={labelStyle}>Value *</label>
              <input type="number" step="0.01" required value={form.value} onChange={(e) => update("value", e.target.value)} className={inputClass} style={inputStyle} />
            </div>

            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className={labelClass} style={labelStyle}>Port of Loading</label>
                <input type="text" value={form.port_of_loading} onChange={(e) => update("port_of_loading", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Port of Discharge</label>
                <input type="text" value={form.port_of_discharge} onChange={(e) => update("port_of_discharge", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className={labelClass} style={labelStyle}>HTS Code</label>
                <input type="text" value={form.hts_code} onChange={(e) => update("hts_code", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>HSN Code</label>
                <input type="text" value={form.hsn_code} onChange={(e) => update("hsn_code", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
            </div>

            <div>
              <label className={labelClass} style={labelStyle}>Notes</label>
              <textarea rows={3} value={form.notes} onChange={(e) => update("notes", e.target.value)} className={inputClass} style={inputStyle} />
            </div>

            <div className="flex gap-3 pt-2">
              <button type="submit" disabled={saving} className="px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50" style={{ background: "var(--accent)", color: "#ffffff" }}>
                {saving ? "Creating..." : "Create Export"}
              </button>
              <button type="button" onClick={() => router.push("/trade/exports")} className="px-4 py-2 rounded-lg text-sm font-medium" style={{ background: "var(--bg-card)", color: "var(--text-secondary)", border: "1px solid var(--border-primary)" }}>
                Cancel
              </button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
