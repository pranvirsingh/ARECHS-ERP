"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Save } from "lucide-react";
import { humanize } from "@/lib/utils";

const inputClass =
  "w-full px-3 py-2 rounded-lg border text-sm outline-none transition-colors duration-150";
const inputStyle = {
  borderColor: "var(--border-primary)",
  background: "var(--bg-card)",
  color: "var(--text-primary)",
};
const labelClass = "block text-sm font-medium mb-1";
const labelStyle = { color: "var(--text-secondary)" };

const QUERY_TYPES = ["text_to_sql", "filter_builder"] as const;

export default function NewReportPage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);

  const [form, setForm] = useState({
    report_name: "",
    description: "",
    query_type: "text_to_sql",
  });

  function updateField(field: string, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();

    if (!form.report_name.trim()) {
      showToast("Report name is required", "error");
      return;
    }

    setSaving(true);
    try {
      showToast("This feature is being configured", "info");
      router.push("/reporting/builder");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div>
      <PageHeader
        title="New Report"
        breadcrumbs={[
          { label: "Reports", href: "/reporting" },
          { label: "Builder", href: "/reporting/builder" },
          { label: "New" },
        ]}
        actions={
          <Link
            href="/reporting/builder"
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
                  Report Name *
                </label>
                <input
                  type="text"
                  value={form.report_name}
                  onChange={(e) => updateField("report_name", e.target.value)}
                  placeholder="e.g. Monthly Sales Summary"
                  className={inputClass}
                  style={inputStyle}
                />
              </div>

              <div className="md:col-span-2">
                <label className={labelClass} style={labelStyle}>
                  Description
                </label>
                <textarea
                  value={form.description}
                  onChange={(e) => updateField("description", e.target.value)}
                  rows={3}
                  placeholder="What does this report show?"
                  className={inputClass}
                  style={inputStyle}
                />
              </div>

              <div>
                <label className={labelClass} style={labelStyle}>
                  Query Type
                </label>
                <select
                  value={form.query_type}
                  onChange={(e) => updateField("query_type", e.target.value)}
                  className={inputClass}
                  style={inputStyle}
                >
                  {QUERY_TYPES.map((qt) => (
                    <option key={qt} value={qt}>
                      {humanize(qt)}
                    </option>
                  ))}
                </select>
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
                {saving ? "Creating..." : "Create Report"}
              </button>
            </div>
          </CardContent>
        </Card>
      </form>
    </div>
  );
}
