"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Save } from "lucide-react";

const inputClass =
  "w-full px-3 py-2 rounded-lg border text-sm outline-none transition-colors duration-150";
const inputStyle = {
  borderColor: "var(--border-primary)",
  background: "var(--bg-card)",
  color: "var(--text-primary)",
};
const labelClass = "block text-sm font-medium mb-1";
const labelStyle = { color: "var(--text-secondary)" };

const MONTHS = [
  { value: 1, label: "January" },
  { value: 2, label: "February" },
  { value: 3, label: "March" },
  { value: 4, label: "April" },
  { value: 5, label: "May" },
  { value: 6, label: "June" },
  { value: 7, label: "July" },
  { value: 8, label: "August" },
  { value: 9, label: "September" },
  { value: 10, label: "October" },
  { value: 11, label: "November" },
  { value: 12, label: "December" },
];

export default function RunPayrollPage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);

  const now = new Date();
  const [form, setForm] = useState({
    month: String(now.getMonth() + 1),
    year: String(now.getFullYear()),
  });

  function updateField(field: string, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();

    const month = parseInt(form.month, 10);
    const year = parseInt(form.year, 10);

    if (!month || month < 1 || month > 12) {
      showToast("Please select a valid month", "error");
      return;
    }
    if (!year || year < 2020) {
      showToast("Year must be 2020 or later", "error");
      return;
    }

    setSaving(true);
    try {
      const resp = await api.post("/api/hr/payroll/run", {
        month,
        year,
      });
      if (resp.ok) {
        showToast("Payroll run completed", "success");
        router.push("/hr/payroll");
      } else {
        const data = await resp.json().catch(() => null);
        showToast(data?.detail || "Failed to run payroll", "error");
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
        title="Run Payroll"
        breadcrumbs={[
          { label: "HR", href: "/hr" },
          { label: "Payroll", href: "/hr/payroll" },
          { label: "Run Payroll" },
        ]}
        actions={
          <Link
            href="/hr/payroll"
            className="text-sm transition-colors duration-150"
            style={{ color: "var(--text-muted)" }}
          >
            Cancel
          </Link>
        }
      />

      <form onSubmit={handleSubmit}>
        <Card>
          <CardContent className="p-6">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className={labelClass} style={labelStyle}>
                  Month *
                </label>
                <select
                  value={form.month}
                  onChange={(e) => updateField("month", e.target.value)}
                  className={inputClass}
                  style={inputStyle}
                >
                  {MONTHS.map((m) => (
                    <option key={m.value} value={m.value}>
                      {m.label}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className={labelClass} style={labelStyle}>
                  Year *
                </label>
                <input
                  type="number"
                  value={form.year}
                  onChange={(e) => updateField("year", e.target.value)}
                  min={2020}
                  className={inputClass}
                  style={inputStyle}
                />
              </div>
            </div>

            <div
              className="mt-4 rounded-lg border p-3 text-sm"
              style={{
                borderColor: "var(--border-primary)",
                background: "var(--bg-elevated)",
                color: "var(--text-secondary)",
              }}
            >
              This will calculate payroll for all active employees in the
              selected month and year. Attendance records, leave balances,
              holidays, and salary heads will be factored in automatically.
            </div>

            <div className="mt-6 flex justify-end">
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center gap-1.5 rounded-lg px-6 py-2 text-sm font-medium text-white disabled:opacity-50 transition-colors duration-150"
                style={{ background: "var(--accent)" }}
              >
                <Save size={16} />
                {saving ? "Processing..." : "Run Payroll"}
              </button>
            </div>
          </CardContent>
        </Card>
      </form>
    </div>
  );
}
