"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Loader2, Check } from "lucide-react";

interface Permission {
  id: string;
  module: string;
  action: string;
  scope: string | null;
  description: string | null;
}

const ACTIONS = ["view", "create", "edit", "delete", "approve", "export"];

// Friendly label for the scope badge. null/undefined = "All" (admin tier).
function scopeLabel(scope: string | null | undefined): string {
  if (!scope) return "All";
  return scope.toUpperCase();
}

export default function NewRolePage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [permissions, setPermissions] = useState<Permission[]>([]);

  const [form, setForm] = useState({
    name: "",
    description: "",
    permission_ids: [] as string[],
  });

  useEffect(() => {
    api.get("/api/admin/permissions").then(async (r) => {
      if (r.ok) setPermissions(await r.json());
    });
  }, []);

  // Group permissions by (module, action). Each cell may host multiple
  // permissions if the action has scoped variants (e.g. market/view has
  // {scope=null, scope=hpc, scope=pharma, scope=ff}).
  const modules = Array.from(new Set(permissions.map((p) => p.module))).sort();
  const permMatrix = modules.map((mod) => ({
    module: mod,
    actions: ACTIONS.map((action) => {
      const cellPerms = permissions
        .filter((p) => p.module === mod && p.action === action)
        // null scope (admin tier) first; rest alphabetical
        .sort((a, b) => {
          if (a.scope === null && b.scope !== null) return -1;
          if (b.scope === null && a.scope !== null) return 1;
          return (a.scope || "").localeCompare(b.scope || "");
        });
      return { action, permissions: cellPerms };
    }),
  }));

  const togglePermission = (permId: string) => {
    setForm((prev) => ({
      ...prev,
      permission_ids: prev.permission_ids.includes(permId)
        ? prev.permission_ids.filter((id) => id !== permId)
        : [...prev.permission_ids, permId],
    }));
  };

  const toggleModule = (mod: string) => {
    const modPerms = permissions.filter((p) => p.module === mod).map((p) => p.id);
    const allSelected = modPerms.every((id) => form.permission_ids.includes(id));
    if (allSelected) {
      setForm((prev) => ({
        ...prev,
        permission_ids: prev.permission_ids.filter((id) => !modPerms.includes(id)),
      }));
    } else {
      setForm((prev) => ({
        ...prev,
        permission_ids: Array.from(new Set([...prev.permission_ids, ...modPerms])),
      }));
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const resp = await api.post("/api/admin/roles", {
        name: form.name,
        description: form.description || null,
        permission_ids: form.permission_ids,
      });
      if (resp.ok) {
        showToast("Role created successfully", "success");
        router.push("/admin/roles");
      } else {
        const err = await resp.json().catch(() => null);
        showToast(err?.detail || "Failed to create role", "error");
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
        title="Create Role"
        subtitle="Define a new role with specific permissions"
        breadcrumbs={[
          { label: "Admin", href: "/admin" },
          { label: "Roles", href: "/admin/roles" },
          { label: "New" },
        ]}
      />

      <form onSubmit={handleSubmit}>
        <Card className="mb-4">
          <CardContent className="p-6 space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
                  Role Name
                </label>
                <input
                  type="text"
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  placeholder="e.g. Sales Manager"
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                  style={inputStyle}
                  required
                />
              </div>
              <div>
                <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
                  Description
                </label>
                <input
                  type="text"
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                  placeholder="Brief description of this role"
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                  style={inputStyle}
                />
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Permission Matrix */}
        <Card>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr
                    className="border-b"
                    style={{ borderColor: "var(--border-primary)" }}
                  >
                    <th
                      className="text-left px-4 py-3 text-xs font-medium uppercase tracking-wider"
                      style={{ color: "var(--text-muted)" }}
                    >
                      Module
                    </th>
                    {ACTIONS.map((a) => (
                      <th
                        key={a}
                        className="text-center px-3 py-3 text-xs font-medium uppercase tracking-wider"
                        style={{ color: "var(--text-muted)" }}
                      >
                        {a}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {permMatrix.map((row) => {
                    const modPerms = permissions.filter((p) => p.module === row.module);
                    const allSelected = modPerms.length > 0 && modPerms.every((p) => form.permission_ids.includes(p.id));

                    return (
                      <tr
                        key={row.module}
                        className="border-b"
                        style={{ borderColor: "var(--border-subtle)" }}
                      >
                        <td className="px-4 py-3">
                          <button
                            type="button"
                            onClick={() => toggleModule(row.module)}
                            className="text-sm font-medium capitalize"
                            style={{ color: allSelected ? "var(--accent)" : "var(--text-primary)" }}
                          >
                            {row.module}
                          </button>
                        </td>
                        {row.actions.map((cell) => (
                          <td key={cell.action} className="text-center px-3 py-3">
                            {cell.permissions.length === 0 ? (
                              <span style={{ color: "var(--text-faint)" }}>-</span>
                            ) : (
                              <div className="flex items-center gap-1.5 justify-center flex-wrap">
                                {cell.permissions.map((perm) => {
                                  const selected = form.permission_ids.includes(perm.id);
                                  return (
                                    <button
                                      key={perm.id}
                                      type="button"
                                      onClick={() => togglePermission(perm.id)}
                                      title={`${row.module} · ${cell.action} · scope=${perm.scope ?? "all"}`}
                                      className="inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[10px] font-medium transition-colors duration-150"
                                      style={{
                                        borderColor: selected ? "var(--accent)" : "var(--border-primary)",
                                        background: selected ? "var(--accent)" : "transparent",
                                        color: selected ? "#ffffff" : "var(--text-secondary)",
                                      }}
                                    >
                                      {selected && <Check size={10} />}
                                      {scopeLabel(perm.scope)}
                                    </button>
                                  );
                                })}
                              </div>
                            )}
                          </td>
                        ))}
                      </tr>
                    );
                  })}
                  {permMatrix.length === 0 && (
                    <tr>
                      <td
                        colSpan={ACTIONS.length + 1}
                        className="text-center py-8 text-sm"
                        style={{ color: "var(--text-muted)" }}
                      >
                        No permissions found. Ensure permissions are seeded in the database.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>

        <div className="flex items-center justify-between mt-4">
          <p className="text-xs" style={{ color: "var(--text-muted)" }}>
            {form.permission_ids.length} permission{form.permission_ids.length !== 1 ? "s" : ""} selected
          </p>
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => router.push("/admin/roles")}
              className="rounded-lg border px-4 py-2 text-sm font-medium"
              style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-50"
              style={{ background: "var(--accent)", color: "#ffffff" }}
            >
              {saving && <Loader2 size={14} className="animate-spin" />}
              {saving ? "Creating..." : "Create Role"}
            </button>
          </div>
        </div>
      </form>
    </div>
  );
}
