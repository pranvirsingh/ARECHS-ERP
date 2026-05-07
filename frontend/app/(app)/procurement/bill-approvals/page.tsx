"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Badge } from "@/components/ui/badge";
import { DataTable } from "@/components/ui/data-table";
import { Card, CardContent } from "@/components/ui/card";
import { Modal } from "@/components/ui/modal";
import { showToast } from "@/components/ui/toast";
import { Receipt, Plus, CheckCircle, XCircle } from "lucide-react";

interface BillApproval {
  id: string;
  po_number: string | null;
  vendor_name: string | null;
  invoice_number: string | null;
  invoice_date: string | null;
  bill_status: string;
  final_payable_amount: string | null;
  basic_amount: string | null;
  gst_amount: string | null;
  other_charges: string | null;
  doer_name: string | null;
  remark: string | null;
  created_at: string | null;
}

const STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  pending: "warning",
  approved: "success",
  rejected: "error",
  on_hold: "warning",
  paid: "info",
};

const inputClass = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors";
const labelClass = "block text-sm font-medium mb-1";
const inputStyles = {
  background: "var(--bg-elevated)",
  borderColor: "var(--border-primary)",
  color: "var(--text-primary)",
};

export default function BillApprovalsPage() {
  const router = useRouter();
  const [bills, setBills] = useState<BillApproval[]>([]);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [showNewForm, setShowNewForm] = useState(false);
  const [newForm, setNewForm] = useState({
    po_number: "",
    vendor_name: "",
    invoice_number: "",
    invoice_date: "",
    basic_amount: "",
    gst_amount: "",
    other_charges: "",
    final_payable_amount: "",
    doer_name: "",
    remark: "",
  });

  async function loadBills() {
    setLoading(true);
    try {
      const resp = await api.get("/api/procurement/bill-approvals");
      if (resp.ok) setBills(unwrapList<BillApproval>(await resp.json()));
    } catch {
      showToast("Failed to load bills", "error");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadBills();
  }, []);

  async function updateStatus(billId: string, newStatus: string) {
    setActionLoading(true);
    try {
      const resp = await api.put(`/api/procurement/bill-approvals/${billId}/status`, {
        bill_status: newStatus,
      });
      if (resp.ok) {
        showToast(`Bill ${newStatus}`, "success");
        await loadBills();
      } else {
        showToast("Action failed", "error");
      }
    } catch {
      showToast("Action failed", "error");
    } finally {
      setActionLoading(false);
    }
  }

  async function handleCreateBill(e: React.FormEvent) {
    e.preventDefault();
    setActionLoading(true);
    try {
      const payload: Record<string, string | number | null> = {};
      for (const [key, val] of Object.entries(newForm)) {
        if (["basic_amount", "gst_amount", "other_charges", "final_payable_amount"].includes(key)) {
          payload[key] = val ? Number(val) : null;
        } else {
          payload[key] = val || null;
        }
      }
      const resp = await api.post("/api/procurement/bill-approvals", payload);
      if (resp.ok) {
        showToast("Bill created", "success");
        setShowNewForm(false);
        setNewForm({ po_number: "", vendor_name: "", invoice_number: "", invoice_date: "", basic_amount: "", gst_amount: "", other_charges: "", final_payable_amount: "", doer_name: "", remark: "" });
        await loadBills();
      } else {
        showToast("Failed to create bill", "error");
      }
    } catch {
      showToast("Failed to create bill", "error");
    } finally {
      setActionLoading(false);
    }
  }

  const columns = [
    {
      key: "po_number",
      label: "PO No.",
      sortable: true,
      render: (row: Record<string, unknown>) => (
        <Link href={`/procurement/bill-approvals/${row.id}`} className="transition-colors hover:underline" style={{ color: "var(--accent)" }}>
          {(row.po_number as string) || "\u2014"}
        </Link>
      ),
    },
    { key: "vendor_name", label: "Vendor", sortable: true },
    { key: "invoice_number", label: "Invoice No." },
    { key: "invoice_date", label: "Invoice Date", sortable: true },
    {
      key: "final_payable_amount",
      label: "Amount",
      sortable: true,
      render: (row: Record<string, unknown>) =>
        row.final_payable_amount ? `INR ${Number(row.final_payable_amount).toLocaleString()}` : "\u2014",
    },
    {
      key: "bill_status",
      label: "Status",
      render: (row: Record<string, unknown>) => (
        <Badge variant={STATUS_VARIANT[row.bill_status as string] || "default"}>
          {row.bill_status as string}
        </Badge>
      ),
    },
    {
      key: "actions",
      label: "Actions",
      render: (row: Record<string, unknown>) =>
        row.bill_status === "pending" ? (
          <div className="flex gap-2" onClick={(e) => e.stopPropagation()}>
            <button
              onClick={() => updateStatus(row.id as string, "approved")}
              disabled={actionLoading}
              className="flex items-center gap-1 px-2 py-1 text-xs rounded font-medium transition-colors disabled:opacity-50"
              style={{ background: "var(--success-bg)", color: "var(--success)" }}
            >
              <CheckCircle size={12} /> Approve
            </button>
            <button
              onClick={() => updateStatus(row.id as string, "rejected")}
              disabled={actionLoading}
              className="flex items-center gap-1 px-2 py-1 text-xs rounded font-medium transition-colors disabled:opacity-50"
              style={{ background: "var(--error-bg)", color: "var(--error)" }}
            >
              <XCircle size={12} /> Reject
            </button>
          </div>
        ) : null,
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Bill Approvals"
        subtitle="Review and approve vendor bills for payment processing."
        breadcrumbs={[
          { label: "Procurement", href: "/procurement" },
          { label: "Bill Approvals" },
        ]}
        actions={
          <button
            onClick={() => setShowNewForm(true)}
            className="flex items-center gap-1.5 px-3 py-2 text-sm font-medium rounded-lg transition-colors"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Plus size={14} /> New Bill
          </button>
        }
      />

      <DataTable
        columns={columns}
        data={bills}
        loading={loading}
        emptyMessage="No bill approvals found"
        emptyIcon={Receipt}
        onRowClick={(row) => router.push(`/procurement/bill-approvals/${row.id}`)}
      />

      {/* New Bill Modal */}
      <Modal
        open={showNewForm}
        onClose={() => setShowNewForm(false)}
        title="Create Bill Approval"
        size="lg"
        footer={
          <>
            <button
              onClick={() => setShowNewForm(false)}
              className="px-3 py-2 text-sm rounded-lg transition-colors"
              style={{ color: "var(--text-muted)", background: "var(--bg-elevated)" }}
            >
              Cancel
            </button>
            <button
              onClick={(e) => handleCreateBill(e as unknown as React.FormEvent)}
              disabled={actionLoading}
              className="px-3 py-2 text-sm font-medium rounded-lg transition-colors disabled:opacity-50"
              style={{ background: "var(--accent)", color: "#fff" }}
            >
              {actionLoading ? "Creating..." : "Create Bill"}
            </button>
          </>
        }
      >
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className={labelClass} style={{ color: "var(--text-muted)" }}>PO Number</label>
            <input type="text" value={newForm.po_number} onChange={(e) => setNewForm({ ...newForm, po_number: e.target.value })} className={inputClass} style={inputStyles} />
          </div>
          <div>
            <label className={labelClass} style={{ color: "var(--text-muted)" }}>Vendor Name</label>
            <input type="text" value={newForm.vendor_name} onChange={(e) => setNewForm({ ...newForm, vendor_name: e.target.value })} className={inputClass} style={inputStyles} />
          </div>
          <div>
            <label className={labelClass} style={{ color: "var(--text-muted)" }}>Invoice Number</label>
            <input type="text" value={newForm.invoice_number} onChange={(e) => setNewForm({ ...newForm, invoice_number: e.target.value })} className={inputClass} style={inputStyles} />
          </div>
          <div>
            <label className={labelClass} style={{ color: "var(--text-muted)" }}>Invoice Date</label>
            <input type="date" value={newForm.invoice_date} onChange={(e) => setNewForm({ ...newForm, invoice_date: e.target.value })} className={inputClass} style={inputStyles} />
          </div>
          <div>
            <label className={labelClass} style={{ color: "var(--text-muted)" }}>Basic Amount</label>
            <input type="number" step="0.01" value={newForm.basic_amount} onChange={(e) => setNewForm({ ...newForm, basic_amount: e.target.value })} className={inputClass} style={inputStyles} />
          </div>
          <div>
            <label className={labelClass} style={{ color: "var(--text-muted)" }}>GST Amount</label>
            <input type="number" step="0.01" value={newForm.gst_amount} onChange={(e) => setNewForm({ ...newForm, gst_amount: e.target.value })} className={inputClass} style={inputStyles} />
          </div>
          <div>
            <label className={labelClass} style={{ color: "var(--text-muted)" }}>Other Charges</label>
            <input type="number" step="0.01" value={newForm.other_charges} onChange={(e) => setNewForm({ ...newForm, other_charges: e.target.value })} className={inputClass} style={inputStyles} />
          </div>
          <div>
            <label className={labelClass} style={{ color: "var(--text-muted)" }}>Final Payable Amount</label>
            <input type="number" step="0.01" value={newForm.final_payable_amount} onChange={(e) => setNewForm({ ...newForm, final_payable_amount: e.target.value })} className={inputClass} style={inputStyles} />
          </div>
          <div>
            <label className={labelClass} style={{ color: "var(--text-muted)" }}>Doer Name</label>
            <input type="text" value={newForm.doer_name} onChange={(e) => setNewForm({ ...newForm, doer_name: e.target.value })} className={inputClass} style={inputStyles} />
          </div>
        </div>
      </Modal>
    </div>
  );
}
