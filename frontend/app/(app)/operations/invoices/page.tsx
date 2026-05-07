"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Modal } from "@/components/ui/modal";
import { showToast } from "@/components/ui/toast";
import { humanize } from "@/lib/utils";
import { Plus, FileText, Download } from "lucide-react";

interface Invoice {
  id: string;
  invoice_number: string;
  invoice_date: string;
  dispatch_advice_id: string | null;
  total_amount: number | null;
  status: string;
  created_at: string;
}

const STATUS_BADGE: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  draft: "default",
  issued: "info",
  paid: "success",
  cancelled: "error",
};

const inputCls = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors duration-150";
const inputStyle: React.CSSProperties = {
  background: "var(--bg-card)",
  borderColor: "var(--border-primary)",
  color: "var(--text-primary)",
};
const labelCls = "block text-xs font-medium uppercase tracking-wider mb-1";
const labelStyle: React.CSSProperties = { color: "var(--text-muted)" };

export default function InvoicesListPage() {
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [createForm, setCreateForm] = useState({
    invoice_number: "",
    invoice_date: "",
    dispatch_advice_id: "",
    total_amount: "",
    doer_name: "",
  });
  const [createLoading, setCreateLoading] = useState(false);

  async function loadInvoices() {
    setLoading(true);
    try {
      const resp = await api.get("/api/operations/invoices");
      if (resp.ok) {
        const data = await resp.json();
        setInvoices(Array.isArray(data) ? data : data.items || []);
      } else {
        setError("Failed to load invoices");
      }
    } catch {
      setError("Connection error");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadInvoices();
  }, []);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setCreateLoading(true);
    try {
      const payload = {
        invoice_number: createForm.invoice_number,
        invoice_date: createForm.invoice_date || null,
        dispatch_advice_id: createForm.dispatch_advice_id || null,
        total_amount: createForm.total_amount ? Number(createForm.total_amount) : null,
        doer_name: createForm.doer_name || null,
      };
      const resp = await api.post("/api/operations/invoices", payload);
      if (resp.ok) {
        setShowCreate(false);
        setCreateForm({ invoice_number: "", invoice_date: "", dispatch_advice_id: "", total_amount: "", doer_name: "" });
        showToast("Invoice created successfully", "success");
        loadInvoices();
      } else {
        const errData = await resp.json().catch(() => null);
        showToast(errData?.detail || "Failed to create invoice", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setCreateLoading(false);
    }
  }

  const columns = [
    { key: "invoice_number", label: "Invoice No.", sortable: true },
    {
      key: "invoice_date",
      label: "Date",
      sortable: true,
      render: (row: Invoice) =>
        row.invoice_date ? new Date(row.invoice_date).toLocaleDateString() : "\u2014",
    },
    {
      key: "dispatch_advice_id",
      label: "DA ID",
      render: (row: Invoice) =>
        row.dispatch_advice_id ? (
          <Link
            href={`/operations/dispatch-advice/${row.dispatch_advice_id}`}
            className="font-mono transition-colors duration-150"
            style={{ color: "var(--accent)" }}
          >
            {row.dispatch_advice_id.slice(0, 8)}...
          </Link>
        ) : (
          "\u2014"
        ),
    },
    {
      key: "total_amount",
      label: "Total Amount",
      className: "text-right",
      sortable: true,
      render: (row: Invoice) =>
        row.total_amount != null ? Number(row.total_amount).toLocaleString() : "\u2014",
    },
    {
      key: "status",
      label: "Status",
      render: (row: Invoice) => (
        <Badge variant={STATUS_BADGE[row.status] || "default"}>{humanize(row.status)}</Badge>
      ),
    },
    {
      key: "_actions",
      label: "Actions",
      render: (row: Invoice) => (
        <a
          href={`/api/operations/invoices/${row.id}/pdf`}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-1.5 transition-colors duration-150"
          style={{ color: "var(--text-muted)" }}
          onMouseEnter={(e) => (e.currentTarget.style.color = "var(--accent)")}
          onMouseLeave={(e) => (e.currentTarget.style.color = "var(--text-muted)")}
        >
          <Download size={14} />
          PDF
        </a>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Invoices"
        subtitle="View and create invoices linked to dispatch advice."
        breadcrumbs={[
          { label: "Operations", href: "/operations" },
          { label: "Invoices" },
        ]}
        actions={
          <button
            onClick={() => setShowCreate(true)}
            className="inline-flex items-center gap-2 text-white text-sm font-medium px-4 py-2 rounded-lg transition-colors duration-150"
            style={{ background: "var(--accent)" }}
          >
            <Plus size={16} />
            New Invoice
          </button>
        }
      />

      <Modal
        open={showCreate}
        onClose={() => setShowCreate(false)}
        title="Create Invoice"
        footer={
          <>
            <button
              onClick={() => setShowCreate(false)}
              className="border text-sm px-4 py-2 rounded-lg transition-colors duration-150"
              style={{ background: "var(--bg-card)", borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
            >
              Cancel
            </button>
            <button
              onClick={(e) => {
                const form = (e.currentTarget.closest("[role=dialog]") || document).querySelector("form");
                if (form) form.requestSubmit();
              }}
              disabled={createLoading}
              className="inline-flex items-center gap-2 text-white text-sm font-medium px-4 py-2 rounded-lg disabled:opacity-50 transition-colors duration-150"
              style={{ background: "var(--accent)" }}
            >
              <FileText size={14} />
              {createLoading ? "Creating..." : "Create Invoice"}
            </button>
          </>
        }
      >
        <form onSubmit={handleCreate} className="space-y-4">
          <div>
            <label className={labelCls} style={labelStyle}>Invoice Number *</label>
            <input type="text" required value={createForm.invoice_number} onChange={(e) => setCreateForm((f) => ({ ...f, invoice_number: e.target.value }))} className={inputCls} style={inputStyle} />
          </div>
          <div>
            <label className={labelCls} style={labelStyle}>Invoice Date</label>
            <input type="date" value={createForm.invoice_date} onChange={(e) => setCreateForm((f) => ({ ...f, invoice_date: e.target.value }))} className={inputCls} style={inputStyle} />
          </div>
          <div>
            <label className={labelCls} style={labelStyle}>Dispatch Advice ID</label>
            <input type="text" placeholder="UUID of linked DA" value={createForm.dispatch_advice_id} onChange={(e) => setCreateForm((f) => ({ ...f, dispatch_advice_id: e.target.value }))} className={inputCls} style={inputStyle} />
          </div>
          <div>
            <label className={labelCls} style={labelStyle}>Total Amount</label>
            <input type="number" step="0.01" value={createForm.total_amount} onChange={(e) => setCreateForm((f) => ({ ...f, total_amount: e.target.value }))} className={inputCls} style={inputStyle} />
          </div>
          <div>
            <label className={labelCls} style={labelStyle}>Doer Name</label>
            <input type="text" value={createForm.doer_name} onChange={(e) => setCreateForm((f) => ({ ...f, doer_name: e.target.value }))} className={inputCls} style={inputStyle} />
          </div>
        </form>
      </Modal>

      {error && <p className="text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <DataTable
        columns={columns}
        data={invoices}
        loading={loading}
        emptyMessage="No invoices found"
        emptyIcon={FileText}
      />
    </div>
  );
}
