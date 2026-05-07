"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Wrench, Search } from "lucide-react";

interface Equipment {
  id: string;
  equipment_name: string;
  equipment_code: string | null;
  equipment_type: string | null;
  location: string | null;
  manufacturer: string | null;
  model_number: string | null;
  serial_number: string | null;
  installation_date: string | null;
  last_maintenance_date: string | null;
  next_maintenance_date: string | null;
  status: string;
  is_active: boolean;
  created_at: string;
}

const STATUS_MAP: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  operational: "success", under_maintenance: "warning", breakdown: "error", decommissioned: "default", idle: "info",
};

export default function EquipmentListPage() {
  const [items, setItems] = useState<Equipment[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams({ page: String(page), page_size: "25" });
    if (search) params.set("search", search);
    if (statusFilter) params.set("status", statusFilter);
    api.get(`/api/inventory/equipment?${params.toString()}`)
      .then(async (resp) => { if (resp.ok) { const d = await resp.json(); setItems(d.items); setTotal(d.total); } else setError("Failed to load equipment"); })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, [page, search, statusFilter]);

  const columns: Column[] = [
    { key: "equipment_name", label: "Equipment Name", sortable: true },
    { key: "equipment_code", label: "Code", render: (row) => row.equipment_code || "\u2014" },
    { key: "equipment_type", label: "Type", render: (row) => row.equipment_type ? <Badge variant="outline">{row.equipment_type}</Badge> : "\u2014" },
    { key: "location", label: "Location", render: (row) => row.location || "\u2014" },
    { key: "manufacturer", label: "Manufacturer", render: (row) => row.manufacturer || "\u2014" },
    { key: "serial_number", label: "Serial No.", render: (row) => row.serial_number || "\u2014" },
    {
      key: "next_maintenance_date", label: "Next Maintenance",
      render: (row) => {
        if (!row.next_maintenance_date) return "\u2014";
        const d = new Date(row.next_maintenance_date);
        const overdue = d < new Date();
        return <span style={{ color: overdue ? "var(--error)" : "var(--text-primary)", fontWeight: overdue ? 700 : 400 }}>{d.toLocaleDateString()}</span>;
      },
    },
    { key: "status", label: "Status", render: (row) => <Badge variant={STATUS_MAP[row.status] || "default"}>{row.status?.replace(/_/g, " ")}</Badge> },
  ];

  return (
    <div>
      <PageHeader title="Equipment" breadcrumbs={[{ label: "Inventory", href: "/inventory" }, { label: "Equipment" }]} />
      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <div className="flex gap-3 mb-4">
        <div className="relative flex-1 max-w-md">
          <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: "var(--text-muted)" }} />
          <input type="text" placeholder="Search equipment..." value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            className="w-full pl-9 pr-3 py-2 rounded-lg text-sm outline-none"
            style={{ background: "var(--bg-card)", border: "1px solid var(--border-primary)", color: "var(--text-primary)" }} />
        </div>
        <select value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
          className="px-3 py-2 rounded-lg text-sm outline-none" style={{ background: "var(--bg-card)", border: "1px solid var(--border-primary)", color: "var(--text-primary)" }}>
          <option value="">All Statuses</option>
          <option value="operational">Operational</option>
          <option value="under_maintenance">Under Maintenance</option>
          <option value="breakdown">Breakdown</option>
          <option value="idle">Idle</option>
          <option value="decommissioned">Decommissioned</option>
        </select>
      </div>

      <DataTable columns={columns} data={items} loading={loading} emptyMessage="No equipment found" emptyIcon={Wrench}
        pagination={{ page, pageSize: 25, total, onPageChange: setPage }} />
    </div>
  );
}
