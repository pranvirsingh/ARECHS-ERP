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

export default function CreateInwardReceiptPage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const [form, setForm] = useState({
    receipt_date: "",
    supplier_name: "",
    item_name: "",
    quantity: "",
    uom: "KG",
    godown_id: "",
    po_reference: "",
    vehicle_number: "",
    challan_number: "",
    notes: "",
  });

  function update(field: string, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError("");

    try {
      const resp = await api.post("/api/inventory/inward", {
        receipt_date: form.receipt_date || undefined,
        supplier_name: form.supplier_name || undefined,
        item_name: form.item_name,
        quantity: Number(form.quantity),
        uom: form.uom,
        godown_id: form.godown_id || undefined,
        po_reference: form.po_reference || undefined,
        vehicle_number: form.vehicle_number || undefined,
        challan_number: form.challan_number || undefined,
        notes: form.notes || undefined,
      });
      if (resp.ok) {
        showToast("Inward receipt created", "success");
        router.push("/inventory/inward");
      } else {
        const err = await resp.json().catch(() => null);
        setError(err?.detail || "Failed to create inward receipt");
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
        title="New Inward Receipt"
        breadcrumbs={[{ label: "Inventory", href: "/inventory" }, { label: "Inward Receipts", href: "/inventory/inward" }, { label: "New" }]}
      />

      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <Card className="max-w-2xl">
        <CardContent className="p-6">
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className={labelClass} style={labelStyle}>Receipt Date *</label>
                <input type="date" required value={form.receipt_date} onChange={(e) => update("receipt_date", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Supplier Name</label>
                <input type="text" value={form.supplier_name} onChange={(e) => update("supplier_name", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
            </div>

            <div>
              <label className={labelClass} style={labelStyle}>Item Name *</label>
              <input type="text" required value={form.item_name} onChange={(e) => update("item_name", e.target.value)} className={inputClass} style={inputStyle} />
            </div>

            <div className="grid grid-cols-3 gap-4">
              <div>
                <label className={labelClass} style={labelStyle}>Quantity *</label>
                <input type="number" step="0.01" required value={form.quantity} onChange={(e) => update("quantity", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Unit</label>
                <select value={form.uom} onChange={(e) => update("uom", e.target.value)} className={inputClass} style={inputStyle}>
                  <option value="KG">KG</option>
                  <option value="MT">MT</option>
                  <option value="LTR">LTR</option>
                  <option value="NOS">NOS</option>
                </select>
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Godown ID</label>
                <input type="text" value={form.godown_id} onChange={(e) => update("godown_id", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className={labelClass} style={labelStyle}>PO Reference</label>
                <input type="text" value={form.po_reference} onChange={(e) => update("po_reference", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
              <div>
                <label className={labelClass} style={labelStyle}>Vehicle Number</label>
                <input type="text" value={form.vehicle_number} onChange={(e) => update("vehicle_number", e.target.value)} className={inputClass} style={inputStyle} />
              </div>
            </div>

            <div>
              <label className={labelClass} style={labelStyle}>Challan Number</label>
              <input type="text" value={form.challan_number} onChange={(e) => update("challan_number", e.target.value)} className={inputClass} style={inputStyle} />
            </div>

            <div>
              <label className={labelClass} style={labelStyle}>Notes</label>
              <textarea rows={2} value={form.notes} onChange={(e) => update("notes", e.target.value)} className={inputClass} style={inputStyle} />
            </div>

            <div className="flex gap-3 pt-2">
              <button type="submit" disabled={saving} className="px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50" style={{ background: "var(--accent)", color: "#ffffff" }}>
                {saving ? "Creating..." : "Create Receipt"}
              </button>
              <button type="button" onClick={() => router.push("/inventory/inward")} className="px-4 py-2 rounded-lg text-sm font-medium" style={{ background: "var(--bg-card)", color: "var(--text-secondary)", border: "1px solid var(--border-primary)" }}>
                Cancel
              </button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
