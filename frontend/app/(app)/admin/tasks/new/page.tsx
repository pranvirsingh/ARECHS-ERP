"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api, getList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Save } from "lucide-react";
import { humanize } from "@/lib/utils";

interface UserOption {
  id: string;
  full_name: string;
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

const PRIORITIES = ["high", "medium", "low"] as const;

export default function NewTaskPage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [users, setUsers] = useState<UserOption[]>([]);

  const [form, setForm] = useState({
    title: "",
    description: "",
    assigned_to: "",
    priority: "medium",
  });

  useEffect(() => {
    getList<UserOption>("/api/admin/users").then(setUsers);
  }, []);

  function updateField(field: string, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();

    if (!form.title.trim()) {
      showToast("Title is required", "error");
      return;
    }

    setSaving(true);
    try {
      const resp = await api.post("/api/admin/tasks", {
        title: form.title,
        description: form.description || null,
        assigned_to: form.assigned_to || null,
        priority: form.priority,
      });
      if (resp.ok) {
        showToast("Task created", "success");
        router.push("/admin/tasks");
      } else {
        const data = await resp.json().catch(() => null);
        showToast(data?.detail || "Failed to create task", "error");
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
        title="New Task"
        breadcrumbs={[
          { label: "Admin", href: "/admin" },
          { label: "Tasks", href: "/admin/tasks" },
          { label: "New" },
        ]}
        actions={
          <Link
            href="/admin/tasks"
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
                  Title *
                </label>
                <input
                  type="text"
                  value={form.title}
                  onChange={(e) => updateField("title", e.target.value)}
                  placeholder="Task title"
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
                  rows={4}
                  placeholder="Task description"
                  className={inputClass}
                  style={inputStyle}
                />
              </div>

              <div>
                <label className={labelClass} style={labelStyle}>
                  Assign To
                </label>
                <select
                  value={form.assigned_to}
                  onChange={(e) => updateField("assigned_to", e.target.value)}
                  className={inputClass}
                  style={inputStyle}
                >
                  <option value="">Unassigned</option>
                  {users.map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.full_name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className={labelClass} style={labelStyle}>
                  Priority
                </label>
                <select
                  value={form.priority}
                  onChange={(e) => updateField("priority", e.target.value)}
                  className={inputClass}
                  style={inputStyle}
                >
                  {PRIORITIES.map((p) => (
                    <option key={p} value={p}>
                      {humanize(p)}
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
                {saving ? "Creating..." : "Create Task"}
              </button>
            </div>
          </CardContent>
        </Card>
      </form>
    </div>
  );
}
