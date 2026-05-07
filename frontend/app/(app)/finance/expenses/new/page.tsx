"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Save, Plus, X } from "lucide-react";

interface LineItem {
  description: string;
  amount: number;
}

export default function NewExpensePage() {
  const router = useRouter();
  const [purpose, setPurpose] = useState("");
  const [expenseHead, setExpenseHead] = useState("");
  const [department, setDepartment] = useState("");
  const [lineItems, setLineItems] = useState<LineItem[]>([{ description: "", amount: 0 }]);
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);

  const total = lineItems.reduce((s, li) => s + li.amount, 0);

  const addLineItem = () => setLineItems([...lineItems, { description: "", amount: 0 }]);
  const removeLineItem = (idx: number) => {
    if (lineItems.length <= 1) return;
    setLineItems(lineItems.filter((_, i) => i !== idx));
  };
  const updateLineItem = (idx: number, field: keyof LineItem, value: string | number) => {
    const updated = [...lineItems];
    updated[idx] = { ...updated[idx], [field]: value };
    setLineItems(updated);
  };

  const handleSave = async () => {
    if (!purpose.trim()) {
      showToast("Purpose is required", "warning");
      return;
    }
    if (lineItems.some((li) => !li.description.trim() || li.amount <= 0)) {
      showToast("All line items need description and amount > 0", "warning");
      return;
    }
    setSaving(true);
    try {
      const resp = await api.post("/api/finance/expenses", {
        purpose,
        expense_head: expenseHead || null,
        department: department || null,
        notes: notes || null,
        line_items: lineItems,
      });
      if (resp.ok) {
        showToast("Expense submitted", "success");
        router.push("/finance/expenses");
      } else {
        const err = await resp.json().catch(() => null);
        showToast(err?.detail || "Failed to create", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setSaving(false);
    }
  };

  const formatCurrency = (val: number) =>
    new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(val);

  const inputStyle = {
    background: "var(--bg-primary)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  return (
    <div>
      <PageHeader
        title="New Expense Request"
        breadcrumbs={[
          { label: "Finance", href: "/finance" },
          { label: "Expenses", href: "/finance/expenses" },
          { label: "New" },
        ]}
      />

      <div className="space-y-4">
        <Card>
          <CardContent className="p-6">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Purpose</label>
                <input type="text" value={purpose} onChange={(e) => setPurpose(e.target.value)}
                  placeholder="e.g. Office supplies" className="w-full px-3 py-2 rounded-lg border text-sm outline-none" style={inputStyle} />
              </div>
              <div>
                <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Expense Head</label>
                <input type="text" value={expenseHead} onChange={(e) => setExpenseHead(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border text-sm outline-none" style={inputStyle} />
              </div>
              <div>
                <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Department</label>
                <input type="text" value={department} onChange={(e) => setDepartment(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border text-sm outline-none" style={inputStyle} />
              </div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between w-full">
              <CardTitle>Line Items</CardTitle>
              <button onClick={addLineItem} className="text-xs font-medium flex items-center gap-1" style={{ color: "var(--accent)" }}>
                <Plus size={14} /> Add Item
              </button>
            </div>
          </CardHeader>
          <CardContent>
            <div className="space-y-3">
              {lineItems.map((li, idx) => (
                <div key={idx} className="flex gap-3 items-end">
                  <div className="flex-1">
                    <label className="block text-xs mb-1" style={{ color: "var(--text-muted)" }}>Description</label>
                    <input type="text" value={li.description} onChange={(e) => updateLineItem(idx, "description", e.target.value)}
                      className="w-full px-3 py-2 rounded-lg border text-sm outline-none" style={inputStyle} />
                  </div>
                  <div className="w-36">
                    <label className="block text-xs mb-1" style={{ color: "var(--text-muted)" }}>Amount</label>
                    <input type="number" min="0" value={li.amount || ""} onChange={(e) => updateLineItem(idx, "amount", Number(e.target.value) || 0)}
                      className="w-full px-3 py-2 rounded-lg border text-sm outline-none" style={inputStyle} />
                  </div>
                  <button onClick={() => removeLineItem(idx)} disabled={lineItems.length <= 1}
                    className="p-2 rounded disabled:opacity-30" style={{ color: "var(--error)" }}>
                    <X size={16} />
                  </button>
                </div>
              ))}
            </div>
            <div className="mt-3 text-right">
              <span className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                Total: {formatCurrency(total)}
              </span>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-6">
            <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Notes</label>
            <textarea value={notes} onChange={(e) => setNotes(e.target.value)} rows={3}
              className="w-full px-3 py-2 rounded-lg border text-sm outline-none" style={inputStyle} />
          </CardContent>
        </Card>

        <div className="flex gap-3">
          <button onClick={handleSave} disabled={saving}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
            style={{ background: "var(--accent)", color: "#fff" }}>
            <Save size={16} />
            {saving ? "Submitting..." : "Submit Expense"}
          </button>
          <button onClick={() => router.push("/finance/expenses")}
            className="px-4 py-2 rounded-lg border text-sm font-medium"
            style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}>
            Cancel
          </button>
        </div>
      </div>
    </div>
  );
}
