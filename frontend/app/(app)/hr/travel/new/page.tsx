"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Save, Plus, X } from "lucide-react";

interface TravelPlanItem {
  date: string;
  from_city: string;
  to_city: string;
  mode: string;
}

interface ExpenseItem {
  description: string;
  amount: number;
  category: string;
}

export default function NewTravelRequestPage() {
  const router = useRouter();
  const [form, setForm] = useState({
    destination: "",
    purpose: "",
    travel_date: "",
    return_date: "",
    notes: "",
  });
  const [plan, setPlan] = useState<TravelPlanItem[]>([
    { date: "", from_city: "", to_city: "", mode: "flight" },
  ]);
  const [expenses, setExpenses] = useState<ExpenseItem[]>([
    { description: "", amount: 0, category: "travel" },
  ]);
  const [saving, setSaving] = useState(false);

  const handleChange = (field: string, value: string) => {
    setForm((prev) => ({ ...prev, [field]: value }));
  };

  const addPlanItem = () => setPlan([...plan, { date: "", from_city: "", to_city: "", mode: "flight" }]);
  const removePlanItem = (i: number) => { if (plan.length > 1) setPlan(plan.filter((_, idx) => idx !== i)); };
  const updatePlan = (i: number, field: string, value: string) => {
    const updated = [...plan];
    updated[i] = { ...updated[i], [field]: value };
    setPlan(updated);
  };

  const addExpense = () => setExpenses([...expenses, { description: "", amount: 0, category: "travel" }]);
  const removeExpense = (i: number) => { if (expenses.length > 1) setExpenses(expenses.filter((_, idx) => idx !== i)); };
  const updateExpense = (i: number, field: string, value: string | number) => {
    const updated = [...expenses];
    updated[i] = { ...updated[i], [field]: value };
    setExpenses(updated);
  };

  const totalCost = expenses.reduce((s, e) => s + e.amount, 0);

  const handleSave = async () => {
    if (!form.destination.trim() || !form.purpose.trim()) {
      showToast("Destination and purpose are required", "warning");
      return;
    }
    setSaving(true);
    try {
      const resp = await api.post("/api/hr/travel-requests", {
        ...form,
        travel_plan: plan,
        estimated_expenses: expenses,
      });
      if (resp.ok) {
        showToast("Travel request created", "success");
        router.push("/hr/travel");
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

  const inputStyle = {
    background: "var(--bg-primary)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  return (
    <div>
      <PageHeader
        title="New Travel Request"
        breadcrumbs={[
          { label: "HR", href: "/hr" },
          { label: "Travel", href: "/hr/travel" },
          { label: "New" },
        ]}
      />

      <div className="space-y-4">
        <Card>
          <CardHeader><CardTitle>Trip Details</CardTitle></CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {[
                { label: "Destination", field: "destination" },
                { label: "Purpose", field: "purpose" },
                { label: "Travel Date", field: "travel_date", type: "date" },
                { label: "Return Date", field: "return_date", type: "date" },
              ].map(({ label, field, type }) => (
                <div key={field}>
                  <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                    {label}
                  </label>
                  <input
                    type={type || "text"}
                    value={(form as Record<string, string>)[field]}
                    onChange={(e) => handleChange(field, e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                    style={inputStyle}
                  />
                </div>
              ))}
            </div>
            <div className="mt-4">
              <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Notes</label>
              <textarea
                value={form.notes}
                onChange={(e) => handleChange("notes", e.target.value)}
                rows={2}
                className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                style={inputStyle}
              />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between w-full">
              <CardTitle>Travel Plan</CardTitle>
              <button onClick={addPlanItem} className="text-xs font-medium flex items-center gap-1" style={{ color: "var(--accent)" }}>
                <Plus size={14} /> Add Leg
              </button>
            </div>
          </CardHeader>
          <CardContent>
            <div className="space-y-3">
              {plan.map((item, i) => (
                <div key={i} className="flex gap-3 items-end">
                  <div className="flex-1">
                    <label className="block text-xs mb-1" style={{ color: "var(--text-muted)" }}>Date</label>
                    <input type="date" value={item.date} onChange={(e) => updatePlan(i, "date", e.target.value)}
                      className="w-full px-3 py-2 rounded-lg border text-sm outline-none" style={inputStyle} />
                  </div>
                  <div className="flex-1">
                    <label className="block text-xs mb-1" style={{ color: "var(--text-muted)" }}>From</label>
                    <input type="text" value={item.from_city} onChange={(e) => updatePlan(i, "from_city", e.target.value)}
                      className="w-full px-3 py-2 rounded-lg border text-sm outline-none" style={inputStyle} />
                  </div>
                  <div className="flex-1">
                    <label className="block text-xs mb-1" style={{ color: "var(--text-muted)" }}>To</label>
                    <input type="text" value={item.to_city} onChange={(e) => updatePlan(i, "to_city", e.target.value)}
                      className="w-full px-3 py-2 rounded-lg border text-sm outline-none" style={inputStyle} />
                  </div>
                  <div className="w-28">
                    <label className="block text-xs mb-1" style={{ color: "var(--text-muted)" }}>Mode</label>
                    <select value={item.mode} onChange={(e) => updatePlan(i, "mode", e.target.value)}
                      className="w-full px-3 py-2 rounded-lg border text-sm outline-none" style={inputStyle}>
                      <option value="flight">Flight</option>
                      <option value="train">Train</option>
                      <option value="bus">Bus</option>
                      <option value="car">Car</option>
                    </select>
                  </div>
                  <button onClick={() => removePlanItem(i)} disabled={plan.length <= 1}
                    className="p-2 rounded disabled:opacity-30" style={{ color: "var(--error)" }}>
                    <X size={16} />
                  </button>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between w-full">
              <CardTitle>Estimated Expenses</CardTitle>
              <button onClick={addExpense} className="text-xs font-medium flex items-center gap-1" style={{ color: "var(--accent)" }}>
                <Plus size={14} /> Add Item
              </button>
            </div>
          </CardHeader>
          <CardContent>
            <div className="space-y-3">
              {expenses.map((item, i) => (
                <div key={i} className="flex gap-3 items-end">
                  <div className="flex-1">
                    <label className="block text-xs mb-1" style={{ color: "var(--text-muted)" }}>Description</label>
                    <input type="text" value={item.description} onChange={(e) => updateExpense(i, "description", e.target.value)}
                      className="w-full px-3 py-2 rounded-lg border text-sm outline-none" style={inputStyle} />
                  </div>
                  <div className="w-32">
                    <label className="block text-xs mb-1" style={{ color: "var(--text-muted)" }}>Category</label>
                    <select value={item.category} onChange={(e) => updateExpense(i, "category", e.target.value)}
                      className="w-full px-3 py-2 rounded-lg border text-sm outline-none" style={inputStyle}>
                      <option value="travel">Travel</option>
                      <option value="hotel">Hotel</option>
                      <option value="food">Food</option>
                      <option value="transport">Local Transport</option>
                      <option value="other">Other</option>
                    </select>
                  </div>
                  <div className="w-32">
                    <label className="block text-xs mb-1" style={{ color: "var(--text-muted)" }}>Amount</label>
                    <input type="number" min="0" value={item.amount || ""} onChange={(e) => updateExpense(i, "amount", Number(e.target.value) || 0)}
                      className="w-full px-3 py-2 rounded-lg border text-sm outline-none" style={inputStyle} />
                  </div>
                  <button onClick={() => removeExpense(i)} disabled={expenses.length <= 1}
                    className="p-2 rounded disabled:opacity-30" style={{ color: "var(--error)" }}>
                    <X size={16} />
                  </button>
                </div>
              ))}
            </div>
            <div className="mt-3 text-right">
              <span className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                Total: {new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(totalCost)}
              </span>
            </div>
          </CardContent>
        </Card>

        <div className="flex gap-3">
          <button
            onClick={handleSave}
            disabled={saving}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Save size={16} />
            {saving ? "Creating..." : "Submit Request"}
          </button>
          <button
            onClick={() => router.push("/hr/travel")}
            className="px-4 py-2 rounded-lg border text-sm font-medium"
            style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
          >
            Cancel
          </button>
        </div>
      </div>
    </div>
  );
}
