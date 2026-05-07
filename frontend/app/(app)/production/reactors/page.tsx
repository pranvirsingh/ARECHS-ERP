"use client";

import { useEffect, useState, useCallback } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { DataTable } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { showToast } from "@/components/ui/toast";
import { Factory, Plus } from "lucide-react";

interface Reactor {
  id: string;
  reactor_name: string;
  description: string | null;
  capacity: string | null;
  capacity_unit: string | null;
  plant_type: string;
  is_active: boolean;
}

const PLANT_BADGE: Record<string, "info" | "warning"> = {
  polymer: "info",
  ms_plant: "warning",
};

export default function ReactorsListPage() {
  const [reactors, setReactors] = useState<Reactor[]>([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const [form, setForm] = useState({
    reactor_name: "",
    description: "",
    capacity: "",
    capacity_unit: "",
    plant_type: "polymer",
  });

  const fetchReactors = useCallback(async () => {
    try {
      const res = await api.get("/api/production/reactors");
      if (res.ok) setReactors(await res.json());
    } catch {
      // handle silently
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchReactors();
  }, [fetchReactors]);

  function resetForm() {
    setForm({ reactor_name: "", description: "", capacity: "", capacity_unit: "", plant_type: "polymer" });
    setError("");
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!form.reactor_name.trim()) {
      setError("Reactor name is required.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      const body = {
        reactor_name: form.reactor_name,
        description: form.description || null,
        capacity: form.capacity ? Number(form.capacity) : null,
        capacity_unit: form.capacity_unit || null,
        plant_type: form.plant_type,
      };
      const res = await api.post("/api/production/reactors", body);
      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        setError(errData?.detail || "Failed to create reactor.");
        return;
      }
      showToast("Reactor created successfully", "success");
      resetForm();
      setShowForm(false);
      await fetchReactors();
    } catch {
      setError("Network error.");
    } finally {
      setSaving(false);
    }
  }

  const inputCls = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors duration-150";
  const inputStyle: React.CSSProperties = {
    background: "var(--bg-elevated)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  const columns = [
    { key: "reactor_name", label: "Name", sortable: true },
    { key: "description", label: "Description" },
    {
      key: "capacity",
      label: "Capacity",
      render: (row: Record<string, unknown>) =>
        row.capacity ? `${row.capacity} ${row.capacity_unit || ""}` : "\u2014",
    },
    {
      key: "plant_type",
      label: "Plant Type",
      render: (row: Record<string, unknown>) => (
        <Badge variant={PLANT_BADGE[row.plant_type as string] || "default"}>
          {(row.plant_type as string).replace(/_/g, " ")}
        </Badge>
      ),
    },
    {
      key: "is_active",
      label: "Active",
      render: (row: Record<string, unknown>) => (
        <Badge variant={row.is_active ? "success" : "error"}>
          {row.is_active ? "Active" : "Inactive"}
        </Badge>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Reactors"
        subtitle="Manage production reactors and vessels."
        breadcrumbs={[
          { label: "Production", href: "/production" },
          { label: "Reactors" },
        ]}
        actions={
          <button
            onClick={() => { resetForm(); setShowForm(!showForm); }}
            className="inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium text-white transition-colors duration-150"
            style={{ background: "var(--accent)" }}
          >
            {showForm ? "Cancel" : <><Plus size={16} /> Add Reactor</>}
          </button>
        }
      />

      {showForm && (
        <Card className="mb-6 max-w-2xl">
          <CardContent className="p-6">
            {error && (
              <div
                className="mb-4 p-3 rounded-lg border text-sm"
                style={{ background: "var(--error-bg)", borderColor: "var(--error)", color: "var(--error)" }}
              >
                {error}
              </div>
            )}
            <form onSubmit={handleSubmit}>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>Name *</label>
                  <input
                    type="text"
                    value={form.reactor_name}
                    onChange={(e) => setForm((prev) => ({ ...prev, reactor_name: e.target.value }))}
                    className={inputCls}
                    style={inputStyle}
                    onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                    onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                    required
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>Plant Type *</label>
                  <select
                    value={form.plant_type}
                    onChange={(e) => setForm((prev) => ({ ...prev, plant_type: e.target.value }))}
                    className={inputCls}
                    style={inputStyle}
                    onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                    onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                  >
                    <option value="polymer">Polymer</option>
                    <option value="ms_plant">MS Plant</option>
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>Capacity</label>
                  <input
                    type="number"
                    step="0.01"
                    value={form.capacity}
                    onChange={(e) => setForm((prev) => ({ ...prev, capacity: e.target.value }))}
                    className={inputCls}
                    style={inputStyle}
                    onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                    onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>Capacity Unit</label>
                  <input
                    type="text"
                    placeholder="e.g., KL, MT"
                    value={form.capacity_unit}
                    onChange={(e) => setForm((prev) => ({ ...prev, capacity_unit: e.target.value }))}
                    className={inputCls}
                    style={inputStyle}
                    onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                    onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                  />
                </div>
                <div className="md:col-span-2">
                  <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>Description</label>
                  <input
                    type="text"
                    value={form.description}
                    onChange={(e) => setForm((prev) => ({ ...prev, description: e.target.value }))}
                    className={inputCls}
                    style={inputStyle}
                    onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                    onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                  />
                </div>
              </div>
              <div className="mt-4">
                <button
                  type="submit"
                  disabled={saving}
                  className="rounded-lg px-4 py-2 text-sm font-medium text-white disabled:opacity-50 transition-colors duration-150"
                  style={{ background: "var(--accent)" }}
                >
                  {saving ? "Saving..." : "Save Reactor"}
                </button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      <DataTable
        columns={columns}
        data={reactors}
        loading={loading}
        emptyMessage="No reactors found"
        emptyIcon={Factory}
      />
    </div>
  );
}
