"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Modal } from "@/components/ui/modal";
import { showToast } from "@/components/ui/toast";
import { Plus, Truck } from "lucide-react";

interface TransportLog {
  id: string;
  direction: string;
  transporter_name: string | null;
  vehicle_number: string | null;
  lr_number: string | null;
  lr_date: string | null;
  destination: string | null;
  weight: number | null;
  freight_amount: number | null;
  bill_status: string | null;
  remarks: string | null;
  created_at: string;
}

const DIRECTION_BADGE: Record<string, "info" | "warning"> = {
  inward: "info",
  outward: "warning",
};

const BILL_STATUS_BADGE: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  none: "default",
  submitted: "warning",
  approved: "success",
  charges_paid: "success",
  payment_released: "info",
  cheque_handed: "info",
  rejected: "error",
};

const inputCls = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors duration-150";
const inputStyle: React.CSSProperties = {
  background: "var(--bg-card)",
  borderColor: "var(--border-primary)",
  color: "var(--text-primary)",
};
const labelCls = "block text-xs font-medium uppercase tracking-wider mb-1";
const labelStyle: React.CSSProperties = { color: "var(--text-muted)" };

export default function TransportLogsPage() {
  const router = useRouter();
  const [logs, setLogs] = useState<TransportLog[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [createForm, setCreateForm] = useState({
    direction: "outward",
    dispatch_advice_id: "",
    transporter_name: "",
    vehicle_number: "",
    lr_number: "",
    lr_date: "",
    destination: "",
    weight: "",
    freight_amount: "",
    remarks: "",
  });
  const [createLoading, setCreateLoading] = useState(false);

  async function loadLogs() {
    setLoading(true);
    try {
      const resp = await api.get("/api/operations/transport-logs");
      if (resp.ok) {
        const data = await resp.json();
        setLogs(Array.isArray(data) ? data : data.items || []);
      } else {
        setError("Failed to load transport logs");
      }
    } catch {
      setError("Connection error");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadLogs();
  }, []);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setCreateLoading(true);
    try {
      const payload = {
        direction: createForm.direction,
        dispatch_advice_id: createForm.dispatch_advice_id || null,
        transporter_name: createForm.transporter_name || null,
        vehicle_number: createForm.vehicle_number || null,
        lr_number: createForm.lr_number || null,
        lr_date: createForm.lr_date || null,
        destination: createForm.destination || null,
        weight: createForm.weight ? Number(createForm.weight) : null,
        freight_amount: createForm.freight_amount ? Number(createForm.freight_amount) : null,
        remarks: createForm.remarks || null,
      };
      const resp = await api.post("/api/operations/transport-logs", payload);
      if (resp.ok) {
        setShowCreate(false);
        setCreateForm({ direction: "outward", dispatch_advice_id: "", transporter_name: "", vehicle_number: "", lr_number: "", lr_date: "", destination: "", weight: "", freight_amount: "", remarks: "" });
        showToast("Transport log created successfully", "success");
        loadLogs();
      } else {
        const errData = await resp.json().catch(() => null);
        showToast(errData?.detail || "Failed to create transport log", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setCreateLoading(false);
    }
  }

  const columns = [
    {
      key: "id",
      label: "ID",
      render: (row: TransportLog) => (
        <span className="font-mono" style={{ color: "var(--text-muted)" }}>
          {row.id.slice(0, 8)}...
        </span>
      ),
    },
    {
      key: "direction",
      label: "Direction",
      render: (row: TransportLog) => (
        <Badge variant={DIRECTION_BADGE[row.direction] || "default"}>{row.direction}</Badge>
      ),
    },
    { key: "transporter_name", label: "Transporter", sortable: true },
    { key: "vehicle_number", label: "Vehicle", sortable: true },
    { key: "lr_number", label: "LR No.", sortable: true },
    {
      key: "bill_status",
      label: "Bill Status",
      render: (row: TransportLog) => (
        <Badge variant={BILL_STATUS_BADGE[row.bill_status || "none"] || "default"}>
          {row.bill_status || "none"}
        </Badge>
      ),
    },
    {
      key: "freight_amount",
      label: "Freight Amount",
      className: "text-right",
      sortable: true,
      render: (row: TransportLog) =>
        row.freight_amount != null ? Number(row.freight_amount).toLocaleString() : "\u2014",
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Transport Logs"
        subtitle="Track inward and outward transport with freight billing."
        breadcrumbs={[
          { label: "Operations", href: "/operations" },
          { label: "Transport Logs" },
        ]}
        actions={
          <button
            onClick={() => setShowCreate(true)}
            className="inline-flex items-center gap-2 text-white text-sm font-medium px-4 py-2 rounded-lg transition-colors duration-150"
            style={{ background: "var(--accent)" }}
          >
            <Plus size={16} />
            New Transport Log
          </button>
        }
      />

      <Modal
        open={showCreate}
        onClose={() => setShowCreate(false)}
        title="New Transport Log"
        size="lg"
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
              <Truck size={14} />
              {createLoading ? "Creating..." : "Create Log"}
            </button>
          </>
        }
      >
        <form onSubmit={handleCreate} className="space-y-4">
          <div>
            <label className={labelCls} style={labelStyle}>Direction *</label>
            <select value={createForm.direction} onChange={(e) => setCreateForm((f) => ({ ...f, direction: e.target.value }))} className={inputCls} style={inputStyle}>
              <option value="inward">Inward</option>
              <option value="outward">Outward</option>
            </select>
          </div>
          <div>
            <label className={labelCls} style={labelStyle}>DA ID</label>
            <input type="text" placeholder="UUID of linked DA" value={createForm.dispatch_advice_id} onChange={(e) => setCreateForm((f) => ({ ...f, dispatch_advice_id: e.target.value }))} className={inputCls} style={inputStyle} />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className={labelCls} style={labelStyle}>Transporter Name</label>
              <input type="text" value={createForm.transporter_name} onChange={(e) => setCreateForm((f) => ({ ...f, transporter_name: e.target.value }))} className={inputCls} style={inputStyle} />
            </div>
            <div>
              <label className={labelCls} style={labelStyle}>Vehicle Number</label>
              <input type="text" value={createForm.vehicle_number} onChange={(e) => setCreateForm((f) => ({ ...f, vehicle_number: e.target.value }))} className={inputCls} style={inputStyle} />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className={labelCls} style={labelStyle}>LR Number</label>
              <input type="text" value={createForm.lr_number} onChange={(e) => setCreateForm((f) => ({ ...f, lr_number: e.target.value }))} className={inputCls} style={inputStyle} />
            </div>
            <div>
              <label className={labelCls} style={labelStyle}>LR Date</label>
              <input type="date" value={createForm.lr_date} onChange={(e) => setCreateForm((f) => ({ ...f, lr_date: e.target.value }))} className={inputCls} style={inputStyle} />
            </div>
          </div>
          <div>
            <label className={labelCls} style={labelStyle}>Destination</label>
            <input type="text" value={createForm.destination} onChange={(e) => setCreateForm((f) => ({ ...f, destination: e.target.value }))} className={inputCls} style={inputStyle} />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className={labelCls} style={labelStyle}>Weight (kg)</label>
              <input type="number" step="0.01" value={createForm.weight} onChange={(e) => setCreateForm((f) => ({ ...f, weight: e.target.value }))} className={inputCls} style={inputStyle} />
            </div>
            <div>
              <label className={labelCls} style={labelStyle}>Freight Amount</label>
              <input type="number" step="0.01" value={createForm.freight_amount} onChange={(e) => setCreateForm((f) => ({ ...f, freight_amount: e.target.value }))} className={inputCls} style={inputStyle} />
            </div>
          </div>
          <div>
            <label className={labelCls} style={labelStyle}>Remarks</label>
            <textarea value={createForm.remarks} onChange={(e) => setCreateForm((f) => ({ ...f, remarks: e.target.value }))} rows={2} className={inputCls} style={inputStyle} />
          </div>
        </form>
      </Modal>

      {error && <p className="text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <DataTable
        columns={columns}
        data={logs}
        loading={loading}
        emptyMessage="No transport logs found"
        emptyIcon={Truck}
        onRowClick={(row) => router.push(`/operations/transport/${(row as unknown as TransportLog).id}`)}
      />
    </div>
  );
}
