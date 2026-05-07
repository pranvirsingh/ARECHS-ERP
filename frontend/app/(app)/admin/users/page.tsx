"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Users, Plus, Shield } from "lucide-react";
import Link from "next/link";

interface UserRow {
  id: string;
  email: string;
  full_name: string;
  org_node_id: string | null;
  is_active: boolean;
  is_superadmin: boolean;
  role_count?: number;
}

export default function UsersPage() {
  const [users, setUsers] = useState<UserRow[]>([]);
  const [loading, setLoading] = useState(true);
  const router = useRouter();

  useEffect(() => {
    api
      .get("/api/admin/users")
      .then(async (resp) => {
        if (resp.ok) setUsers(unwrapList<UserRow>(await resp.json()));
      })
      .finally(() => setLoading(false));
  }, []);

  const columns: Column[] = [
    {
      key: "full_name",
      label: "Name",
      sortable: true,
      render: (row: UserRow) => (
        <span className="font-medium" style={{ color: "var(--text-primary)" }}>
          {row.full_name}
        </span>
      ),
    },
    { key: "email", label: "Email", sortable: true },
    {
      key: "is_superadmin",
      label: "Role",
      render: (row: UserRow) =>
        row.is_superadmin ? (
          <Badge variant="warning">
            <Shield size={10} className="mr-1" />
            Super Admin
          </Badge>
        ) : (
          <span style={{ color: "var(--text-muted)" }}>User</span>
        ),
    },
    {
      key: "is_active",
      label: "Status",
      render: (row: UserRow) => (
        <Badge variant={row.is_active ? "success" : "default"}>
          {row.is_active ? "Active" : "Inactive"}
        </Badge>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Users"
        subtitle="Manage user accounts, roles, and access"
        breadcrumbs={[
          { label: "Admin", href: "/admin" },
          { label: "Users" },
        ]}
        actions={
          <Link
            href="/admin/users/new"
            className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors duration-150"
            style={{ background: "var(--accent)", color: "#ffffff" }}
          >
            <Plus size={16} />
            Add User
          </Link>
        }
      />
      <DataTable
        columns={columns}
        data={users}
        loading={loading}
        emptyMessage="No users found"
        emptyIcon={Users}
        onRowClick={(row) => router.push(`/admin/users/${row.id}`)}
      />
    </div>
  );
}
