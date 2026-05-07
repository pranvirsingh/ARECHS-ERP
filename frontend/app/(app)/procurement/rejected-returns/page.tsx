"use client";

import { useEffect, useState } from "react";
import { humanize } from "@/lib/utils";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { DataTable } from "@/components/ui/data-table";
import { Modal } from "@/components/ui/modal";
import { showToast } from "@/components/ui/toast";
import { RotateCcw, Plus } from "lucide-react";

interface RejectedReturn {
  id: string;
  po_number: string | null;
  vendor_name: string | null;
  item_name: string | null;
  rejected_qty: number | null;
  return_qty: number | null;
  transport_mode: string | null;
  transporter_name: string | null;
  lr_number: string | null;
  return_date: string | null;
  status: string;
  remark: string | null;
  created_at: string | null;
}

const STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  pending: "warning",
  dispatched: "info",
  received_by_vendor: "success",
  credit_note_issued: "success",
  closed: "default",
};

const inputClass = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors";
const labelClass = "block text-sm font-medium mb-1";

export default function RejectedReturnsPage() {
  const [returns, setReturns] = useState<RejectedReturn[]>([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({
    po_number: "",
    vendor_name: "",
    item_name: "",
    rejected_qty: "",
    return_qty: "",
    transport_mode: "",
    transporter_name: "",
    lr_number: "",
    return_date: "",
    remark: "",
  });

  async function loadReturns() {
    setLoading(true);
    try {
      const resp = await api.get("/api/procurement/rejected-returns");
      if (resp.ok) setReturns(unwrapList<RejectedReturn>(await resp.json()));
    } catch {
      showToast("Failed to load rejected returns", "error");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadReturns();
  }, []);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      const payload = {
        po_number: form.po_number || null,
        vendor_name: form.vendor_name || null,
        item_name: form.item_name || null,
        rejected_qty: form.rejected_qty ? Number(form.rejected_qty) : null,
        return_qty: form.return_qty ? Number(form.return_qty) : null,
        transport_mode: form.transport_mode || null,
        transporter_name: form.transporter_name || null,
        lr_number: form.lr_number || null,
        return_date: form.return_date || null,
        remark: form.remark || null,
      };
      const resp = await api.post("/api/procurement/rejected-returns", payload);
      if (resp.ok) {
        showToast("Rejected return created", "success");
        setShowForm(false);
        setForm({ po_number: "", vendor_name: "", item_name: "", rejected_qty: "", return_qty: "", transport_mode: "", transporter_name: "", lr_number: "", return_date: "", remark: "" });
        await loadReturns();
      } else {
        const body = await resp.json().catch(() => null);
        showToast(body?.detail || "Failed to create return", "error");
      }
    } catch {
      showToast("Failed to create return", "error");
    } finally {
      setSaving(false);
    }
  }

  const columns = [
    { key: "po_number", label: "PO No.", sortable: true },
    { key: "vendor_name", label: "Vendor", sortable: true },
    { key: "item_name", label: "Item", sortable: true },
    {
      key: "rejected_qty",
      label: "Rejected Qty",
      render: (row: Record<string, unknown>) => row.rejected_qty ?? "\u2014",
    },
    {
      key: "return_qty",
      label: "Return Qty",
      render: (row: Record<string, unknown>) => row.return_qty ?? "\u2014",
    },
    { key: "transport_mode", label: "Transport" },
    { key: "return_date", label: "Return Date", sortable: true },
    {
      key: "status",
      label: "Status",
      render: (row: Record<string, unknown>) => (
        <Badge variant={STATUS_VARIANT[row.status as string] || "default"}>
          {(row.status as string).replace(/_/g, " ")}
        </Badge>
      ),
    },
  ];

  const inputStyles = {
    background: "var(--bg-elevated)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Rejected Material Returns"
        subtitle="Track and manage returns of rejected materials to vendors."
        breadcrumbs={[
          { label: "Procurement", href: "/procurement" },
          { label: "Rejected Returns" },
        ]}
        actions={
          <button
            onClick={() => setShowForm(true)}
            className="flex items-center gap-1.5 px-3 py-2 text-sm font-medium rounded-lg transition-colors"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Plus size={14} /> New Return
          </button>
        }
      />

      <DataTable
        columns={columns}
        data={returns}
        loading={loading}
        emptyMessage="No rejected returns found"
        emptyIcon={RotateCcw}
      />

      {/* Create Modal */}
      <Modal
        open={showForm}
        onClose={() => setShowForm(false)}
        title="New Rejected Return"
        size="lg"
        footer={
          <>
            <button
              onClick={() => setShowForm(false)}
              className="px-3 py-2 text-sm rounded-lg transition-colors"
              style={{ color: "var(--text-muted)", background: "var(--bg-elevated)" }}
            >
              Cancel
            </button>
            <button
              onClick={(e) => handleCreate(e as unknown as React.FormEvent)}
              disabled={saving}
              className="px-3 py-2 text-sm font-medium rounded-lg transition-colors disabled:opacity-50"
              style={{ background: "var(--accent)", color: "#fff" }}
            >
              {saving ? "Creating..." : "Create Return"}
            </button>
          </>
        }
      >
        <form onSubmit={handleCreate} id="rejected-return-form">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className={labelClass} style={{ color: "var(--text-muted)" }}>PO Number</label>
              <input type="text" value={form.po_number} onChange={(e) => setForm({ ...form, po_number: e.target.value })} className={inputClass} style={inputStyles} />
            </div>
            <div>
              <label className={labelClass} style={{ color: "var(--text-muted)" }}>Vendor Name</label>
              <input type="text" value={form.vendor_name} onChange={(e) => setForm({ ...form, vendor_name: e.target.value })} className={inputClass} style={inputStyles} />
            </div>
            <div>
              <label className={labelClass} style={{ color: "var(--text-muted)" }}>Item Name</label>
              <input type="text" value={form.item_name} onChange={(e) => setForm({ ...form, item_name: e.target.value })} className={inputClass} style={inputStyles} />
            </div>
            <div>
              <label className={labelClass} style={{ color: "var(--text-muted)" }}>Rejected Qty</label>
              <input type="number" value={form.rejected_qty} onChange={(e) => setForm({ ...form, rejected_qty: e.target.value })} className={inputClass} style={inputStyles} />
            </div>
            <div>
              <label className={labelClass} style={{ color: "var(--text-muted)" }}>Return Qty</label>
              <input type="number" value={form.return_qty} onChange={(e) => setForm({ ...form, return_qty: e.target.value })} className={inputClass} style={inputStyles} />
            </div>
            <div>
              <label className={labelClass} style={{ color: "var(--text-muted)" }}>Transport Mode</label>
              <input type="text" value={form.transport_mode} onChange={(e) => setForm({ ...form, transport_mode: e.target.value })} placeholder="Road, Courier, etc." className={inputClass} style={inputStyles} />
            </div>
            <div>
              <label className={labelClass} style={{ color: "var(--text-muted)" }}>Transporter Name</label>
              <input type="text" value={form.transporter_name} onChange={(e) => setForm({ ...form, transporter_name: e.target.value })} className={inputClass} style={inputStyles} />
            </div>
            <div>
              <label className={labelClass} style={{ color: "var(--text-muted)" }}>LR Number</label>
              <input type="text" value={form.lr_number} onChange={(e) => setForm({ ...form, lr_number: e.target.value })} className={inputClass} style={inputStyles} />
            </div>
            <div>
              <label className={labelClass} style={{ color: "var(--text-muted)" }}>Return Date</label>
              <input type="date" value={form.return_date} onChange={(e) => setForm({ ...form, return_date: e.target.value })} className={inputClass} style={inputStyles} />
            </div>
            <div>
              <label className={labelClass} style={{ color: "var(--text-muted)" }}>Remark</label>
              <input type="text" value={form.remark} onChange={(e) => setForm({ ...form, remark: e.target.value })} className={inputClass} style={inputStyles} />
            </div>
          </div>
        </form>
      </Modal>
    </div>
  );
}
