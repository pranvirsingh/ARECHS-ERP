"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Save } from "lucide-react";

export default function NewRevenueForecastPage() {
  const router = useRouter();
  const [form, setForm] = useState({
    name: "",
    period: "",
    source: "",
    forecast_amount: "",
    notes: "",
  });
  const [saving, setSaving] = useState(false);

  const handleChange = (field: string, value: string) => {
    setForm((prev) => ({ ...prev, [field]: value }));
  };

  const handleSave = async () => {
    if (!form.name.trim() || !form.period.trim()) {
      showToast("Name and period are required", "warning");
      return;
    }
    setSaving(true);
    try {
      const resp = await api.post("/api/finance/revenue-forecasts", {
        ...form,
        forecast_amount: Number(form.forecast_amount) || 0,
      });
      if (resp.ok) {
        showToast("Forecast created", "success");
        router.push("/finance/revenue");
      } else {
        const err = await resp.json().catch(() => null);
        showToast(err?.detail || "Failed to create forecast", "error");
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
        title="New Revenue Forecast"
        breadcrumbs={[
          { label: "Finance", href: "/finance" },
          { label: "Revenue", href: "/finance/revenue" },
          { label: "New" },
        ]}
      />

      <Card>
        <CardContent className="p-6">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                Forecast Name
              </label>
              <input
                type="text"
                value={form.name}
                onChange={(e) => handleChange("name", e.target.value)}
                placeholder="e.g. Q2 2026 SCPL Revenue"
                className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                style={inputStyle}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                Period
              </label>
              <input
                type="text"
                value={form.period}
                onChange={(e) => handleChange("period", e.target.value)}
                placeholder="e.g. Q2 2026 or Apr 2026"
                className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                style={inputStyle}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                Source / Category
              </label>
              <input
                type="text"
                value={form.source}
                onChange={(e) => handleChange("source", e.target.value)}
                placeholder="e.g. Product Sales, Service Revenue"
                className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                style={inputStyle}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                Forecast Amount (INR)
              </label>
              <input
                type="number"
                min="0"
                value={form.forecast_amount}
                onChange={(e) => handleChange("forecast_amount", e.target.value)}
                className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                style={inputStyle}
              />
            </div>
          </div>

          <div className="mt-4">
            <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
              Notes
            </label>
            <textarea
              value={form.notes}
              onChange={(e) => handleChange("notes", e.target.value)}
              rows={3}
              className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
              style={inputStyle}
            />
          </div>

          <div className="flex gap-3 mt-6">
            <button
              onClick={handleSave}
              disabled={saving}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
              style={{ background: "var(--accent)", color: "#fff" }}
            >
              <Save size={16} />
              {saving ? "Creating..." : "Create Forecast"}
            </button>
            <button
              onClick={() => router.push("/finance/revenue")}
              className="px-4 py-2 rounded-lg border text-sm font-medium"
              style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
            >
              Cancel
            </button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
