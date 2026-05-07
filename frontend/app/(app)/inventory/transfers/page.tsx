"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Modal } from "@/components/ui/modal";
import { showToast } from "@/components/ui/toast";
import { ArrowRightLeft, Plus } from "lucide-react";

interface StockTransfer {
  id: string;
  transfer_number: string;
  item_name: string;
  from_godown_name: string;
  to_godown_name: string;
  quantity: number;
  uom: string | null;
  status: string;
  initiated_by: string | null;
  initiated_at: string;
  received_at: string | null;
}

const STATUS_MAP: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  initiated: "info", in_transit: "warning", received: "success", cancelled: "error",
};

const inputClass = "w-full px-3 py-2 rounded-lg text-sm outline-none";
const inputStyle = { background: "var(--bg-primary)", border: "1px solid var(--border-primary)", color: "var(--text-primary)" };

export default function TransferListPage() {
  const [items, setItems] = useState<StockTransfer[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({ stock_item_id: "", from_godown_id: "", to_godown_id: "", quantity: "", notes: "" });

  function loadData() {
    setLoading(true);
    const params = new URLSearchParams({ page: String(page), page_size: "25" });
    if (statusFilter) params.set("status", statusFilter);
    api.get(`/api/inventory/transfers?${params.toString()}`)
      .then(async (resp) => { if (resp.ok) { const d = await resp.json(); setItems(d.items); setTotal(d.total); } else setError("Failed to load transfers"); })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }

  useEffect(() => { loadData(); }, [page, statusFilter]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      const resp = await api.post("/api/inventory/transfers", {
        stock_item_id: form.stock_item_id,
        from_godown_id: form.from_godown_id,
        to_godown_id: form.to_godown_id,
        quantity: Number(form.quantity),
        notes: form.notes || undefined,
      });
      if (resp.ok) { showToast("Transfer created", "success"); setShowCreate(false); loadData(); }
      else { const err = await resp.json().catch(() => null); setError(err?.detail || "Failed to create transfer"); }
    } catch { setError("Connection error"); }
    finally { setSaving(false); }
  }

  const columns: Column[] = [
    { key: "transfer_number", label: "Transfer No.", sortable: true },
    { key: "item_name", label: "Item", sortable: true },
    { key: "from_godown_name", label: "From" },
    { key: "to_godown_name", label: "To" },
    { key: "quantity", label: "Quantity", className: "text-right", render: (row) => <span className="font-mono">{Number(row.quantity).toLocaleString()} {row.uom || ""}</span> },
    { key: "status", label: "Status", render: (row) => <Badge variant={STATUS_MAP[row.status] || "default"}>{row.status?.replace(/_/g, " ")}</Badge> },
    { key: "initiated_at", label: "Date", render: (row) => new Date(row.initiated_at).toLocaleDateString() },
  ];

  return (
    <div>
      <PageHeader title="Stock Transfers" breadcrumbs={[{ label: "Inventory", href: "/inventory" }, { label: "Transfers" }]}
        actions={
          <button onClick={() => setShowCreate(true)} className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium" style={{ background: "var(--accent)", color: "#ffffff" }}>
            <Plus size={16} /> New Transfer
          </button>
        }
      />
      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <div className="flex gap-3 mb-4">
        <select value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
          className="px-3 py-2 rounded-lg text-sm outline-none" style={{ background: "var(--bg-card)", border: "1px solid var(--border-primary)", color: "var(--text-primary)" }}>
          <option value="">All Statuses</option>
          <option value="initiated">Initiated</option>
          <option value="in_transit">In Transit</option>
          <option value="received">Received</option>
          <option value="cancelled">Cancelled</option>
        </select>
      </div>

      <DataTable columns={columns} data={items} loading={loading} emptyMessage="No transfers found" emptyIcon={ArrowRightLeft}
        pagination={{ page, pageSize: 25, total, onPageChange: setPage }} />

      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="New Stock Transfer">
        <form onSubmit={handleCreate} className="space-y-4">
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Stock Item ID *</label>
            <input type="text" required value={form.stock_item_id} onChange={(e) => setForm({ ...form, stock_item_id: e.target.value })} className={inputClass} style={inputStyle} placeholder="Enter stock item ID" />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>From Godown ID *</label>
              <input type="text" required value={form.from_godown_id} onChange={(e) => setForm({ ...form, from_godown_id: e.target.value })} className={inputClass} style={inputStyle} />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>To Godown ID *</label>
              <input type="text" required value={form.to_godown_id} onChange={(e) => setForm({ ...form, to_godown_id: e.target.value })} className={inputClass} style={inputStyle} />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Quantity *</label>
            <input type="number" step="0.01" required value={form.quantity} onChange={(e) => setForm({ ...form, quantity: e.target.value })} className={inputClass} style={inputStyle} />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Notes</label>
            <textarea rows={2} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} className={inputClass} style={inputStyle} />
          </div>
          <div className="flex gap-3 pt-2">
            <button type="submit" disabled={saving} className="px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50" style={{ background: "var(--accent)", color: "#ffffff" }}>
              {saving ? "Creating..." : "Create Transfer"}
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
