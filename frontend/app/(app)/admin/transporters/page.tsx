"use client";

import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Modal } from "@/components/ui/modal";
import { EmptyState } from "@/components/ui/empty-state";
import { showToast } from "@/components/ui/toast";
import {
  Truck,
  Plus,
  Edit,
  MapPin,
  Phone,
  Loader2,
  X,
} from "lucide-react";

interface Transporter {
  id: string;
  name: string;
  contact_person: string | null;
  phone: string | null;
  email: string | null;
  city: string | null;
  gst_number: string | null;
  is_active: boolean;
  branch_count: number;
}

interface Branch {
  id: string;
  name: string;
  city: string | null;
  address: string | null;
  phone: string | null;
  is_active: boolean;
}

export default function TransportersPage() {
  const [transporters, setTransporters] = useState<Transporter[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedTransporter, setSelectedTransporter] = useState<Transporter | null>(null);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [loadingBranches, setLoadingBranches] = useState(false);

  const [showCreate, setShowCreate] = useState(false);
  const [showBranchCreate, setShowBranchCreate] = useState(false);
  const [saving, setSaving] = useState(false);

  const [form, setForm] = useState({
    name: "",
    contact_person: "",
    phone: "",
    email: "",
    city: "",
    gst_number: "",
  });

  const [branchForm, setBranchForm] = useState({
    name: "",
    city: "",
    address: "",
    phone: "",
  });

  const loadTransporters = () => {
    setLoading(true);
    api
      .get("/api/admin/transporters")
      .then(async (resp) => {
        if (resp.ok) setTransporters(unwrapList<Transporter>(await resp.json()));
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadTransporters();
  }, []);

  const loadBranches = async (transporterId: string) => {
    setLoadingBranches(true);
    const resp = await api.get(`/api/admin/transporters/${transporterId}/branches`);
    if (resp.ok) setBranches(unwrapList<Branch>(await resp.json()));
    setLoadingBranches(false);
  };

  const selectTransporter = (row: Transporter) => {
    setSelectedTransporter(row);
    loadBranches(row.id);
  };

  const handleCreate = async () => {
    if (!form.name.trim()) {
      showToast("Name is required", "warning");
      return;
    }
    setSaving(true);
    try {
      const resp = await api.post("/api/admin/transporters", {
        name: form.name,
        contact_person: form.contact_person || null,
        phone: form.phone || null,
        email: form.email || null,
        city: form.city || null,
        gst_number: form.gst_number || null,
      });
      if (resp.ok) {
        showToast("Transporter created", "success");
        setShowCreate(false);
        setForm({ name: "", contact_person: "", phone: "", email: "", city: "", gst_number: "" });
        loadTransporters();
      } else {
        showToast("Failed to create transporter", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setSaving(false);
    }
  };

  const handleCreateBranch = async () => {
    if (!selectedTransporter || !branchForm.name.trim()) return;
    setSaving(true);
    try {
      const resp = await api.post(`/api/admin/transporters/${selectedTransporter.id}/branches`, {
        name: branchForm.name,
        city: branchForm.city || null,
        address: branchForm.address || null,
        phone: branchForm.phone || null,
      });
      if (resp.ok) {
        showToast("Branch added", "success");
        setShowBranchCreate(false);
        setBranchForm({ name: "", city: "", address: "", phone: "" });
        loadBranches(selectedTransporter.id);
        loadTransporters();
      } else {
        showToast("Failed to add branch", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setSaving(false);
    }
  };

  const columns: Column[] = [
    {
      key: "name",
      label: "Name",
      sortable: true,
      render: (row: Transporter) => (
        <div className="flex items-center gap-2">
          <Truck size={14} style={{ color: "var(--accent)" }} />
          <span className="font-medium" style={{ color: "var(--text-primary)" }}>
            {row.name}
          </span>
        </div>
      ),
    },
    {
      key: "contact_person",
      label: "Contact",
      render: (row: Transporter) => (
        <span style={{ color: "var(--text-secondary)" }}>
          {row.contact_person || "-"}
        </span>
      ),
    },
    {
      key: "city",
      label: "City",
      sortable: true,
    },
    {
      key: "gst_number",
      label: "GST",
      render: (row: Transporter) => (
        <span className="font-mono text-xs" style={{ color: "var(--text-muted)" }}>
          {row.gst_number || "-"}
        </span>
      ),
    },
    {
      key: "branch_count",
      label: "Branches",
      render: (row: Transporter) => (
        <Badge variant="outline">{row.branch_count}</Badge>
      ),
    },
    {
      key: "is_active",
      label: "Status",
      render: (row: Transporter) => (
        <Badge variant={row.is_active ? "success" : "default"}>
          {row.is_active ? "Active" : "Inactive"}
        </Badge>
      ),
    },
  ];

  const inputStyle: React.CSSProperties = {
    background: "var(--bg-input)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  return (
    <div>
      <PageHeader
        title="Transporters"
        subtitle="Manage transporter master list and branches"
        breadcrumbs={[
          { label: "Admin", href: "/admin" },
          { label: "Transporters" },
        ]}
        actions={
          <button
            onClick={() => setShowCreate(true)}
            className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors duration-150"
            style={{ background: "var(--accent)", color: "#ffffff" }}
          >
            <Plus size={16} />
            Add Transporter
          </button>
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Transporter List */}
        <div className="lg:col-span-2">
          <DataTable
            columns={columns}
            data={transporters}
            loading={loading}
            emptyMessage="No transporters found"
            emptyIcon={Truck}
            onRowClick={selectTransporter}
          />
        </div>

        {/* Branch Panel */}
        <div>
          <Card>
            <CardHeader>
              <CardTitle>
                {selectedTransporter ? `${selectedTransporter.name} - Branches` : "Select a transporter"}
              </CardTitle>
            </CardHeader>
            <CardContent>
              {!selectedTransporter ? (
                <EmptyState icon={MapPin} title="No transporter selected" description="Click a transporter to view branches." />
              ) : loadingBranches ? (
                <div className="space-y-2">
                  {Array.from({ length: 3 }).map((_, i) => (
                    <div key={i} className="h-10 rounded animate-pulse" style={{ background: "var(--bg-elevated)" }} />
                  ))}
                </div>
              ) : (
                <div className="space-y-2">
                  {branches.length === 0 ? (
                    <p className="text-xs text-center py-4" style={{ color: "var(--text-muted)" }}>
                      No branches
                    </p>
                  ) : (
                    branches.map((b) => (
                      <div
                        key={b.id}
                        className="rounded-lg border px-3 py-2"
                        style={{ borderColor: "var(--border-primary)" }}
                      >
                        <div className="flex items-center justify-between">
                          <span className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                            {b.name}
                          </span>
                          <Badge variant={b.is_active ? "success" : "default"}>
                            {b.is_active ? "Active" : "Inactive"}
                          </Badge>
                        </div>
                        {(b.city || b.phone) && (
                          <div className="flex items-center gap-3 mt-1">
                            {b.city && (
                              <span className="flex items-center gap-1 text-xs" style={{ color: "var(--text-muted)" }}>
                                <MapPin size={10} /> {b.city}
                              </span>
                            )}
                            {b.phone && (
                              <span className="flex items-center gap-1 text-xs" style={{ color: "var(--text-muted)" }}>
                                <Phone size={10} /> {b.phone}
                              </span>
                            )}
                          </div>
                        )}
                      </div>
                    ))
                  )}
                  <button
                    onClick={() => setShowBranchCreate(true)}
                    className="w-full rounded-lg border border-dashed px-3 py-2 text-xs font-medium transition-colors duration-150"
                    style={{ borderColor: "var(--border-primary)", color: "var(--text-muted)" }}
                  >
                    <Plus size={12} className="inline mr-1" />
                    Add Branch
                  </button>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>

      {/* Create Transporter Modal */}
      <Modal open={showCreate} onClose={() => setShowCreate(false)} title="Add Transporter" size="lg">
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>Name</label>
              <input type="text" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="w-full rounded-lg border px-3 py-2 text-sm outline-none" style={inputStyle} required />
            </div>
            <div>
              <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>Contact Person</label>
              <input type="text" value={form.contact_person} onChange={(e) => setForm({ ...form, contact_person: e.target.value })} className="w-full rounded-lg border px-3 py-2 text-sm outline-none" style={inputStyle} />
            </div>
            <div>
              <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>Phone</label>
              <input type="text" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} className="w-full rounded-lg border px-3 py-2 text-sm outline-none" style={inputStyle} />
            </div>
            <div>
              <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>Email</label>
              <input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} className="w-full rounded-lg border px-3 py-2 text-sm outline-none" style={inputStyle} />
            </div>
            <div>
              <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>City</label>
              <input type="text" value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })} className="w-full rounded-lg border px-3 py-2 text-sm outline-none" style={inputStyle} />
            </div>
            <div>
              <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>GST Number</label>
              <input type="text" value={form.gst_number} onChange={(e) => setForm({ ...form, gst_number: e.target.value })} className="w-full rounded-lg border px-3 py-2 text-sm outline-none" style={inputStyle} />
            </div>
          </div>
        </div>
        <div className="flex justify-end gap-2 mt-4">
          <button onClick={() => setShowCreate(false)} className="rounded-lg border px-3 py-1.5 text-sm" style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}>Cancel</button>
          <button onClick={handleCreate} disabled={saving} className="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium disabled:opacity-50" style={{ background: "var(--accent)", color: "#ffffff" }}>
            {saving && <Loader2 size={14} className="animate-spin" />}
            {saving ? "Saving..." : "Create"}
          </button>
        </div>
      </Modal>

      {/* Create Branch Modal */}
      <Modal open={showBranchCreate} onClose={() => setShowBranchCreate(false)} title="Add Branch">
        <div className="space-y-4">
          <div>
            <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>Branch Name</label>
            <input type="text" value={branchForm.name} onChange={(e) => setBranchForm({ ...branchForm, name: e.target.value })} className="w-full rounded-lg border px-3 py-2 text-sm outline-none" style={inputStyle} required />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>City</label>
              <input type="text" value={branchForm.city} onChange={(e) => setBranchForm({ ...branchForm, city: e.target.value })} className="w-full rounded-lg border px-3 py-2 text-sm outline-none" style={inputStyle} />
            </div>
            <div>
              <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>Phone</label>
              <input type="text" value={branchForm.phone} onChange={(e) => setBranchForm({ ...branchForm, phone: e.target.value })} className="w-full rounded-lg border px-3 py-2 text-sm outline-none" style={inputStyle} />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>Address</label>
            <textarea value={branchForm.address} onChange={(e) => setBranchForm({ ...branchForm, address: e.target.value })} rows={2} className="w-full rounded-lg border px-3 py-2 text-sm outline-none resize-none" style={inputStyle} />
          </div>
        </div>
        <div className="flex justify-end gap-2 mt-4">
          <button onClick={() => setShowBranchCreate(false)} className="rounded-lg border px-3 py-1.5 text-sm" style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}>Cancel</button>
          <button onClick={handleCreateBranch} disabled={saving} className="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium disabled:opacity-50" style={{ background: "var(--accent)", color: "#ffffff" }}>
            {saving && <Loader2 size={14} className="animate-spin" />}
            {saving ? "Saving..." : "Add Branch"}
          </button>
        </div>
      </Modal>
    </div>
  );
}
