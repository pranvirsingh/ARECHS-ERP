"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { DataTable, Column } from "@/components/ui/data-table";
import { showToast } from "@/components/ui/toast";
import { Modal } from "@/components/ui/modal";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/loading";
import {
  User,
  Shield,
  Building2,
  Clock,
  Plus,
  Trash2,
  KeyRound,
} from "lucide-react";

interface UserDetail {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  is_superadmin: boolean;
  created_at: string;
  roles: { id: string; name: string }[];
  org_access: { org_node_id: string; org_node_name: string; is_default: boolean }[];
}

interface AuditEntry {
  id: string;
  action: string;
  entity_type: string;
  module: string | null;
  details: string | null;
  created_at: string;
}

interface RoleOption {
  id: string;
  name: string;
}

interface OrgOption {
  id: string;
  name: string;
  node_type: string;
}

export default function UserDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [user, setUser] = useState<UserDetail | null>(null);
  const [activity, setActivity] = useState<AuditEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState<"roles" | "org" | "activity">("roles");

  const [showRoleModal, setShowRoleModal] = useState(false);
  const [showOrgModal, setShowOrgModal] = useState(false);
  const [availableRoles, setAvailableRoles] = useState<RoleOption[]>([]);
  const [availableOrgs, setAvailableOrgs] = useState<OrgOption[]>([]);
  const [selectedRoleId, setSelectedRoleId] = useState("");
  const [selectedOrgId, setSelectedOrgId] = useState("");

  const loadUser = () => {
    api.get(`/api/admin/users/${id}`).then(async (r) => {
      if (r.ok) setUser(await r.json());
      setLoading(false);
    });
  };

  useEffect(() => {
    loadUser();
    api.get(`/api/admin/audit-logs?user_id=${id}&limit=50`).then(async (r) => {
      if (r.ok) setActivity(await r.json());
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  const openAddRole = async () => {
    const r = await api.get("/api/admin/roles");
    if (r.ok) setAvailableRoles(await r.json());
    setSelectedRoleId("");
    setShowRoleModal(true);
  };

  const openAddOrg = async () => {
    const r = await api.get("/api/admin/org-nodes");
    if (r.ok) setAvailableOrgs(await r.json());
    setSelectedOrgId("");
    setShowOrgModal(true);
  };

  const assignRole = async () => {
    if (!selectedRoleId) return;
    const resp = await api.post(`/api/admin/users/${id}/roles`, { role_id: selectedRoleId });
    if (resp.ok) {
      showToast("Role assigned", "success");
      setShowRoleModal(false);
      loadUser();
    } else {
      showToast("Failed to assign role", "error");
    }
  };

  const removeRole = async (roleId: string) => {
    const resp = await api.delete(`/api/admin/users/${id}/roles/${roleId}`);
    if (resp.ok) {
      showToast("Role removed", "success");
      loadUser();
    }
  };

  const grantOrg = async () => {
    if (!selectedOrgId) return;
    const resp = await api.post(`/api/admin/users/${id}/org-access`, { org_node_id: selectedOrgId });
    if (resp.ok) {
      showToast("Organization access granted", "success");
      setShowOrgModal(false);
      loadUser();
    } else {
      showToast("Failed to grant access", "error");
    }
  };

  const revokeOrg = async (orgNodeId: string) => {
    const resp = await api.delete(`/api/admin/users/${id}/org-access/${orgNodeId}`);
    if (resp.ok) {
      showToast("Organization access revoked", "success");
      loadUser();
    }
  };

  const tabs = [
    { key: "roles", label: "Roles", icon: Shield },
    { key: "org", label: "Org Access", icon: Building2 },
    { key: "activity", label: "Activity Log", icon: Clock },
  ] as const;

  const activityCols: Column[] = [
    {
      key: "created_at",
      label: "Time",
      render: (row: AuditEntry) => (
        <span className="text-xs" style={{ color: "var(--text-muted)" }}>
          {new Date(row.created_at).toLocaleString()}
        </span>
      ),
    },
    {
      key: "action",
      label: "Action",
      render: (row: AuditEntry) => <Badge variant="default">{row.action}</Badge>,
    },
    { key: "entity_type", label: "Entity" },
    {
      key: "module",
      label: "Module",
      render: (row: AuditEntry) =>
        row.module ? <Badge variant="info">{row.module}</Badge> : <span style={{ color: "var(--text-faint)" }}>system</span>,
    },
    { key: "details", label: "Details" },
  ];

  if (loading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-48" />
        <Skeleton className="h-32 w-full" />
      </div>
    );
  }

  if (!user) {
    return <EmptyState icon={User} title="User not found" />;
  }

  const inputStyle: React.CSSProperties = {
    background: "var(--bg-input)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  return (
    <div>
      <PageHeader
        title={user.full_name}
        subtitle={user.email}
        breadcrumbs={[
          { label: "Admin", href: "/admin" },
          { label: "Users", href: "/admin/users" },
          { label: user.full_name },
        ]}
        actions={
          <div className="flex items-center gap-2">
            <Badge variant={user.is_active ? "success" : "error"}>
              {user.is_active ? "Active" : "Inactive"}
            </Badge>
            {user.is_superadmin && (
              <Badge variant="warning">
                <Shield size={10} className="mr-1" />
                Super Admin
              </Badge>
            )}
          </div>
        }
      />

      {/* User Info Card */}
      <Card className="mb-6">
        <CardContent className="p-5">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
            <div>
              <p className="text-xs uppercase tracking-wider mb-1" style={{ color: "var(--text-muted)" }}>
                User ID
              </p>
              <p className="font-mono text-xs" style={{ color: "var(--text-secondary)" }}>
                {user.id.slice(0, 12)}...
              </p>
            </div>
            <div>
              <p className="text-xs uppercase tracking-wider mb-1" style={{ color: "var(--text-muted)" }}>
                Roles
              </p>
              <p style={{ color: "var(--text-primary)" }}>{user.roles.length}</p>
            </div>
            <div>
              <p className="text-xs uppercase tracking-wider mb-1" style={{ color: "var(--text-muted)" }}>
                Org Access
              </p>
              <p style={{ color: "var(--text-primary)" }}>{user.org_access.length} companies</p>
            </div>
            <div>
              <p className="text-xs uppercase tracking-wider mb-1" style={{ color: "var(--text-muted)" }}>
                Created
              </p>
              <p style={{ color: "var(--text-secondary)" }}>
                {new Date(user.created_at).toLocaleDateString()}
              </p>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Tabs */}
      <div
        className="flex gap-0 border-b mb-4"
        style={{ borderColor: "var(--border-primary)" }}
      >
        {tabs.map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className="flex items-center gap-1.5 px-4 py-2.5 text-sm font-medium transition-colors duration-150 border-b-2"
            style={{
              borderColor: tab === t.key ? "var(--accent)" : "transparent",
              color: tab === t.key ? "var(--accent)" : "var(--text-muted)",
            }}
          >
            <t.icon size={14} />
            {t.label}
          </button>
        ))}
      </div>

      {/* Roles Tab */}
      {tab === "roles" && (
        <div>
          <div className="flex justify-end mb-3">
            <button
              onClick={openAddRole}
              className="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors duration-150"
              style={{ background: "var(--accent)", color: "#ffffff" }}
            >
              <Plus size={14} />
              Assign Role
            </button>
          </div>
          {user.roles.length === 0 ? (
            <EmptyState icon={KeyRound} title="No roles assigned" description="Assign roles to control what this user can access." />
          ) : (
            <div className="space-y-2">
              {user.roles.map((role) => (
                <div
                  key={role.id}
                  className="flex items-center justify-between rounded-lg border px-4 py-3"
                  style={{
                    background: "var(--bg-card)",
                    borderColor: "var(--border-primary)",
                  }}
                >
                  <div className="flex items-center gap-2">
                    <Shield size={14} style={{ color: "var(--accent)" }} />
                    <span className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                      {role.name}
                    </span>
                  </div>
                  <button
                    onClick={() => removeRole(role.id)}
                    className="p-1 rounded transition-colors duration-150"
                    style={{ color: "var(--text-muted)" }}
                    onMouseEnter={(e) => (e.currentTarget.style.color = "var(--error)")}
                    onMouseLeave={(e) => (e.currentTarget.style.color = "var(--text-muted)")}
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Org Access Tab */}
      {tab === "org" && (
        <div>
          <div className="flex justify-end mb-3">
            <button
              onClick={openAddOrg}
              className="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors duration-150"
              style={{ background: "var(--accent)", color: "#ffffff" }}
            >
              <Plus size={14} />
              Grant Access
            </button>
          </div>
          {user.org_access.length === 0 ? (
            <EmptyState icon={Building2} title="No organization access" description="Grant access to companies and business units." />
          ) : (
            <div className="space-y-2">
              {user.org_access.map((oa) => (
                <div
                  key={oa.org_node_id}
                  className="flex items-center justify-between rounded-lg border px-4 py-3"
                  style={{
                    background: "var(--bg-card)",
                    borderColor: "var(--border-primary)",
                  }}
                >
                  <div className="flex items-center gap-2">
                    <Building2 size={14} style={{ color: "var(--info)" }} />
                    <span className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                      {oa.org_node_name}
                    </span>
                    {oa.is_default && <Badge variant="info">Default</Badge>}
                  </div>
                  <button
                    onClick={() => revokeOrg(oa.org_node_id)}
                    className="p-1 rounded transition-colors duration-150"
                    style={{ color: "var(--text-muted)" }}
                    onMouseEnter={(e) => (e.currentTarget.style.color = "var(--error)")}
                    onMouseLeave={(e) => (e.currentTarget.style.color = "var(--text-muted)")}
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Activity Tab */}
      {tab === "activity" && (
        <DataTable
          columns={activityCols}
          data={activity}
          emptyMessage="No activity recorded"
          emptyIcon={Clock}
        />
      )}

      {/* Add Role Modal */}
      <Modal open={showRoleModal} onClose={() => setShowRoleModal(false)} title="Assign Role">
        <div className="space-y-4">
          <select
            value={selectedRoleId}
            onChange={(e) => setSelectedRoleId(e.target.value)}
            className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
            style={inputStyle}
          >
            <option value="">Select a role...</option>
            {availableRoles
              .filter((r) => !user.roles.some((ur) => ur.id === r.id))
              .map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
          </select>
        </div>
        <div className="flex justify-end gap-2 mt-4">
          <button
            onClick={() => setShowRoleModal(false)}
            className="rounded-lg border px-3 py-1.5 text-sm"
            style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
          >
            Cancel
          </button>
          <button
            onClick={assignRole}
            disabled={!selectedRoleId}
            className="rounded-lg px-3 py-1.5 text-sm font-medium disabled:opacity-50"
            style={{ background: "var(--accent)", color: "#ffffff" }}
          >
            Assign
          </button>
        </div>
      </Modal>

      {/* Add Org Modal */}
      <Modal open={showOrgModal} onClose={() => setShowOrgModal(false)} title="Grant Organization Access">
        <div className="space-y-4">
          <select
            value={selectedOrgId}
            onChange={(e) => setSelectedOrgId(e.target.value)}
            className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
            style={inputStyle}
          >
            <option value="">Select an organization...</option>
            {availableOrgs
              .filter((o) => !user.org_access.some((oa) => oa.org_node_id === o.id))
              .map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name} ({o.node_type})
                </option>
              ))}
          </select>
        </div>
        <div className="flex justify-end gap-2 mt-4">
          <button
            onClick={() => setShowOrgModal(false)}
            className="rounded-lg border px-3 py-1.5 text-sm"
            style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
          >
            Cancel
          </button>
          <button
            onClick={grantOrg}
            disabled={!selectedOrgId}
            className="rounded-lg px-3 py-1.5 text-sm font-medium disabled:opacity-50"
            style={{ background: "var(--accent)", color: "#ffffff" }}
          >
            Grant Access
          </button>
        </div>
      </Modal>
    </div>
  );
}
