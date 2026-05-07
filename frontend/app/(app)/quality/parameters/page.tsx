"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Modal } from "@/components/ui/modal";
import { showToast } from "@/components/ui/toast";
import { humanize } from "@/lib/utils";
import { ScrollText, Plus } from "lucide-react";

interface QCParameter {
  id: string;
  parameter_name: string;
  parameter_code: string | null;
  unit: string | null;
  test_method: string | null;
  category: string | null;
  is_active: boolean;
  created_at: string;
}

const inputClass = "w-full px-3 py-2 rounded-lg text-sm outline-none";
const inputStyle = { background: "var(--bg-primary)", border: "1px solid var(--border-primary)", color: "var(--text-primary)" };

export default function QCParametersPage() {
  const [items, setItems] = useState<QCParameter[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({ parameter_name: "", parameter_code: "", unit: "", test_method: "", category: "" });

  function loadData() {
    setLoading(true);
    api.get(`/api/quality/parameters?page=${page}&page_size=25`)
      .then(async (resp) => { if (resp.ok) { const d = await resp.json(); setItems(d.items); setTotal(d.total); } else setError("Failed to load parameters"); })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }

  useEffect(() => { loadData(); }, [page]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      const resp = await api.post("/api/quality/parameters", {
        parameter_name: form.parameter_name,
        parameter_code: form.parameter_code || undefined,
        unit: form.unit || undefined,
        test_method: form.test_method || undefined,
        category: form.category || undefined,
      });
      if (resp.ok) {
        showToast("Parameter created", "success");
        setShowCreate(false);
        setForm({ parameter_name: "", parameter_code: "", unit: "", test_method: "", category: "" });
        loadData();
      } else {
        const err = await resp.json().catch(() => null);
        setError(err?.detail || "Failed to create parameter");
      }
    } catch { setError("Connection error"); }
    finally { setSaving(false); }
  }

  const columns: Column[] = [
    { key: "parameter_name", label: "Parameter Name", sortable: true },
    { key: "parameter_code", label: "Code", render: (row) => row.parameter_code || "\u2014" },
    { key: "unit", label: "Unit", render: (row) => row.unit || "\u2014" },
    { key: "test_method", label: "Test Method", render: (row) => row.test_method || "\u2014" },
    { key: "category", label: "Category", render: (row) => row.category ? <Badge variant="outline">{humanize(row.category)}</Badge> : "\u2014" },
    { key: "is_active", label: "Status", render: (row) => <Badge variant={row.is_active ? "success" : "default"}>{row.is_active ? "Active" : "Inactive"}</Badge> },
    { key: "created_at", label: "Created", render: (row) => new Date(row.created_at).toLocaleDateString() },
  ];

  return (
    <div>
      <PageHeader title="QC Parameters" breadcrumbs={[{ label: "Quality", href: "/quality" }, { label: "Parameters" }]}
        actions={
          <button onClick={() => setShowCreate(true)} className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium" style={{ background: "var(--accent)", color: "#ffffff" }}>
            <Plus size={16} /> Add Parameter
          </button>
        }
      />
      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <DataTable columns={columns} data={items} loading={loading} emptyMessage="No QC parameters found" emptyIcon={ScrollText}
        pagination={{ page, pageSize: 25, total, onPageChange: setPage }} />

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="New QC Parameter">
        <form onSubmit={handleCreate} className="space-y-4">
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Parameter Name *</label>
            <input type="text" required value={form.parameter_name} onChange={(e) => setForm({ ...form, parameter_name: e.target.value })} className={inputClass} style={inputStyle} />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Code</label>
              <input type="text" value={form.parameter_code} onChange={(e) => setForm({ ...form, parameter_code: e.target.value })} className={inputClass} style={inputStyle} />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Unit</label>
              <input type="text" value={form.unit} onChange={(e) => setForm({ ...form, unit: e.target.value })} className={inputClass} style={inputStyle} placeholder="e.g. %, mg/L" />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Test Method</label>
            <input type="text" value={form.test_method} onChange={(e) => setForm({ ...form, test_method: e.target.value })} className={inputClass} style={inputStyle} placeholder="e.g. ASTM D1293" />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Category</label>
            <input type="text" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} className={inputClass} style={inputStyle} placeholder="e.g. Physical, Chemical" />
          </div>
          <div className="flex gap-3 pt-2">
            <button type="submit" disabled={saving} className="px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50" style={{ background: "var(--accent)", color: "#ffffff" }}>
              {saving ? "Creating..." : "Create"}
            </button>
            <button type="button" onClick={() => setShowCreate(false)} className="px-4 py-2 rounded-lg text-sm font-medium" style={{ background: "var(--bg-card)", color: "var(--text-secondary)", border: "1px solid var(--border-primary)" }}>
              Cancel
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
