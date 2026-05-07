"use client";

import { useEffect, useState, useCallback } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { DataTable } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { showToast } from "@/components/ui/toast";
import { Tag, Plus, Edit, Power } from "lucide-react";

interface FPCode {
  id: string;
  fp_code: string;
  sample_code: string | null;
  product_name: string | null;
  is_active: boolean;
}

export default function FPCodesListPage() {
  const [fpCodes, setFPCodes] = useState<FPCode[]>([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [editId, setEditId] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const [form, setForm] = useState({ fp_code: "", sample_code: "", product_name: "" });

  const fetchFPCodes = useCallback(async () => {
    try {
      const res = await api.get("/api/production/fp-codes");
      if (res.ok) setFPCodes(await res.json());
    } catch {
      // handle silently
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchFPCodes();
  }, [fetchFPCodes]);

  function resetForm() {
    setForm({ fp_code: "", sample_code: "", product_name: "" });
    setEditId(null);
    setError("");
  }

  function startEdit(fp: FPCode) {
    setForm({
      fp_code: fp.fp_code,
      sample_code: fp.sample_code || "",
      product_name: fp.product_name || "",
    });
    setEditId(fp.id);
    setShowForm(true);
    setError("");
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!form.fp_code.trim()) {
      setError("FP Code is required.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      const body = {
        fp_code: form.fp_code,
        sample_code: form.sample_code || null,
        product_name: form.product_name || null,
      };

      let res;
      if (editId) {
        res = await api.put(`/api/production/fp-codes/${editId}`, body);
      } else {
        res = await api.post("/api/production/fp-codes", body);
      }

      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        setError(errData?.detail || "Failed to save FP code.");
        return;
      }
      showToast(editId ? "FP Code updated" : "FP Code created", "success");
      resetForm();
      setShowForm(false);
      await fetchFPCodes();
    } catch {
      setError("Network error.");
    } finally {
      setSaving(false);
    }
  }

  async function toggleActive(fp: FPCode) {
    try {
      await api.put(`/api/production/fp-codes/${fp.id}`, { is_active: !fp.is_active });
      showToast(`FP Code ${fp.is_active ? "deactivated" : "activated"}`, "success");
      await fetchFPCodes();
    } catch {
      showToast("Failed to toggle status", "error");
    }
  }

  const inputCls = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors duration-150";
  const inputStyle: React.CSSProperties = {
    background: "var(--bg-elevated)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  const columns = [
    { key: "fp_code", label: "FP Code", sortable: true },
    { key: "sample_code", label: "Sample Code", sortable: true },
    { key: "product_name", label: "Product Name", sortable: true },
    {
      key: "is_active",
      label: "Active",
      render: (row: Record<string, unknown>) => (
        <Badge variant={row.is_active ? "success" : "error"}>
          {row.is_active ? "Active" : "Inactive"}
        </Badge>
      ),
    },
    {
      key: "actions",
      label: "Actions",
      render: (row: Record<string, unknown>) => (
        <div className="flex items-center gap-3">
          <button
            onClick={(e) => { e.stopPropagation(); startEdit(row as unknown as FPCode); }}
            className="inline-flex items-center gap-1 text-sm font-medium transition-colors duration-150"
            style={{ color: "var(--accent)" }}
          >
            <Edit size={13} />
            Edit
          </button>
          <button
            onClick={(e) => { e.stopPropagation(); toggleActive(row as unknown as FPCode); }}
            className="inline-flex items-center gap-1 text-sm font-medium transition-colors duration-150"
            style={{ color: "var(--text-muted)" }}
          >
            <Power size={13} />
            {row.is_active ? "Deactivate" : "Activate"}
          </button>
        </div>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="FP Codes"
        subtitle="Finished product codes for production tracking."
        breadcrumbs={[
          { label: "Production", href: "/production" },
          { label: "FP Codes" },
        ]}
        actions={
          <button
            onClick={() => {
              if (showForm && !editId) { setShowForm(false); }
              else { resetForm(); setShowForm(true); }
            }}
            className="inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium text-white transition-colors duration-150"
            style={{ background: "var(--accent)" }}
          >
            {showForm && !editId ? "Cancel" : <><Plus size={16} /> Add FP Code</>}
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
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div>
                  <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>FP Code *</label>
                  <input
                    type="text"
                    value={form.fp_code}
                    onChange={(e) => setForm((prev) => ({ ...prev, fp_code: e.target.value }))}
                    className={inputCls}
                    style={inputStyle}
                    onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                    onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                    required
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>Sample Code</label>
                  <input
                    type="text"
                    value={form.sample_code}
                    onChange={(e) => setForm((prev) => ({ ...prev, sample_code: e.target.value }))}
                    className={inputCls}
                    style={inputStyle}
                    onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                    onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>Product Name</label>
                  <input
                    type="text"
                    value={form.product_name}
                    onChange={(e) => setForm((prev) => ({ ...prev, product_name: e.target.value }))}
                    className={inputCls}
                    style={inputStyle}
                    onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                    onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                  />
                </div>
              </div>
              <div className="mt-4 flex gap-2">
                <button
                  type="submit"
                  disabled={saving}
                  className="rounded-lg px-4 py-2 text-sm font-medium text-white disabled:opacity-50 transition-colors duration-150"
                  style={{ background: "var(--accent)" }}
                >
                  {saving ? "Saving..." : editId ? "Update" : "Save"}
                </button>
                {editId && (
                  <button
                    type="button"
                    onClick={() => { resetForm(); setShowForm(false); }}
                    className="rounded-lg border px-4 py-2 text-sm transition-colors duration-150"
                    style={{ background: "var(--bg-elevated)", borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
                  >
                    Cancel Edit
                  </button>
                )}
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      <DataTable
        columns={columns}
        data={fpCodes}
        loading={loading}
        emptyMessage="No FP codes found"
        emptyIcon={Tag}
      />
    </div>
  );
}
