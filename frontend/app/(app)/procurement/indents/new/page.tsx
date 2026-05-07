"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Plus, Trash2 } from "lucide-react";

interface LineItem {
  item_name: string;
  item_specifications: string;
  required_qty: string;
  unit: string;
}

const EMPTY_ITEM: LineItem = { item_name: "", item_specifications: "", required_qty: "", unit: "" };

const inputClass = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors";
const labelClass = "block text-sm font-medium mb-1";
const lineInputClass = "w-full rounded border px-2 py-1.5 text-sm outline-none transition-colors";

const inputStyles = {
  background: "var(--bg-elevated)",
  borderColor: "var(--border-primary)",
  color: "var(--text-primary)",
};

export default function IndentCreatePage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);

  const [form, setForm] = useState({
    indent_type: "",
    indent_for: "",
    priority: "normal",
    indenter_name: "",
    department_name: "",
    project_name: "",
    special_remark: "",
  });

  const [items, setItems] = useState<LineItem[]>([{ ...EMPTY_ITEM }]);

  function updateField(field: string, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  function updateItem(index: number, field: keyof LineItem, value: string) {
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
    setSaving(true);

    try {
      const payload = {
        ...form,
        items: items
          .filter((it) => it.item_name.trim())
          .map((it) => ({
            item_name: it.item_name,
            item_specifications: it.item_specifications || null,
            required_qty: it.required_qty ? Number(it.required_qty) : null,
            unit: it.unit || null,
          })),
      };

      const resp = await api.post("/api/procurement/indents", payload);
      if (!resp.ok) {
        const body = await resp.json().catch(() => null);
        throw new Error(body?.detail || "Failed to create indent");
      }
      showToast("Indent created successfully", "success");
      router.push("/procurement/indents");
    } catch (err: unknown) {
      showToast(err instanceof Error ? err.message : "Something went wrong", "error");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="New Indent"
        subtitle="Create a material indent request."
        breadcrumbs={[
          { label: "Procurement", href: "/procurement" },
          { label: "Indents", href: "/procurement/indents" },
          { label: "New" },
        ]}
      />

      <form onSubmit={handleSubmit} className="space-y-6">
        <Card>
          <CardContent className="p-5">
            <h2 className="text-sm font-semibold mb-4" style={{ color: "var(--text-primary)" }}>Indent Details</h2>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Indent Type</label>
                <select value={form.indent_type} onChange={(e) => updateField("indent_type", e.target.value)} className={inputClass} style={inputStyles}>
                  <option value="">Select type</option>
                  <option value="raw_material">Raw Material</option>
                  <option value="packing_material">Packing Material</option>
                  <option value="consumable">Consumable</option>
                  <option value="spares">Spares</option>
                  <option value="capital">Capital</option>
                  <option value="other">Other</option>
                </select>
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Indent For</label>
                <input type="text" value={form.indent_for} onChange={(e) => updateField("indent_for", e.target.value)} placeholder="e.g., Production, Maintenance" className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Priority</label>
                <select value={form.priority} onChange={(e) => updateField("priority", e.target.value)} className={inputClass} style={inputStyles}>
                  <option value="low">Low</option>
                  <option value="normal">Normal</option>
                  <option value="high">High</option>
                  <option value="urgent">Urgent</option>
                </select>
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Indenter Name</label>
                <input type="text" value={form.indenter_name} onChange={(e) => updateField("indenter_name", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Department</label>
                <input type="text" value={form.department_name} onChange={(e) => updateField("department_name", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Project Name</label>
                <input type="text" value={form.project_name} onChange={(e) => updateField("project_name", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
              <div className="md:col-span-2 lg:col-span-3">
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Remarks</label>
                <textarea value={form.special_remark} onChange={(e) => updateField("special_remark", e.target.value)} rows={2} className={inputClass} style={inputStyles} />
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Line Items */}
        <Card>
          <CardContent className="p-5">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>Line Items</h2>
              <button
                type="button"
                onClick={addItem}
                className="flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-lg transition-colors"
                style={{ color: "var(--text-muted)", background: "var(--bg-elevated)" }}
              >
                <Plus size={14} /> Add Item
              </button>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b" style={{ borderColor: "var(--border-primary)" }}>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Item Name</th>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Specifications</th>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider w-32" style={{ color: "var(--text-muted)" }}>Qty</th>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider w-28" style={{ color: "var(--text-muted)" }}>Unit</th>
                    <th className="px-4 py-3 w-16"></th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((item, idx) => (
                    <tr key={idx} className="border-b" style={{ borderColor: "var(--border-subtle)" }}>
                      <td className="px-4 py-2">
                        <input type="text" value={item.item_name} onChange={(e) => updateItem(idx, "item_name", e.target.value)} placeholder="Item name" className={lineInputClass} style={inputStyles} />
                      </td>
                      <td className="px-4 py-2">
                        <input type="text" value={item.item_specifications} onChange={(e) => updateItem(idx, "item_specifications", e.target.value)} placeholder="Specs" className={lineInputClass} style={inputStyles} />
                      </td>
                      <td className="px-4 py-2">
                        <input type="number" value={item.required_qty} onChange={(e) => updateItem(idx, "required_qty", e.target.value)} placeholder="0" className={lineInputClass} style={inputStyles} />
                      </td>
                      <td className="px-4 py-2">
                        <input type="text" value={item.unit} onChange={(e) => updateItem(idx, "unit", e.target.value)} placeholder="KG, LTR" className={lineInputClass} style={inputStyles} />
                      </td>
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
          <button
            type="submit"
            disabled={saving}
            className="px-4 py-2 text-sm font-medium rounded-lg transition-colors disabled:opacity-50"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            {saving ? "Saving..." : "Create Indent"}
          </button>
          <Link
            href="/procurement/indents"
            className="px-4 py-2 text-sm rounded-lg transition-colors"
            style={{ color: "var(--text-muted)", background: "var(--bg-elevated)" }}
          >
            Cancel
          </Link>
        </div>
      </form>
    </div>
  );
}
