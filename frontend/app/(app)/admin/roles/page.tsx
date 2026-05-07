"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Shield, Plus } from "lucide-react";
import Link from "next/link";

interface RoleRow {
  id: string;
  name: string;
  description: string | null;
  permission_count: number;
  user_count: number;
  created_at: string;
}

export default function RolesPage() {
  const [roles, setRoles] = useState<RoleRow[]>([]);
  const [loading, setLoading] = useState(true);
  const router = useRouter();

  useEffect(() => {
    api
      .get("/api/admin/roles")
      .then(async (resp) => {
        if (resp.ok) setRoles(unwrapList<RoleRow>(await resp.json()));
      })
      .finally(() => setLoading(false));
  }, []);

  const columns: Column[] = [
    {
      key: "name",
      label: "Role Name",
      sortable: true,
      render: (row: RoleRow) => (
        <div className="flex items-center gap-2">
          <Shield size={14} style={{ color: "var(--accent)" }} />
          <span className="font-medium" style={{ color: "var(--text-primary)" }}>
            {row.name}
          </span>
        </div>
      ),
    },
    {
      key: "description",
      label: "Description",
      render: (row: RoleRow) => (
        <span style={{ color: "var(--text-muted)" }}>
          {row.description || "No description"}
        </span>
      ),
    },
    {
      key: "permission_count",
      label: "Permissions",
      sortable: true,
      render: (row: RoleRow) => (
        <Badge variant="info">{row.permission_count} permissions</Badge>
      ),
    },
    {
      key: "user_count",
      label: "Users",
      sortable: true,
      render: (row: RoleRow) => (
        <span style={{ color: "var(--text-secondary)" }}>{row.user_count}</span>
      ),
    },
    {
      key: "created_at",
      label: "Created",
      render: (row: RoleRow) => (
        <span className="text-xs" style={{ color: "var(--text-muted)" }}>
          {new Date(row.created_at).toLocaleDateString()}
        </span>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Roles"
        subtitle="Manage roles and their permission assignments"
        breadcrumbs={[
          { label: "Admin", href: "/admin" },
          { label: "Roles" },
        ]}
        actions={
          <Link
            href="/admin/roles/new"
            className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors duration-150"
            style={{ background: "var(--accent)", color: "#ffffff" }}
          >
            <Plus size={16} />
            Create Role
          </Link>
        }
      />
      <DataTable
        columns={columns}
        data={roles}
        loading={loading}
        emptyMessage="No roles defined"
        emptyIcon={Shield}
      />
    </div>
  );
}
