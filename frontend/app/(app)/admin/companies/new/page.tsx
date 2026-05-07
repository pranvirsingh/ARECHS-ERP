"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { OrgNode } from "@/lib/types";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Loader2 } from "lucide-react";

const NODE_TYPES = ["group", "company", "region", "bu", "department", "plant"];

export default function NewOrgNodePage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [existingNodes, setExistingNodes] = useState<OrgNode[]>([]);

  const [form, setForm] = useState({
    name: "",
    code: "",
    node_type: "company",
    parent_id: "",
    sort_order: 0,
    is_active: true,
  });

  useEffect(() => {
    api.get("/api/admin/org-nodes").then(async (r) => {
      if (r.ok) setExistingNodes(await r.json());
    });
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const resp = await api.post("/api/admin/org-nodes", {
        ...form,
        code: form.code || null,
        parent_id: form.parent_id || null,
      });
      if (resp.ok) {
        showToast("Organization node created", "success");
        router.push("/admin/companies");
      } else {
        const err = await resp.json().catch(() => null);
        showToast(err?.detail || "Failed to create node", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setSaving(false);
    }
  };

  const inputStyle: React.CSSProperties = {
    background: "var(--bg-input)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  return (
    <div>
      <PageHeader
        title="Add Company / Business Unit"
        subtitle="Add a new company, business unit, division, or plant"
        breadcrumbs={[
          { label: "Admin", href: "/admin" },
          { label: "Companies & Structure", href: "/admin/companies" },
          { label: "New" },
        ]}
      />

      <form onSubmit={handleSubmit}>
        <Card>
          <CardContent className="p-6 space-y-5">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
                  Node Name
                </label>
                <input
                  type="text"
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                  style={inputStyle}
                  required
                />
              </div>
              <div>
                <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
                  Code (optional)
                </label>
                <input
                  type="text"
                  value={form.code}
                  onChange={(e) => setForm({ ...form, code: e.target.value })}
                  placeholder="e.g. RMCPL, SCPL"
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                  style={inputStyle}
                />
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
                  Node Type
                </label>
                <select
                  value={form.node_type}
                  onChange={(e) => setForm({ ...form, node_type: e.target.value })}
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                  style={inputStyle}
                >
                  {NODE_TYPES.map((t) => (
                    <option key={t} value={t}>
                      {t.charAt(0).toUpperCase() + t.slice(1)}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
                  Parent Node
                </label>
                <select
                  value={form.parent_id}
                  onChange={(e) => setForm({ ...form, parent_id: e.target.value })}
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                  style={inputStyle}
                >
                  <option value="">None (root node)</option>
                  {existingNodes.map((n) => (
                    <option key={n.id} value={n.id}>
                      {n.name} ({n.node_type})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
                  Sort Order
                </label>
                <input
                  type="number"
                  value={form.sort_order}
                  onChange={(e) => setForm({ ...form, sort_order: parseInt(e.target.value) || 0 })}
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                  style={inputStyle}
                />
              </div>
            </div>

            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => setForm({ ...form, is_active: !form.is_active })}
                className="w-10 h-5 rounded-full relative transition-colors duration-150"
                style={{ background: form.is_active ? "var(--success)" : "var(--bg-elevated)" }}
              >
                <span
                  className="absolute top-0.5 w-4 h-4 rounded-full transition-transform duration-150"
                  style={{
                    background: "var(--text-primary)",
                    left: form.is_active ? "22px" : "2px",
                  }}
                />
              </button>
              <span className="text-sm" style={{ color: "var(--text-secondary)" }}>Active</span>
            </div>
          </CardContent>
        </Card>

        <div className="flex items-center gap-3 mt-4">
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-50"
            style={{ background: "var(--accent)", color: "#ffffff" }}
          >
            {saving && <Loader2 size={14} className="animate-spin" />}
            {saving ? "Creating..." : "Create Node"}
          </button>
          <button
            type="button"
            onClick={() => router.push("/admin/org-tree")}
            className="rounded-lg border px-4 py-2 text-sm font-medium"
            style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
          >
            Cancel
          </button>
        </div>
      </form>
    </div>
  );
}
