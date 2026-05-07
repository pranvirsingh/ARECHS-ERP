"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { getList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Save } from "lucide-react";
import { humanize } from "@/lib/utils";

interface SavedReport {
  id: string;
  name: string;
}

const inputClass =
  "w-full px-3 py-2 rounded-lg border text-sm outline-none transition-colors duration-150";
const inputStyle = {
  borderColor: "var(--border-primary)",
  background: "var(--bg-card)",
  color: "var(--text-primary)",
};
const labelClass = "block text-sm font-medium mb-1";
const labelStyle = { color: "var(--text-secondary)" };

const FREQUENCIES = ["daily", "weekly", "monthly"] as const;
const FREQUENCY_CRON: Record<string, string> = {
  daily: "0 8 * * *",
  weekly: "0 8 * * 1",
  monthly: "0 8 1 * *",
};

export default function NewScheduledReportPage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [reports, setReports] = useState<SavedReport[]>([]);

  const [form, setForm] = useState({
    saved_report_id: "",
    frequency: "weekly",
    email_recipients: "",
  });

  useEffect(() => {
    getList<SavedReport>("/api/reporting/reports").then(setReports);
  }, []);

  function updateField(field: string, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();

    if (!form.saved_report_id && reports.length > 0) {
      showToast("Please select a report", "error");
      return;
    }
    if (!form.email_recipients.trim()) {
      showToast("At least one email recipient is required", "error");
      return;
    }

    setSaving(true);
    try {
      showToast("This feature is being configured", "info");
      router.push("/reporting/scheduled");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div>
      <PageHeader
        title="Schedule a Report"
        breadcrumbs={[
          { label: "Reports", href: "/reporting" },
          { label: "Scheduled", href: "/reporting/scheduled" },
          { label: "New" },
        ]}
        actions={
          <Link
            href="/reporting/scheduled"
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
              <div className="md:col-span-2">
                <label className={labelClass} style={labelStyle}>
                  Report *
                </label>
                {reports.length > 0 ? (
                  <select
                    value={form.saved_report_id}
                    onChange={(e) =>
                      updateField("saved_report_id", e.target.value)
                    }
                    className={inputClass}
                    style={inputStyle}
                  >
                    <option value="">Select a saved report</option>
                    {reports.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.name}
                      </option>
                    ))}
                  </select>
                ) : (
                  <div
                    className="rounded-lg border px-3 py-2 text-sm"
                    style={{
                      borderColor: "var(--border-primary)",
                      background: "var(--bg-elevated)",
                      color: "var(--text-muted)",
                    }}
                  >
                    No saved reports yet. Create one in the Report Builder
                    first.
                  </div>
                )}
              </div>

              <div>
                <label className={labelClass} style={labelStyle}>
                  Frequency
                </label>
                <select
                  value={form.frequency}
                  onChange={(e) => updateField("frequency", e.target.value)}
                  className={inputClass}
                  style={inputStyle}
                >
                  {FREQUENCIES.map((f) => (
                    <option key={f} value={f}>
                      {humanize(f)}
                    </option>
                  ))}
                </select>
                <p
                  className="mt-1 text-xs"
                  style={{ color: "var(--text-muted)" }}
                >
                  Cron: {FREQUENCY_CRON[form.frequency]}
                </p>
              </div>

              <div>
                <label className={labelClass} style={labelStyle}>
                  Email Recipients *
                </label>
                <input
                  type="text"
                  value={form.email_recipients}
                  onChange={(e) =>
                    updateField("email_recipients", e.target.value)
                  }
                  placeholder="user@example.com, user2@example.com"
                  className={inputClass}
                  style={inputStyle}
                />
                <p
                  className="mt-1 text-xs"
                  style={{ color: "var(--text-muted)" }}
                >
                  Comma-separated email addresses
                </p>
              </div>
            </div>

            <div className="mt-6 flex justify-end">
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center gap-1.5 rounded-lg px-6 py-2 text-sm font-medium text-white disabled:opacity-50 transition-colors duration-150"
                style={{ background: "var(--accent)" }}
              >
                <Save size={16} />
                {saving ? "Scheduling..." : "Schedule Report"}
              </button>
            </div>
          </CardContent>
        </Card>
      </form>
    </div>
  );
}
