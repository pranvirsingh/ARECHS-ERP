"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Save } from "lucide-react";

const MONTHS = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];

export default function NewBudgetPage() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [department, setDepartment] = useState("");
  const [fiscalYear, setFiscalYear] = useState(String(new Date().getFullYear()));
  const [expenseHead, setExpenseHead] = useState("");
  const [monthAmounts, setMonthAmounts] = useState<number[]>(Array(12).fill(0));
  const [saving, setSaving] = useState(false);

  const total = monthAmounts.reduce((s, v) => s + v, 0);

  const handleMonthChange = (idx: number, value: string) => {
    const updated = [...monthAmounts];
    updated[idx] = Number(value) || 0;
    setMonthAmounts(updated);
  };

  const handleDistributeEvenly = () => {
    if (total <= 0) return;
    const perMonth = Math.floor(total / 12);
    const remainder = total - perMonth * 12;
    setMonthAmounts(Array.from({ length: 12 }, (_, i) => perMonth + (i < remainder ? 1 : 0)));
  };

  const handleSave = async () => {
    if (!name.trim()) {
      showToast("Budget name is required", "warning");
      return;
    }
    setSaving(true);
    try {
      const resp = await api.post("/api/finance/budgets", {
        name,
        department: department || null,
        fiscal_year: fiscalYear,
        expense_head: expenseHead || null,
        lines: monthAmounts.map((amount, i) => ({ month: i + 1, amount })),
      });
      if (resp.ok) {
        showToast("Budget created", "success");
        router.push("/finance/budgets");
      } else {
        const err = await resp.json().catch(() => null);
        showToast(err?.detail || "Failed to create budget", "error");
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
        title="Create Budget"
        breadcrumbs={[
          { label: "Finance", href: "/finance" },
          { label: "Budgets", href: "/finance/budgets" },
          { label: "New" },
        ]}
      />

      <div className="space-y-4">
        <Card>
          <CardContent className="p-6">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {[
                { label: "Budget Name", value: name, onChange: setName, placeholder: "e.g. Marketing Q1 2026" },
                { label: "Department", value: department, onChange: setDepartment },
                { label: "Fiscal Year", value: fiscalYear, onChange: setFiscalYear },
                { label: "Expense Head", value: expenseHead, onChange: setExpenseHead },
              ].map(({ label, value, onChange, placeholder }) => (
                <div key={label}>
                  <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                    {label}
                  </label>
                  <input
                    type="text"
                    value={value}
                    onChange={(e) => onChange(e.target.value)}
                    placeholder={placeholder}
                    className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                    style={inputStyle}
                  />
                </div>
              ))}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between w-full">
              <CardTitle>Monthly Allocation</CardTitle>
              <div className="flex items-center gap-3">
                <span className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                  Total: {formatCurrency(total)}
                </span>
                <button
                  onClick={handleDistributeEvenly}
                  className="px-3 py-1 text-xs rounded-lg border font-medium transition-colors duration-150"
                  style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
                >
                  Distribute Evenly
                </button>
              </div>
            </div>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-3">
              {MONTHS.map((m, i) => (
                <div key={m}>
                  <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                    {m}
                  </label>
                  <input
                    type="number"
                    min="0"
                    value={monthAmounts[i] || ""}
                    onChange={(e) => handleMonthChange(i, e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                    style={inputStyle}
                  />
                </div>
              ))}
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
            {saving ? "Creating..." : "Create Budget"}
          </button>
          <button
            onClick={() => router.push("/finance/budgets")}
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
