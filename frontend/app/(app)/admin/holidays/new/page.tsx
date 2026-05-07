"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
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

export default function NewHolidayPage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);

  const [form, setForm] = useState({
    name: "",
    holiday_date: "",
    is_optional: false,
  });

  function updateField(field: string, value: string | boolean) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();

    if (!form.name.trim()) {
      showToast("Holiday name is required", "error");
      return;
    }
    if (!form.holiday_date) {
      showToast("Holiday date is required", "error");
      return;
    }

    setSaving(true);
    try {
      showToast("Holiday creation is being configured", "info");
      router.push("/admin/holidays");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div>
      <PageHeader
        title="New Holiday"
        breadcrumbs={[
          { label: "Admin", href: "/admin" },
          { label: "Holidays", href: "/admin/holidays" },
          { label: "New" },
        ]}
        actions={
          <Link
            href="/admin/holidays"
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
                  Holiday Name *
                </label>
                <input
                  type="text"
                  value={form.name}
                  onChange={(e) => updateField("name", e.target.value)}
                  placeholder="e.g. Republic Day"
                  className={inputClass}
                  style={inputStyle}
                />
              </div>

              <div>
                <label className={labelClass} style={labelStyle}>
                  Date *
                </label>
                <input
                  type="date"
                  value={form.holiday_date}
                  onChange={(e) => updateField("holiday_date", e.target.value)}
                  className={inputClass}
                  style={inputStyle}
                />
              </div>

              <div className="flex items-center gap-2 pt-5">
                <input
                  type="checkbox"
                  id="is_optional"
                  checked={form.is_optional}
                  onChange={(e) => updateField("is_optional", e.target.checked)}
                  className="rounded"
                  style={{ accentColor: "var(--accent)" }}
                />
                <label
                  htmlFor="is_optional"
                  className="text-sm"
                  style={{ color: "var(--text-primary)" }}
                >
                  Optional holiday
                </label>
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
                {saving ? "Saving..." : "Save Holiday"}
              </button>
            </div>
          </CardContent>
        </Card>
      </form>
    </div>
  );
}
