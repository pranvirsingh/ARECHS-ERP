"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api, getList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Save } from "lucide-react";

interface Employee {
  id: string;
  full_name: string;
}

interface LeaveType {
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

function calcDays(start: string, end: string): number {
  if (!start || !end) return 0;
  const s = new Date(start);
  const e = new Date(end);
  if (e < s) return 0;
  const diffMs = e.getTime() - s.getTime();
  return Math.round(diffMs / (1000 * 60 * 60 * 24)) + 1;
}

export default function NewLeaveRequestPage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [leaveTypes, setLeaveTypes] = useState<LeaveType[]>([]);

  const [form, setForm] = useState({
    employee_id: "",
    leave_type_id: "",
    start_date: "",
    end_date: "",
    reason: "",
  });

  const totalDays = calcDays(form.start_date, form.end_date);

  useEffect(() => {
    getList<Employee>("/api/hr/employees").then(setEmployees);
    getList<LeaveType>("/api/hr/leave").then(setLeaveTypes);
  }, []);

  function updateField(field: string, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();

    if (!form.employee_id) {
      showToast("Please select an employee", "error");
      return;
    }
    if (!form.leave_type_id) {
      showToast("Please select a leave type", "error");
      return;
    }
    if (!form.start_date || !form.end_date) {
      showToast("Start date and end date are required", "error");
      return;
    }
    if (totalDays <= 0) {
      showToast("End date must be on or after start date", "error");
      return;
    }

    setSaving(true);
    try {
      const resp = await api.post("/api/hr/leave/request", {
        employee_id: form.employee_id,
        leave_type_id: form.leave_type_id,
        start_date: form.start_date,
        end_date: form.end_date,
        total_days: totalDays,
        reason: form.reason || null,
      });
      if (resp.ok) {
        showToast("Leave request created", "success");
        router.push("/hr/leave");
      } else {
        const data = await resp.json().catch(() => null);
        showToast(data?.detail || "Failed to create leave request", "error");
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
        title="New Leave Request"
        breadcrumbs={[
          { label: "HR", href: "/hr" },
          { label: "Leave Requests", href: "/hr/leave" },
          { label: "New" },
        ]}
        actions={
          <Link
            href="/hr/leave"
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
                  Employee *
                </label>
                <select
                  value={form.employee_id}
                  onChange={(e) => updateField("employee_id", e.target.value)}
                  className={inputClass}
                  style={inputStyle}
                >
                  <option value="">Select employee</option>
                  {employees.map((emp) => (
                    <option key={emp.id} value={emp.id}>
                      {emp.full_name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className={labelClass} style={labelStyle}>
                  Leave Type *
                </label>
                <select
                  value={form.leave_type_id}
                  onChange={(e) => updateField("leave_type_id", e.target.value)}
                  className={inputClass}
                  style={inputStyle}
                >
                  <option value="">Select leave type</option>
                  {leaveTypes.map((lt) => (
                    <option key={lt.id} value={lt.id}>
                      {lt.name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className={labelClass} style={labelStyle}>
                  Start Date *
                </label>
                <input
                  type="date"
                  value={form.start_date}
                  onChange={(e) => updateField("start_date", e.target.value)}
                  className={inputClass}
                  style={inputStyle}
                />
              </div>

              <div>
                <label className={labelClass} style={labelStyle}>
                  End Date *
                </label>
                <input
                  type="date"
                  value={form.end_date}
                  onChange={(e) => updateField("end_date", e.target.value)}
                  className={inputClass}
                  style={inputStyle}
                />
              </div>

              <div>
                <label className={labelClass} style={labelStyle}>
                  Total Days
                </label>
                <input
                  type="number"
                  value={totalDays || ""}
                  readOnly
                  className={inputClass}
                  style={{
                    ...inputStyle,
                    background: "var(--bg-elevated)",
                    cursor: "default",
                  }}
                />
              </div>

              <div className="md:col-span-2">
                <label className={labelClass} style={labelStyle}>
                  Reason
                </label>
                <textarea
                  value={form.reason}
                  onChange={(e) => updateField("reason", e.target.value)}
                  rows={3}
                  placeholder="Reason for leave"
                  className={inputClass}
                  style={inputStyle}
                />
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
                {saving ? "Submitting..." : "Submit Request"}
              </button>
            </div>
          </CardContent>
        </Card>
      </form>
    </div>
  );
}
