"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Save } from "lucide-react";

export default function NewHiringRequestPage() {
  const router = useRouter();
  const [form, setForm] = useState({
    position_title: "",
    department: "",
    positions_count: 1,
    job_description: "",
    required_experience: "",
    salary_range_min: "",
    salary_range_max: "",
    justification: "",
    priority: "normal",
  });
  const [saving, setSaving] = useState(false);

  const handleChange = (field: string, value: string | number) => {
    setForm((prev) => ({ ...prev, [field]: value }));
  };

  const handleSave = async () => {
    if (!form.position_title.trim()) {
      showToast("Position title is required", "warning");
      return;
    }
    setSaving(true);
    try {
      const resp = await api.post("/api/hr/hiring-requests", form);
      if (resp.ok) {
        showToast("Hiring request created", "success");
        router.push("/hr/hiring");
      } else {
        const err = await resp.json().catch(() => null);
        showToast(err?.detail || "Failed to create hiring request", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="New Hiring Request"
        breadcrumbs={[
          { label: "HR", href: "/hr" },
          { label: "Hiring", href: "/hr/hiring" },
          { label: "New" },
        ]}
      />

      <Card>
        <CardContent className="p-6">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                Position Title
              </label>
              <input
                type="text"
                value={form.position_title}
                onChange={(e) => handleChange("position_title", e.target.value)}
                className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                style={{ background: "var(--bg-primary)", borderColor: "var(--border-primary)", color: "var(--text-primary)" }}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                Department
              </label>
              <input
                type="text"
                value={form.department}
                onChange={(e) => handleChange("department", e.target.value)}
                className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                style={{ background: "var(--bg-primary)", borderColor: "var(--border-primary)", color: "var(--text-primary)" }}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                Number of Positions
              </label>
              <input
                type="number"
                min="1"
                value={form.positions_count}
                onChange={(e) => handleChange("positions_count", Number(e.target.value) || 1)}
                className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                style={{ background: "var(--bg-primary)", borderColor: "var(--border-primary)", color: "var(--text-primary)" }}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                Priority
              </label>
              <select
                value={form.priority}
                onChange={(e) => handleChange("priority", e.target.value)}
                className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                style={{ background: "var(--bg-primary)", borderColor: "var(--border-primary)", color: "var(--text-primary)" }}
              >
                <option value="low">Low</option>
                <option value="normal">Normal</option>
                <option value="high">High</option>
                <option value="urgent">Urgent</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                Required Experience
              </label>
              <input
                type="text"
                value={form.required_experience}
                onChange={(e) => handleChange("required_experience", e.target.value)}
                placeholder="e.g. 3-5 years"
                className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                style={{ background: "var(--bg-primary)", borderColor: "var(--border-primary)", color: "var(--text-primary)" }}
              />
            </div>
            <div className="flex gap-3">
              <div className="flex-1">
                <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                  Salary Min
                </label>
                <input
                  type="number"
                  value={form.salary_range_min}
                  onChange={(e) => handleChange("salary_range_min", e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                  style={{ background: "var(--bg-primary)", borderColor: "var(--border-primary)", color: "var(--text-primary)" }}
                />
              </div>
              <div className="flex-1">
                <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                  Salary Max
                </label>
                <input
                  type="number"
                  value={form.salary_range_max}
                  onChange={(e) => handleChange("salary_range_max", e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                  style={{ background: "var(--bg-primary)", borderColor: "var(--border-primary)", color: "var(--text-primary)" }}
                />
              </div>
            </div>
          </div>

          <div className="mt-4">
            <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
              Job Description
            </label>
            <textarea
              value={form.job_description}
              onChange={(e) => handleChange("job_description", e.target.value)}
              rows={4}
              className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
              style={{ background: "var(--bg-primary)", borderColor: "var(--border-primary)", color: "var(--text-primary)" }}
            />
          </div>

          <div className="mt-4">
            <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
              Justification
            </label>
            <textarea
              value={form.justification}
              onChange={(e) => handleChange("justification", e.target.value)}
              rows={3}
              className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
              style={{ background: "var(--bg-primary)", borderColor: "var(--border-primary)", color: "var(--text-primary)" }}
            />
          </div>

          <div className="flex gap-3 mt-6">
            <button
              onClick={handleSave}
              disabled={saving}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors duration-150 disabled:opacity-50"
              style={{ background: "var(--accent)", color: "#fff" }}
            >
              <Save size={16} />
              {saving ? "Creating..." : "Create Request"}
            </button>
            <button
              onClick={() => router.push("/hr/hiring")}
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
