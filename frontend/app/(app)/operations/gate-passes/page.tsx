"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Modal } from "@/components/ui/modal";
import { showToast } from "@/components/ui/toast";
import { humanize } from "@/lib/utils";
import { Plus, DoorOpen } from "lucide-react";

interface GatePass {
  id: string;
  pass_number: string;
  pass_type: string;
  dispatch_advice_id: string | null;
  vehicle_number: string | null;
  driver_name: string | null;
  material_description: string | null;
  status: string;
  gate_in_time: string | null;
  gate_out_time: string | null;
  remarks: string | null;
  created_at: string;
}

const TYPE_BADGE: Record<string, "info" | "warning" | "default"> = {
  inward: "info",
  outward: "warning",
  returnable: "default",
};

const STATUS_BADGE: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  open: "warning",
  in_progress: "info",
  closed: "success",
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

function formatTime(ts: string | null): string {
  if (!ts) return "\u2014";
  const d = new Date(ts);
  return `${d.toLocaleDateString()} ${d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`;
}

export default function GatePassesPage() {
  const [passes, setPasses] = useState<GatePass[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [createForm, setCreateForm] = useState({
    pass_type: "outward",
    dispatch_advice_id: "",
    vehicle_number: "",
    driver_name: "",
    material_description: "",
    remarks: "",
  });
  const [createLoading, setCreateLoading] = useState(false);

  async function loadPasses() {
    setLoading(true);
    try {
      const resp = await api.get("/api/operations/gate-passes");
      if (resp.ok) {
        const data = await resp.json();
        setPasses(Array.isArray(data) ? data : data.items || []);
      } else {
        setError("Failed to load gate passes");
      }
    } catch {
      setError("Connection error");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadPasses();
  }, []);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setCreateLoading(true);
    try {
      const payload = {
        pass_type: createForm.pass_type,
        dispatch_advice_id: createForm.dispatch_advice_id || null,
        vehicle_number: createForm.vehicle_number || null,
        driver_name: createForm.driver_name || null,
        material_description: createForm.material_description || null,
        remarks: createForm.remarks || null,
      };
      const resp = await api.post("/api/operations/gate-passes", payload);
      if (resp.ok) {
        setShowCreate(false);
        setCreateForm({ pass_type: "outward", dispatch_advice_id: "", vehicle_number: "", driver_name: "", material_description: "", remarks: "" });
        showToast("Gate pass created successfully", "success");
        loadPasses();
      } else {
        const errData = await resp.json().catch(() => null);
        showToast(errData?.detail || "Failed to create gate pass", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setCreateLoading(false);
    }
  }

  const columns = [
    { key: "pass_number", label: "Pass No.", sortable: true },
    {
      key: "pass_type",
      label: "Type",
      render: (row: GatePass) => (
        <Badge variant={TYPE_BADGE[row.pass_type] || "default"}>{humanize(row.pass_type)}</Badge>
      ),
    },
    { key: "vehicle_number", label: "Vehicle", sortable: true },
    { key: "driver_name", label: "Driver", sortable: true },
    {
      key: "status",
      label: "Status",
      render: (row: GatePass) => (
        <Badge variant={STATUS_BADGE[row.status] || "default"}>{humanize(row.status)}</Badge>
      ),
    },
    {
      key: "gate_in_time",
      label: "Gate In",
      render: (row: GatePass) => formatTime(row.gate_in_time),
    },
    {
      key: "gate_out_time",
      label: "Gate Out",
      render: (row: GatePass) => formatTime(row.gate_out_time),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Gate Passes"
        subtitle="Manage inward, outward, and returnable gate passes."
        breadcrumbs={[
          { label: "Operations", href: "/operations" },
          { label: "Gate Passes" },
        ]}
        actions={
          <button
            onClick={() => setShowCreate(true)}
            className="inline-flex items-center gap-2 text-white text-sm font-medium px-4 py-2 rounded-lg transition-colors duration-150"
            style={{ background: "var(--accent)" }}
          >
            <Plus size={16} />
            New Gate Pass
          </button>
        }
      />

      <Modal
        open={showCreate}
        onClose={() => setShowCreate(false)}
        title="New Gate Pass"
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
              <DoorOpen size={14} />
              {createLoading ? "Creating..." : "Create Gate Pass"}
            </button>
          </>
        }
      >
        <form onSubmit={handleCreate} className="space-y-4">
          <div>
            <label className={labelCls} style={labelStyle}>Pass Type *</label>
            <select value={createForm.pass_type} onChange={(e) => setCreateForm((f) => ({ ...f, pass_type: e.target.value }))} className={inputCls} style={inputStyle}>
              <option value="inward">Inward</option>
              <option value="outward">Outward</option>
              <option value="returnable">Returnable</option>
            </select>
          </div>
          <div>
            <label className={labelCls} style={labelStyle}>DA ID</label>
            <input type="text" placeholder="UUID of linked DA (optional)" value={createForm.dispatch_advice_id} onChange={(e) => setCreateForm((f) => ({ ...f, dispatch_advice_id: e.target.value }))} className={inputCls} style={inputStyle} />
          </div>
          <div>
            <label className={labelCls} style={labelStyle}>Vehicle Number</label>
            <input type="text" value={createForm.vehicle_number} onChange={(e) => setCreateForm((f) => ({ ...f, vehicle_number: e.target.value }))} className={inputCls} style={inputStyle} />
          </div>
          <div>
            <label className={labelCls} style={labelStyle}>Driver Name</label>
            <input type="text" value={createForm.driver_name} onChange={(e) => setCreateForm((f) => ({ ...f, driver_name: e.target.value }))} className={inputCls} style={inputStyle} />
          </div>
          <div>
            <label className={labelCls} style={labelStyle}>Material Description</label>
            <textarea value={createForm.material_description} onChange={(e) => setCreateForm((f) => ({ ...f, material_description: e.target.value }))} rows={2} className={inputCls} style={inputStyle} />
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
        data={passes}
        loading={loading}
        emptyMessage="No gate passes found"
        emptyIcon={DoorOpen}
      />
    </div>
  );
}
