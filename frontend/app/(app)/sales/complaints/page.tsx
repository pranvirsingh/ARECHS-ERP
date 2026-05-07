"use client";

import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Modal } from "@/components/ui/modal";
import { showToast } from "@/components/ui/toast";
import { humanize } from "@/lib/utils";
import { AlertTriangle, Plus, Save } from "lucide-react";

interface Complaint {
  id: string;
  complaint_number: string;
  company: string | null;
  contact_name: string | null;
  subject: string;
  category: string;
  severity: string;
  status: string;
  assigned_to_name: string | null;
  created_at: string;
  resolved_at: string | null;
}

const STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  open: "error",
  investigating: "warning",
  resolved: "success",
  closed: "default",
};

const SEVERITY_VARIANT: Record<string, "default" | "success" | "warning" | "error"> = {
  critical: "error",
  high: "error",
  medium: "warning",
  low: "default",
};

const inputClass = "w-full px-3 py-2 rounded-lg border text-sm outline-none transition-colors duration-150";
const inputStyle = { borderColor: "var(--border-primary)", background: "var(--bg-card)", color: "var(--text-primary)" };

export default function ComplaintsPage() {
  const [complaints, setComplaints] = useState<Complaint[]>([]);
  const [loading, setLoading] = useState(true);
  const [showCreate, setShowCreate] = useState(false);
  const [saving, setSaving] = useState(false);
  const [statusFilter, setStatusFilter] = useState("");
  const [page, setPage] = useState(1);
  const pageSize = 25;

  const [form, setForm] = useState({
    subject: "",
    company: "",
    contact_name: "",
    category: "quality",
    severity: "medium",
    description: "",
    product_name: "",
    batch_number: "",
  });

  function loadComplaints() {
    setLoading(true);
    const params = new URLSearchParams();
    if (statusFilter) params.set("status", statusFilter);
    api
      .get(`/api/sales/complaints?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) setComplaints(unwrapList<Complaint>(await resp.json()));
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    loadComplaints();
  }, [statusFilter]);

  async function handleCreate() {
    if (!form.subject.trim()) { showToast("Subject is required", "error"); return; }
    setSaving(true);
    try {
      const resp = await api.post("/api/sales/complaints", form);
      if (resp.ok) {
        showToast("Complaint created", "success");
        setShowCreate(false);
        setForm({ subject: "", company: "", contact_name: "", category: "quality", severity: "medium", description: "", product_name: "", batch_number: "" });
        loadComplaints();
      } else {
        const data = await resp.json().catch(() => null);
        showToast(data?.detail || "Failed to create complaint", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setSaving(false);
    }
  }

  const columns: Column[] = [
    {
      key: "complaint_number",
      label: "ID",
      sortable: true,
      render: (row: Complaint) => (
        <span className="font-medium" style={{ color: "var(--accent)" }}>{row.complaint_number}</span>
      ),
    },
    { key: "subject", label: "Subject", sortable: true },
    { key: "company", label: "Company", sortable: true },
    { key: "contact_name", label: "Contact" },
    {
      key: "category",
      label: "Category",
      render: (row: Complaint) => <Badge variant="outline">{humanize(row.category)}</Badge>,
    },
    {
      key: "severity",
      label: "Severity",
      render: (row: Complaint) => <Badge variant={SEVERITY_VARIANT[row.severity] || "default"}>{humanize(row.severity)}</Badge>,
    },
    {
      key: "status",
      label: "Status",
      sortable: true,
      render: (row: Complaint) => <Badge variant={STATUS_VARIANT[row.status] || "default"}>{humanize(row.status)}</Badge>,
    },
    { key: "assigned_to_name", label: "Assigned To" },
    {
      key: "created_at",
      label: "Created",
      sortable: true,
      render: (row: Complaint) => new Date(row.created_at).toLocaleDateString(),
    },
  ];

  const tabs = ["", "open", "investigating", "resolved", "closed"];
  const paged = complaints.slice((page - 1) * pageSize, page * pageSize);

  return (
    <div>
      <PageHeader
        title="Service Complaints"
        breadcrumbs={[{ label: "Sales", href: "/sales" }, { label: "Complaints" }]}
        actions={
          <button
            onClick={() => setShowCreate(true)}
            className="inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium text-white transition-colors duration-150"
            style={{ background: "var(--accent)" }}
          >
            <Plus size={16} /> New Complaint
          </button>
        }
      />

      <div className="flex gap-2 mb-4 flex-wrap">
        {tabs.map((s) => (
          <button
            key={s}
            onClick={() => { setStatusFilter(s); setPage(1); }}
            className="px-3 py-1.5 text-sm rounded-lg border transition-colors duration-150"
            style={{
              background: statusFilter === s ? "var(--accent)" : "var(--bg-card)",
              color: statusFilter === s ? "#ffffff" : "var(--text-secondary)",
              borderColor: statusFilter === s ? "var(--accent)" : "var(--border-primary)",
            }}
          >
            {s === "" ? "All" : s.charAt(0).toUpperCase() + s.slice(1)}
          </button>
        ))}
      </div>

      <DataTable
        columns={columns}
        data={paged}
        loading={loading}
        emptyMessage="No complaints found"
        emptyIcon={AlertTriangle}
        pagination={{ page, pageSize, total: complaints.length, onPageChange: setPage }}
      />

      {/* Create Modal */}
      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="New Service Complaint" size="lg">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="md:col-span-2">
            <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-secondary)" }}>Subject *</label>
            <input type="text" value={form.subject} onChange={(e) => setForm((p) => ({ ...p, subject: e.target.value }))} className={inputClass} style={inputStyle} />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-secondary)" }}>Company</label>
            <input type="text" value={form.company} onChange={(e) => setForm((p) => ({ ...p, company: e.target.value }))} className={inputClass} style={inputStyle} />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-secondary)" }}>Contact</label>
            <input type="text" value={form.contact_name} onChange={(e) => setForm((p) => ({ ...p, contact_name: e.target.value }))} className={inputClass} style={inputStyle} />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-secondary)" }}>Category</label>
            <select value={form.category} onChange={(e) => setForm((p) => ({ ...p, category: e.target.value }))} className={inputClass} style={inputStyle}>
              <option value="quality">Quality</option>
              <option value="delivery">Delivery</option>
              <option value="packaging">Packaging</option>
              <option value="documentation">Documentation</option>
              <option value="pricing">Pricing</option>
              <option value="other">Other</option>
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-secondary)" }}>Severity</label>
            <select value={form.severity} onChange={(e) => setForm((p) => ({ ...p, severity: e.target.value }))} className={inputClass} style={inputStyle}>
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="critical">Critical</option>
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-secondary)" }}>Product Name</label>
            <input type="text" value={form.product_name} onChange={(e) => setForm((p) => ({ ...p, product_name: e.target.value }))} className={inputClass} style={inputStyle} />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-secondary)" }}>Batch Number</label>
            <input type="text" value={form.batch_number} onChange={(e) => setForm((p) => ({ ...p, batch_number: e.target.value }))} className={inputClass} style={inputStyle} />
          </div>
          <div className="md:col-span-2">
            <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-secondary)" }}>Description</label>
            <textarea value={form.description} onChange={(e) => setForm((p) => ({ ...p, description: e.target.value }))} rows={3} className={inputClass} style={inputStyle} />
          </div>
        </div>
        <div className="flex justify-end mt-4">
          <button
            onClick={handleCreate}
            disabled={saving}
            className="inline-flex items-center gap-1.5 rounded-lg px-6 py-2 text-sm font-medium text-white disabled:opacity-50 transition-colors duration-150"
            style={{ background: "var(--accent)" }}
          >
            <Save size={16} /> {saving ? "Creating..." : "Create Complaint"}
          </button>
        </div>
      </Modal>
    </div>
  );
}
