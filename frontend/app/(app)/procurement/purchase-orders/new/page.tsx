"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Plus, Trash2 } from "lucide-react";

interface Vendor {
  id: string;
  company_name: string;
}

interface Indent {
  id: string;
  indent_no: string;
  status: string;
}

interface POLineItem {
  item_description: string;
  quantity: string;
  unit_price: string;
  uom: string;
  expected_delivery: string;
  remark: string;
}

const EMPTY_ITEM: POLineItem = {
  item_description: "",
  quantity: "",
  unit_price: "",
  uom: "",
  expected_delivery: "",
  remark: "",
};

const inputClass = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors";
const labelClass = "block text-sm font-medium mb-1";
const lineInputClass = "w-full rounded border px-2 py-1.5 text-sm outline-none transition-colors";

const inputStyles = {
  background: "var(--bg-elevated)",
  borderColor: "var(--border-primary)",
  color: "var(--text-primary)",
};

export default function POCreatePage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [vendors, setVendors] = useState<Vendor[]>([]);
  const [indents, setIndents] = useState<Indent[]>([]);

  const [form, setForm] = useState({
    vendor_id: "",
    indent_id: "",
    terms_and_conditions: "",
    department: "",
    credit_period: "",
    category: "",
    comparative_path: "",
    technical_assessment_path: "",
    coa_path: "",
  });

  const [items, setItems] = useState<POLineItem[]>([{ ...EMPTY_ITEM }]);

  useEffect(() => {
    async function loadDropdowns() {
      try {
        const [vendorsRes, indentsRes] = await Promise.all([
          api.get("/api/procurement/vendors"),
          api.get("/api/procurement/indents?status=approved&page_size=100"),
        ]);
        if (vendorsRes.ok) setVendors(await vendorsRes.json());
        if (indentsRes.ok) {
          const data = await indentsRes.json();
          setIndents(data.items || []);
        }
      } catch {
        // silently handle
      }
    }
    loadDropdowns();
  }, []);

  function updateField(field: string, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  function updateItem(index: number, field: keyof POLineItem, value: string) {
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
    if (!form.vendor_id) {
      showToast("Please select a vendor", "warning");
      return;
    }
    setSaving(true);

    try {
      const payload = {
        vendor_id: form.vendor_id,
        indent_id: form.indent_id || null,
        terms_and_conditions: form.terms_and_conditions || null,
        department: form.department || null,
        credit_period: form.credit_period ? Number(form.credit_period) : null,
        category: form.category || null,
        comparative_path: form.comparative_path || null,
        technical_assessment_path: form.technical_assessment_path || null,
        coa_path: form.coa_path || null,
        items: items
          .filter((it) => it.item_description.trim() && it.quantity)
          .map((it) => ({
            item_description: it.item_description,
            quantity: Number(it.quantity),
            unit_price: it.unit_price ? Number(it.unit_price) : null,
            expected_delivery: it.expected_delivery || null,
            remark: it.remark || null,
          })),
      };

      const resp = await api.post("/api/procurement/purchase-orders", payload);
      if (!resp.ok) {
        const body = await resp.json().catch(() => null);
        throw new Error(body?.detail || "Failed to create purchase order");
      }
      showToast("Purchase order created", "success");
      router.push("/procurement/purchase-orders");
    } catch (err: unknown) {
      showToast(err instanceof Error ? err.message : "Something went wrong", "error");
    } finally {
      setSaving(false);
    }
  }

  const lineTotal = items.reduce((sum, it) => {
    const qty = Number(it.quantity) || 0;
    const price = Number(it.unit_price) || 0;
    return sum + qty * price;
  }, 0);

  return (
    <div className="space-y-6">
      <PageHeader
        title="New Purchase Order"
        subtitle="Create a purchase order for a vendor."
        breadcrumbs={[
          { label: "Procurement", href: "/procurement" },
          { label: "Purchase Orders", href: "/procurement/purchase-orders" },
          { label: "New" },
        ]}
      />

      <form onSubmit={handleSubmit} className="space-y-6">
        <Card>
          <CardContent className="p-5">
            <h2 className="text-sm font-semibold mb-4" style={{ color: "var(--text-primary)" }}>PO Details</h2>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Vendor *</label>
                <select value={form.vendor_id} onChange={(e) => updateField("vendor_id", e.target.value)} className={inputClass} style={inputStyles}>
                  <option value="">Select vendor</option>
                  {vendors.map((v) => <option key={v.id} value={v.id}>{v.company_name}</option>)}
                </select>
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Linked Indent</label>
                <select value={form.indent_id} onChange={(e) => updateField("indent_id", e.target.value)} className={inputClass} style={inputStyles}>
                  <option value="">None (direct PO)</option>
                  {indents.map((i) => <option key={i.id} value={i.id}>{i.indent_no}</option>)}
                </select>
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Department</label>
                <input type="text" value={form.department} onChange={(e) => updateField("department", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Credit Period (days)</label>
                <input type="number" value={form.credit_period} onChange={(e) => updateField("credit_period", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Category</label>
                <select value={form.category} onChange={(e) => updateField("category", e.target.value)} className={inputClass} style={inputStyles}>
                  <option value="">Select category</option>
                  <option value="raw_material">Raw Material</option>
                  <option value="packing_material">Packing Material</option>
                  <option value="consumable">Consumable</option>
                  <option value="spares">Spares</option>
                  <option value="capital">Capital</option>
                  <option value="services">Services</option>
                </select>
              </div>
              <div className="md:col-span-2 lg:col-span-3">
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Terms & Conditions</label>
                <textarea value={form.terms_and_conditions} onChange={(e) => updateField("terms_and_conditions", e.target.value)} rows={2} className={inputClass} style={inputStyles} />
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Document Paths */}
        <Card>
          <CardContent className="p-5">
            <h2 className="text-sm font-semibold mb-4" style={{ color: "var(--text-primary)" }}>Documents</h2>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Comparative Sheet Path</label>
                <input type="text" value={form.comparative_path} onChange={(e) => updateField("comparative_path", e.target.value)} placeholder="File path or URL" className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Technical Assessment Path</label>
                <input type="text" value={form.technical_assessment_path} onChange={(e) => updateField("technical_assessment_path", e.target.value)} placeholder="File path or URL" className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>COA Path</label>
                <input type="text" value={form.coa_path} onChange={(e) => updateField("coa_path", e.target.value)} placeholder="File path or URL" className={inputClass} style={inputStyles} />
              </div>
            </div>
          </CardContent>
        </Card>

        {/* PO Items */}
        <Card>
          <CardContent className="p-5">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>PO Items</h2>
              <div className="flex items-center gap-4">
                <span className="text-sm font-medium" style={{ color: "var(--accent)" }}>
                  Line Total: INR {lineTotal.toLocaleString()}
                </span>
                <button
                  type="button"
                  onClick={addItem}
                  className="flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-lg transition-colors"
                  style={{ color: "var(--text-muted)", background: "var(--bg-elevated)" }}
                >
                  <Plus size={14} /> Add Item
                </button>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b" style={{ borderColor: "var(--border-primary)" }}>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Item Description</th>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider w-24" style={{ color: "var(--text-muted)" }}>Qty</th>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider w-28" style={{ color: "var(--text-muted)" }}>Unit Price</th>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider w-24" style={{ color: "var(--text-muted)" }}>UOM</th>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider w-36" style={{ color: "var(--text-muted)" }}>Expected Delivery</th>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Remark</th>
                    <th className="px-4 py-3 w-16"></th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((item, idx) => (
                    <tr key={idx} className="border-b" style={{ borderColor: "var(--border-subtle)" }}>
                      <td className="px-4 py-2"><input type="text" value={item.item_description} onChange={(e) => updateItem(idx, "item_description", e.target.value)} placeholder="Description" className={lineInputClass} style={inputStyles} /></td>
                      <td className="px-4 py-2"><input type="number" value={item.quantity} onChange={(e) => updateItem(idx, "quantity", e.target.value)} placeholder="0" className={lineInputClass} style={inputStyles} /></td>
                      <td className="px-4 py-2"><input type="number" value={item.unit_price} onChange={(e) => updateItem(idx, "unit_price", e.target.value)} placeholder="0.00" step="0.01" className={lineInputClass} style={inputStyles} /></td>
                      <td className="px-4 py-2"><input type="text" value={item.uom} onChange={(e) => updateItem(idx, "uom", e.target.value)} placeholder="KG" className={lineInputClass} style={inputStyles} /></td>
                      <td className="px-4 py-2"><input type="date" value={item.expected_delivery} onChange={(e) => updateItem(idx, "expected_delivery", e.target.value)} className={lineInputClass} style={inputStyles} /></td>
                      <td className="px-4 py-2"><input type="text" value={item.remark} onChange={(e) => updateItem(idx, "remark", e.target.value)} placeholder="Remark" className={lineInputClass} style={inputStyles} /></td>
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
            {saving ? "Saving..." : "Create Purchase Order"}
          </button>
          <Link href="/procurement/purchase-orders" className="px-4 py-2 text-sm rounded-lg transition-colors" style={{ color: "var(--text-muted)", background: "var(--bg-elevated)" }}>
            Cancel
          </Link>
        </div>
      </form>
    </div>
  );
}
