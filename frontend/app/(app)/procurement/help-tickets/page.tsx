"use client";

import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Badge } from "@/components/ui/badge";
import { DataTable } from "@/components/ui/data-table";
import { Card, CardContent } from "@/components/ui/card";
import { Modal } from "@/components/ui/modal";
import { showToast } from "@/components/ui/toast";
import { Ticket, Plus, CheckCircle, Lock } from "lucide-react";

interface HelpTicket {
  id: string;
  ticket_no: string | null;
  ticket_raised_by: string | null;
  assign_to: string | null;
  issue: string | null;
  reference_no: string | null;
  vendor_transporter_name: string | null;
  ticket_status: string;
  is_ticket_resolved: boolean;
  ticket_resolved_remark: string | null;
  ticket_closed_remark: string | null;
  created_at: string | null;
}

const STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  open: "info",
  in_progress: "warning",
  resolved: "success",
  closed: "default",
};

const inputClass = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors";
const labelClass = "block text-sm font-medium mb-1";
const inputStyles = {
  background: "var(--bg-elevated)",
  borderColor: "var(--border-primary)",
  color: "var(--text-primary)",
};

export default function HelpTicketsPage() {
  const [tickets, setTickets] = useState<HelpTicket[]>([]);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [showNewForm, setShowNewForm] = useState(false);
  const [newForm, setNewForm] = useState({
    ticket_raised_by: "",
    assign_to: "",
    issue: "",
    reference_no: "",
    vendor_transporter_name: "",
  });

  async function loadTickets() {
    setLoading(true);
    try {
      const resp = await api.get("/api/procurement/help-tickets");
      if (resp.ok) setTickets(unwrapList<HelpTicket>(await resp.json()));
    } catch {
      showToast("Failed to load tickets", "error");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadTickets();
  }, []);

  async function handleCreate() {
    setActionLoading(true);
    try {
      const payload: Record<string, string | null> = {};
      for (const [key, val] of Object.entries(newForm)) {
        payload[key] = val.trim() || null;
      }
      const resp = await api.post("/api/procurement/help-tickets", payload);
      if (resp.ok) {
        showToast("Ticket created", "success");
        setShowNewForm(false);
        setNewForm({ ticket_raised_by: "", assign_to: "", issue: "", reference_no: "", vendor_transporter_name: "" });
        await loadTickets();
      } else {
        showToast("Failed to create ticket", "error");
      }
    } catch {
      showToast("Failed to create ticket", "error");
    } finally {
      setActionLoading(false);
    }
  }

  async function resolveTicket(ticketId: string) {
    setActionLoading(true);
    try {
      await api.post(`/api/procurement/help-tickets/${ticketId}/resolve`, { remark: "Resolved" });
      showToast("Ticket resolved", "success");
      await loadTickets();
    } catch {
      showToast("Action failed", "error");
    } finally {
      setActionLoading(false);
    }
  }

  async function closeTicket(ticketId: string) {
    setActionLoading(true);
    try {
      await api.post(`/api/procurement/help-tickets/${ticketId}/close`, { remark: "Closed" });
      showToast("Ticket closed", "success");
      await loadTickets();
    } catch {
      showToast("Action failed", "error");
    } finally {
      setActionLoading(false);
    }
  }

  const columns = [
    { key: "ticket_no", label: "Ticket No.", sortable: true },
    { key: "ticket_raised_by", label: "Raised By", sortable: true },
    { key: "assign_to", label: "Assigned To" },
    {
      key: "issue",
      label: "Issue",
      render: (row: Record<string, unknown>) => (
        <span className="max-w-xs truncate block">{(row.issue as string) || "\u2014"}</span>
      ),
    },
    {
      key: "ticket_status",
      label: "Status",
      render: (row: Record<string, unknown>) => (
        <Badge variant={STATUS_VARIANT[row.ticket_status as string] || "default"}>
          {(row.ticket_status as string).replace(/_/g, " ")}
        </Badge>
      ),
    },
    {
      key: "created_at",
      label: "Date",
      sortable: true,
      render: (row: Record<string, unknown>) => (row.created_at as string)?.slice(0, 10) || "\u2014",
    },
    {
      key: "actions",
      label: "Actions",
      render: (row: Record<string, unknown>) => (
        <div className="flex gap-2" onClick={(e) => e.stopPropagation()}>
          {row.ticket_status !== "resolved" && row.ticket_status !== "closed" && (
            <button
              onClick={() => resolveTicket(row.id as string)}
              disabled={actionLoading}
              className="flex items-center gap-1 px-2 py-1 text-xs rounded font-medium transition-colors disabled:opacity-50"
              style={{ background: "var(--success-bg)", color: "var(--success)" }}
            >
              <CheckCircle size={12} /> Resolve
            </button>
          )}
          {row.ticket_status !== "closed" && (
            <button
              onClick={() => closeTicket(row.id as string)}
              disabled={actionLoading}
              className="flex items-center gap-1 px-2 py-1 text-xs rounded font-medium transition-colors disabled:opacity-50"
              style={{ background: "var(--bg-elevated)", color: "var(--text-muted)" }}
            >
              <Lock size={12} /> Close
            </button>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Help Tickets"
        subtitle="Track procurement-related issues and requests."
        breadcrumbs={[
          { label: "Procurement", href: "/procurement" },
          { label: "Help Tickets" },
        ]}
        actions={
          <button
            onClick={() => setShowNewForm(true)}
            className="flex items-center gap-1.5 px-3 py-2 text-sm font-medium rounded-lg transition-colors"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Plus size={14} /> New Ticket
          </button>
        }
      />

      <DataTable
        columns={columns}
        data={tickets}
        loading={loading}
        emptyMessage="No help tickets found"
        emptyIcon={Ticket}
      />

      {/* New Ticket Modal */}
      <Modal
        open={showNewForm}
        onClose={() => setShowNewForm(false)}
        title="Raise a Ticket"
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
              onClick={handleCreate}
              disabled={actionLoading}
              className="px-3 py-2 text-sm font-medium rounded-lg transition-colors disabled:opacity-50"
              style={{ background: "var(--accent)", color: "#fff" }}
            >
              {actionLoading ? "Creating..." : "Create Ticket"}
            </button>
          </>
        }
      >
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className={labelClass} style={{ color: "var(--text-muted)" }}>Raised By</label>
            <input type="text" value={newForm.ticket_raised_by} onChange={(e) => setNewForm({ ...newForm, ticket_raised_by: e.target.value })} className={inputClass} style={inputStyles} />
          </div>
          <div>
            <label className={labelClass} style={{ color: "var(--text-muted)" }}>Assign To</label>
            <input type="text" value={newForm.assign_to} onChange={(e) => setNewForm({ ...newForm, assign_to: e.target.value })} className={inputClass} style={inputStyles} />
          </div>
          <div>
            <label className={labelClass} style={{ color: "var(--text-muted)" }}>Reference No.</label>
            <input type="text" value={newForm.reference_no} onChange={(e) => setNewForm({ ...newForm, reference_no: e.target.value })} placeholder="PO / GRN / Invoice No." className={inputClass} style={inputStyles} />
          </div>
          <div>
            <label className={labelClass} style={{ color: "var(--text-muted)" }}>Vendor / Transporter</label>
            <input type="text" value={newForm.vendor_transporter_name} onChange={(e) => setNewForm({ ...newForm, vendor_transporter_name: e.target.value })} className={inputClass} style={inputStyles} />
          </div>
          <div className="md:col-span-2">
            <label className={labelClass} style={{ color: "var(--text-muted)" }}>Issue Description</label>
            <textarea value={newForm.issue} onChange={(e) => setNewForm({ ...newForm, issue: e.target.value })} rows={3} className={inputClass} style={inputStyles} />
          </div>
        </div>
      </Modal>
    </div>
  );
}
