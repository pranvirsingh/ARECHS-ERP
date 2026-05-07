"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Plus, Trash2 } from "lucide-react";

interface PO {
  id: string;
  po_number: string;
}

interface GRNLineItem {
  item_name: string;
  po_qty: string;
  received_qty: string;
  uom: string;
  imi_number: string;
}

const EMPTY_ITEM: GRNLineItem = {
  item_name: "",
  po_qty: "",
  received_qty: "",
  uom: "",
  imi_number: "",
};

const inputClass = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors";
const labelClass = "block text-sm font-medium mb-1";
const lineInputClass = "w-full rounded border px-2 py-1.5 text-sm outline-none transition-colors";

const inputStyles = {
  background: "var(--bg-elevated)",
  borderColor: "var(--border-primary)",
  color: "var(--text-primary)",
};

export default function GRNCreatePage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [pos, setPOs] = useState<PO[]>([]);

  const [form, setForm] = useState({
    purchase_order_id: "",
    transporter_name: "",
    vehicle_no: "",
    lr_no: "",
    invoice_number: "",
    invoice_date: "",
    stores_person: "",
    material_category: "",
    quantity: "",
  });

  const [items, setItems] = useState<GRNLineItem[]>([{ ...EMPTY_ITEM }]);

  useEffect(() => {
    async function loadPOs() {
      try {
        const resp = await api.get("/api/procurement/purchase-orders?status=approved&page_size=100");
        if (resp.ok) {
          const data = await resp.json();
          setPOs(data.items || []);
        }
      } catch {
        // silently handle
      }
    }
    loadPOs();
  }, []);

  function updateField(field: string, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  function updateItem(index: number, field: keyof GRNLineItem, value: string) {
    setItems((prev) => {
      const copy = [...prev];
      copy[index] = { ...copy[index], [field]: value };
      return copy;
    });
  }

  function addItem() {
    setItems((prev) => [...prev, { ...EMPTY_ITEM }]);
  }

  function removeItem(index: number) {
    if (items.length <= 1) return;
    setItems((prev) => prev.filter((_, i) => i !== index));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!form.purchase_order_id) {
      showToast("Please select a purchase order", "warning");
      return;
    }
    if (!form.quantity) {
      showToast("Please enter the received quantity", "warning");
      return;
    }
    setSaving(true);

    try {
      const payload = {
        purchase_order_id: form.purchase_order_id,
        quantity: Number(form.quantity),
        transporter_name: form.transporter_name || null,
        vehicle_no: form.vehicle_no || null,
        lr_no: form.lr_no || null,
        invoice_number: form.invoice_number || null,
        invoice_date: form.invoice_date || null,
        stores_person: form.stores_person || null,
        material_category: form.material_category || null,
        items: items
          .filter((it) => it.item_name.trim())
          .map((it) => ({
            item_name: it.item_name,
            po_qty: it.po_qty ? Number(it.po_qty) : null,
            received_qty: it.received_qty ? Number(it.received_qty) : null,
            uom: it.uom || null,
            imi_number: it.imi_number || null,
          })),
      };

      const resp = await api.post("/api/procurement/grn", payload);
      if (!resp.ok) {
        const body = await resp.json().catch(() => null);
        throw new Error(body?.detail || "Failed to create GRN");
      }
      showToast("GRN created successfully", "success");
      router.push("/procurement/grn");
    } catch (err: unknown) {
      showToast(err instanceof Error ? err.message : "Something went wrong", "error");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="New Goods Receipt Note"
        subtitle="Record material receipt against a purchase order."
        breadcrumbs={[
          { label: "Procurement", href: "/procurement" },
          { label: "GRN", href: "/procurement/grn" },
          { label: "New" },
        ]}
      />

      <form onSubmit={handleSubmit} className="space-y-6">
        <Card>
          <CardContent className="p-5">
            <h2 className="text-sm font-semibold mb-4" style={{ color: "var(--text-primary)" }}>GRN Details</h2>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Purchase Order *</label>
                <select value={form.purchase_order_id} onChange={(e) => updateField("purchase_order_id", e.target.value)} className={inputClass} style={inputStyles}>
                  <option value="">Select PO</option>
                  {pos.map((po) => <option key={po.id} value={po.id}>{po.po_number}</option>)}
                </select>
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Total Received Qty *</label>
                <input type="number" value={form.quantity} onChange={(e) => updateField("quantity", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Transporter Name</label>
                <input type="text" value={form.transporter_name} onChange={(e) => updateField("transporter_name", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Vehicle No.</label>
                <input type="text" value={form.vehicle_no} onChange={(e) => updateField("vehicle_no", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>LR No.</label>
                <input type="text" value={form.lr_no} onChange={(e) => updateField("lr_no", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Invoice Number</label>
                <input type="text" value={form.invoice_number} onChange={(e) => updateField("invoice_number", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Invoice Date</label>
                <input type="date" value={form.invoice_date} onChange={(e) => updateField("invoice_date", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Stores Person</label>
                <input type="text" value={form.stores_person} onChange={(e) => updateField("stores_person", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Material Category</label>
                <select value={form.material_category} onChange={(e) => updateField("material_category", e.target.value)} className={inputClass} style={inputStyles}>
                  <option value="">Select category</option>
                  <option value="raw_material">Raw Material</option>
                  <option value="packing_material">Packing Material</option>
                  <option value="consumable">Consumable</option>
                  <option value="spares">Spares</option>
                </select>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* GRN Items */}
        <Card>
          <CardContent className="p-5">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>GRN Items</h2>
              <button type="button" onClick={addItem} className="flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-lg transition-colors" style={{ color: "var(--text-muted)", background: "var(--bg-elevated)" }}>
                <Plus size={14} /> Add Item
              </button>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b" style={{ borderColor: "var(--border-primary)" }}>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Item Name</th>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider w-28" style={{ color: "var(--text-muted)" }}>PO Qty</th>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider w-28" style={{ color: "var(--text-muted)" }}>Received Qty</th>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider w-24" style={{ color: "var(--text-muted)" }}>UOM</th>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider w-32" style={{ color: "var(--text-muted)" }}>IMI Number</th>
                    <th className="px-4 py-3 w-16"></th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((item, idx) => (
                    <tr key={idx} className="border-b" style={{ borderColor: "var(--border-subtle)" }}>
                      <td className="px-4 py-2"><input type="text" value={item.item_name} onChange={(e) => updateItem(idx, "item_name", e.target.value)} placeholder="Item name" className={lineInputClass} style={inputStyles} /></td>
                      <td className="px-4 py-2"><input type="number" value={item.po_qty} onChange={(e) => updateItem(idx, "po_qty", e.target.value)} placeholder="0" className={lineInputClass} style={inputStyles} /></td>
                      <td className="px-4 py-2"><input type="number" value={item.received_qty} onChange={(e) => updateItem(idx, "received_qty", e.target.value)} placeholder="0" className={lineInputClass} style={inputStyles} /></td>
                      <td className="px-4 py-2"><input type="text" value={item.uom} onChange={(e) => updateItem(idx, "uom", e.target.value)} placeholder="KG" className={lineInputClass} style={inputStyles} /></td>
                      <td className="px-4 py-2"><input type="text" value={item.imi_number} onChange={(e) => updateItem(idx, "imi_number", e.target.value)} placeholder="IMI No." className={lineInputClass} style={inputStyles} /></td>
                      <td className="px-4 py-2 text-center">
                        <button type="button" onClick={() => removeItem(idx)} disabled={items.length <= 1} className="disabled:opacity-20 transition-colors" style={{ color: "var(--error)" }}>
                          <Trash2 size={14} />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>

        <div className="flex items-center gap-3">
          <button type="submit" disabled={saving} className="px-4 py-2 text-sm font-medium rounded-lg transition-colors disabled:opacity-50" style={{ background: "var(--accent)", color: "#fff" }}>
            {saving ? "Saving..." : "Create GRN"}
          </button>
          <Link href="/procurement/grn" className="px-4 py-2 text-sm rounded-lg transition-colors" style={{ color: "var(--text-muted)", background: "var(--bg-elevated)" }}>
            Cancel
          </Link>
        </div>
      </form>
    </div>
  );
}
