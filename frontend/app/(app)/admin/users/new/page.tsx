"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Loader2 } from "lucide-react";

interface OrgOption {
  id: string;
  name: string;
  node_type: string;
}

interface RoleOption {
  id: string;
  name: string;
}

export default function NewUserPage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [orgNodes, setOrgNodes] = useState<OrgOption[]>([]);
  const [roles, setRoles] = useState<RoleOption[]>([]);

  const [form, setForm] = useState({
    email: "",
    full_name: "",
    password: "",
    org_node_id: "",
    is_superadmin: false,
    role_ids: [] as string[],
  });

  useEffect(() => {
    api.get("/api/admin/org-nodes").then(async (r) => {
      if (r.ok) setOrgNodes(await r.json());
    });
    api.get("/api/admin/roles").then(async (r) => {
      if (r.ok) setRoles(await r.json());
    });
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const resp = await api.post("/api/admin/users", {
        ...form,
        org_node_id: form.org_node_id || null,
      });
      if (resp.ok) {
        showToast("User created successfully", "success");
        router.push("/admin/users");
      } else {
        const err = await resp.json().catch(() => null);
        showToast(err?.detail || "Failed to create user", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setSaving(false);
    }
  };

  const toggleRole = (roleId: string) => {
    setForm((prev) => ({
      ...prev,
      role_ids: prev.role_ids.includes(roleId)
        ? prev.role_ids.filter((id) => id !== roleId)
        : [...prev.role_ids, roleId],
    }));
  };

  const inputStyle: React.CSSProperties = {
    background: "var(--bg-input)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  return (
    <div>
      <PageHeader
        title="Create User"
        subtitle="Add a new user to the system"
        breadcrumbs={[
          { label: "Admin", href: "/admin" },
          { label: "Users", href: "/admin/users" },
          { label: "New" },
        ]}
      />

      <form onSubmit={handleSubmit}>
        <Card>
          <CardContent className="p-6 space-y-5">
            {/* Name + Email */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label
                  className="block text-xs font-medium uppercase tracking-wider mb-1.5"
                  style={{ color: "var(--text-muted)" }}
                >
                  Full Name
                </label>
                <input
                  type="text"
                  value={form.full_name}
                  onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none focus:ring-2"
                  style={inputStyle}
                  required
                />
              </div>
              <div>
                <label
                  className="block text-xs font-medium uppercase tracking-wider mb-1.5"
                  style={{ color: "var(--text-muted)" }}
                >
                  Email
                </label>
                <input
                  type="email"
                  value={form.email}
                  onChange={(e) => setForm({ ...form, email: e.target.value })}
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none focus:ring-2"
                  style={inputStyle}
                  required
                />
              </div>
            </div>

            {/* Password + Org */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label
                  className="block text-xs font-medium uppercase tracking-wider mb-1.5"
                  style={{ color: "var(--text-muted)" }}
                >
                  Password
                </label>
                <input
                  type="password"
                  value={form.password}
                  onChange={(e) => setForm({ ...form, password: e.target.value })}
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none focus:ring-2"
                  style={inputStyle}
                  required
                  minLength={8}
                />
              </div>
              <div>
                <label
                  className="block text-xs font-medium uppercase tracking-wider mb-1.5"
                  style={{ color: "var(--text-muted)" }}
                >
                  Primary Organization
                </label>
                <select
                  value={form.org_node_id}
                  onChange={(e) => setForm({ ...form, org_node_id: e.target.value })}
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none focus:ring-2"
                  style={inputStyle}
                >
                  <option value="">Select organization...</option>
                  {orgNodes.map((o) => (
                    <option key={o.id} value={o.id}>
                      {o.name} ({o.node_type})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Super Admin Toggle */}
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => setForm({ ...form, is_superadmin: !form.is_superadmin })}
                className="w-10 h-5 rounded-full relative transition-colors duration-150"
                style={{
                  background: form.is_superadmin ? "var(--accent)" : "var(--bg-elevated)",
                }}
              >
                <span
                  className="absolute top-0.5 w-4 h-4 rounded-full transition-transform duration-150"
                  style={{
                    background: "var(--text-primary)",
                    left: form.is_superadmin ? "22px" : "2px",
                  }}
                />
              </button>
              <span className="text-sm" style={{ color: "var(--text-secondary)" }}>
                Super Admin privileges
              </span>
            </div>

            {/* Roles */}
            {roles.length > 0 && (
              <div>
                <label
                  className="block text-xs font-medium uppercase tracking-wider mb-2"
                  style={{ color: "var(--text-muted)" }}
                >
                  Assign Roles
                </label>
                <div className="flex flex-wrap gap-2">
                  {roles.map((role) => (
                    <button
                      key={role.id}
                      type="button"
                      onClick={() => toggleRole(role.id)}
                      className="rounded-full px-3 py-1 text-xs font-medium border transition-colors duration-150"
                      style={{
                        background: form.role_ids.includes(role.id)
                          ? "var(--accent-muted)"
                          : "transparent",
                        borderColor: form.role_ids.includes(role.id)
                          ? "var(--accent)"
                          : "var(--border-primary)",
                        color: form.role_ids.includes(role.id)
                          ? "var(--accent)"
                          : "var(--text-secondary)",
                      }}
                    >
                      {role.name}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Actions */}
        <div className="flex items-center gap-3 mt-4">
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium transition-colors duration-150 disabled:opacity-50"
            style={{ background: "var(--accent)", color: "#ffffff" }}
          >
            {saving && <Loader2 size={14} className="animate-spin" />}
            {saving ? "Creating..." : "Create User"}
          </button>
          <button
            type="button"
            onClick={() => router.push("/admin/users")}
            className="rounded-lg border px-4 py-2 text-sm font-medium transition-colors duration-150"
            style={{
              borderColor: "var(--border-primary)",
              color: "var(--text-secondary)",
            }}
          >
            Cancel
          </button>
        </div>
      </form>
    </div>
  );
}
