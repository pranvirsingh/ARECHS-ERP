"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Save } from "lucide-react";

export default function NewInterviewPage() {
  const router = useRouter();
  const [form, setForm] = useState({
    candidate_name: "",
    candidate_email: "",
    candidate_phone: "",
    position: "",
    department: "",
    scheduled_date: "",
    scheduled_time: "",
    interviewer: "",
    interview_type: "in_person",
    notes: "",
  });
  const [saving, setSaving] = useState(false);

  const handleChange = (field: string, value: string) => {
    setForm((prev) => ({ ...prev, [field]: value }));
  };

  const handleSave = async () => {
    if (!form.candidate_name.trim() || !form.position.trim()) {
      showToast("Candidate name and position are required", "warning");
      return;
    }
    setSaving(true);
    try {
      const resp = await api.post("/api/hr/interviews", form);
      if (resp.ok) {
        showToast("Interview scheduled", "success");
        router.push("/hr/interviews");
      } else {
        const err = await resp.json().catch(() => null);
        showToast(err?.detail || "Failed to schedule interview", "error");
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
        title="Schedule Interview"
        breadcrumbs={[
          { label: "HR", href: "/hr" },
          { label: "Interviews", href: "/hr/interviews" },
          { label: "New" },
        ]}
      />

      <Card>
        <CardContent className="p-6">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {[
              { label: "Candidate Name", field: "candidate_name" },
              { label: "Email", field: "candidate_email", type: "email" },
              { label: "Phone", field: "candidate_phone", type: "tel" },
              { label: "Position", field: "position" },
              { label: "Department", field: "department" },
              { label: "Interviewer", field: "interviewer" },
              { label: "Date", field: "scheduled_date", type: "date" },
              { label: "Time", field: "scheduled_time", type: "time" },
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
                  style={{ background: "var(--bg-primary)", borderColor: "var(--border-primary)", color: "var(--text-primary)" }}
                />
              </div>
            ))}
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                Interview Type
              </label>
              <select
                value={form.interview_type}
                onChange={(e) => handleChange("interview_type", e.target.value)}
                className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                style={{ background: "var(--bg-primary)", borderColor: "var(--border-primary)", color: "var(--text-primary)" }}
              >
                <option value="in_person">In Person</option>
                <option value="video">Video Call</option>
                <option value="phone">Phone</option>
              </select>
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
              style={{ background: "var(--bg-primary)", borderColor: "var(--border-primary)", color: "var(--text-primary)" }}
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
              {saving ? "Scheduling..." : "Schedule Interview"}
            </button>
            <button
              onClick={() => router.push("/hr/interviews")}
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
