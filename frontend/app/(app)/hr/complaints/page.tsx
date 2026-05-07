"use client";

import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Modal } from "@/components/ui/modal";
import { showToast } from "@/components/ui/toast";
import { humanize } from "@/lib/utils";
import { ShieldAlert, Plus, Save } from "lucide-react";

interface Complaint {
  id: string;
  complaint_number: string;
  subject: string;
  category: string;
  severity: string;
  status: string;
  filed_by: string;
  filed_date: string;
  assigned_to: string | null;
  resolution: string | null;
}

const STATUS_VARIANT: Record<string, "success" | "warning" | "error" | "default" | "info"> = {
  open: "warning",
  investigating: "info",
  resolved: "success",
  dismissed: "default",
};

const SEVERITY_VARIANT: Record<string, "success" | "warning" | "error" | "default"> = {
  low: "default",
  medium: "warning",
  high: "error",
  critical: "error",
};

export default function ComplaintsPage() {
  const [items, setItems] = useState<Complaint[]>([]);
  const [loading, setLoading] = useState(true);
  const [showModal, setShowModal] = useState(false);
  const [form, setForm] = useState({
    subject: "",
    category: "general",
    severity: "medium",
    description: "",
  });
  const [saving, setSaving] = useState(false);

  const fetchData = () => {
    setLoading(true);
    api
      .get("/api/hr/complaints")
      .then(async (resp) => {
        if (resp.ok) setItems(unwrapList<Complaint>(await resp.json()));
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => { fetchData(); }, []);

  const handleSave = async () => {
    if (!form.subject.trim()) {
      showToast("Subject is required", "warning");
      return;
    }
    setSaving(true);
    try {
      const resp = await api.post("/api/hr/complaints", form);
      if (resp.ok) {
        showToast("Complaint filed", "success");
        setShowModal(false);
        setForm({ subject: "", category: "general", severity: "medium", description: "" });
        fetchData();
      } else {
        showToast("Failed to file complaint", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setSaving(false);
    }
  };

  const columns: Column[] = [
    {
      key: "complaint_number",
      label: "Complaint #",
      sortable: true,
      render: (row: Complaint) => (
        <span className="font-medium font-mono text-xs" style={{ color: "var(--text-primary)" }}>
          {row.complaint_number}
        </span>
      ),
    },
    { key: "subject", label: "Subject", sortable: true },
    {
      key: "category",
      label: "Category",
      render: (row: Complaint) => (
        <Badge variant="outline">{humanize(row.category)}</Badge>
      ),
    },
    {
      key: "severity",
      label: "Severity",
      render: (row: Complaint) => (
        <Badge variant={SEVERITY_VARIANT[row.severity] || "default"}>
          {humanize(row.severity)}
        </Badge>
      ),
    },
    { key: "filed_by", label: "Filed By" },
    {
      key: "filed_date",
      label: "Date",
      sortable: true,
      render: (row: Complaint) => new Date(row.filed_date).toLocaleDateString(),
    },
    { key: "assigned_to", label: "Assigned To" },
    {
      key: "status",
      label: "Status",
      render: (row: Complaint) => (
        <Badge variant={STATUS_VARIANT[row.status] || "default"}>
          {humanize(row.status)}
        </Badge>
      ),
    },
  ];

  const inputStyle = {
    background: "var(--bg-primary)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  return (
    <div>
      <PageHeader
        title="Internal Complaints"
        breadcrumbs={[
          { label: "HR", href: "/hr" },
          { label: "Complaints" },
        ]}
        actions={
          <button
            onClick={() => setShowModal(true)}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors duration-150"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Plus size={16} />
            File Complaint
          </button>
        }
      />

      <DataTable
        columns={columns}
        data={items}
        loading={loading}
        emptyMessage="No complaints filed"
        emptyIcon={ShieldAlert}
      />

      <Modal
        open={showModal}
        onClose={() => setShowModal(false)}
        title="File Complaint"
        footer={
          <>
            <button
              onClick={() => setShowModal(false)}
              className="px-4 py-2 rounded-lg border text-sm font-medium"
              style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
            >
              Cancel
            </button>
            <button
              onClick={handleSave}
              disabled={saving}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
              style={{ background: "var(--accent)", color: "#fff" }}
            >
              <Save size={16} />
              {saving ? "Filing..." : "Submit"}
            </button>
          </>
        }
      >
        <div className="space-y-4">
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Subject</label>
            <input
              type="text"
              value={form.subject}
              onChange={(e) => setForm({ ...form, subject: e.target.value })}
              className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
              style={inputStyle}
            />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Category</label>
              <select
                value={form.category}
                onChange={(e) => setForm({ ...form, category: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                style={inputStyle}
              >
                <option value="general">General</option>
                <option value="harassment">Harassment</option>
                <option value="discrimination">Discrimination</option>
                <option value="safety">Safety</option>
                <option value="policy_violation">Policy Violation</option>
                <option value="other">Other</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Severity</label>
              <select
                value={form.severity}
                onChange={(e) => setForm({ ...form, severity: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                style={inputStyle}
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="critical">Critical</option>
              </select>
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Description</label>
            <textarea
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              rows={4}
              className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
              style={inputStyle}
            />
          </div>
        </div>
      </Modal>
    </div>
  );
}
