"use client";

import { humanize } from "@/lib/utils";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, unwrapList } from "@/lib/api";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { ScopeToggle } from "@/components/ui/scope-toggle";
import { Users, Plus } from "lucide-react";
import Link from "next/link";

interface Employee {
  id: string;
  employee_code: string;
  full_name: string;
  designation: string | null;
  department: string | null;
  email: string | null;
  phone: string | null;
  employment_status: string;
  date_of_joining: string | null;
}

const STATUS_VARIANT: Record<string, "success" | "warning" | "error" | "default" | "info"> = {
  active: "success",
  probation: "warning",
  notice_period: "info",
  terminated: "error",
  resigned: "default",
};

export default function EmployeeListPage() {
  const router = useRouter();
  const { user } = useAuth();
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [scope, setScope] = useState("team");
  const [page, setPage] = useState(1);
  const pageSize = 25;

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams();
    if (search) params.set("search", search);
    if (statusFilter) params.set("status", statusFilter);
    params.set("scope", scope);
    params.set("page", String(page));
    params.set("page_size", String(pageSize));

    api
      .get(`/api/hr/employees?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) {
          const json = await resp.json();
          const items = unwrapList<Employee>(json);
          setEmployees(items);
          // bare list endpoint: estimate total from returned count
          const serverTotal = json?.total;
          if (typeof serverTotal === "number") {
            setTotal(serverTotal);
          } else {
            // If fewer items than page_size, we're on the last page
            setTotal(items.length < pageSize ? (page - 1) * pageSize + items.length : page * pageSize + 1);
          }
        }
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [search, statusFilter, scope, page]);

  const columns: Column[] = [
    { key: "employee_code", label: "Code", sortable: true, className: "font-mono text-xs" },
    {
      key: "full_name",
      label: "Name",
      sortable: true,
      render: (row: Employee) => (
        <Link
          href={`/hr/employees/${row.id}`}
          className="font-medium hover:underline"
          style={{ color: "var(--accent)" }}
        >
          {row.full_name}
        </Link>
      ),
    },
    { key: "designation", label: "Designation", sortable: true },
    { key: "department", label: "Department", sortable: true },
    { key: "email", label: "Email" },
    { key: "phone", label: "Phone" },
    {
      key: "employment_status",
      label: "Status",
      render: (row: Employee) => (
        <Badge variant={STATUS_VARIANT[row.employment_status] || "default"}>
          {humanize(row.employment_status)}
        </Badge>
      ),
    },
    {
      key: "date_of_joining",
      label: "Joined",
      sortable: true,
      render: (row: Employee) =>
        row.date_of_joining
          ? new Date(row.date_of_joining).toLocaleDateString()
          : null,
    },
  ];

  const paged = employees;

  return (
    <div>
      <PageHeader
        title="Employees"
        breadcrumbs={[
          { label: "HR", href: "/hr" },
          { label: "Employees" },
        ]}
        actions={
          <Link
            href="/hr/employees/new"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors duration-150"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Plus size={16} />
            Add Employee
          </Link>
        }
      />

      <div className="flex gap-3 mb-4 items-center">
        <ScopeToggle value={scope} onChange={(s) => { setScope(s); setPage(1); }} showAll={user?.is_superadmin} />
        <input
          type="text"
          placeholder="Search by name, code, department..."
          value={search}
          onChange={(e) => { setSearch(e.target.value); setPage(1); }}
          className="flex-1 px-3 py-2 rounded-lg border text-sm outline-none transition-colors duration-150"
          style={{
            background: "var(--bg-card)",
            borderColor: "var(--border-primary)",
            color: "var(--text-primary)",
          }}
        />
        <select
          value={statusFilter}
          onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
          className="px-3 py-2 rounded-lg border text-sm outline-none"
          style={{
            background: "var(--bg-card)",
            borderColor: "var(--border-primary)",
            color: "var(--text-primary)",
          }}
        >
          <option value="">All Statuses</option>
          <option value="active">Active</option>
          <option value="probation">Probation</option>
          <option value="notice_period">Notice Period</option>
          <option value="terminated">Terminated</option>
          <option value="resigned">Resigned</option>
        </select>
      </div>

      <DataTable
        columns={columns}
        data={paged}
        loading={loading}
        emptyMessage="No employees found"
        emptyIcon={Users}
        onRowClick={(row) => router.push(`/hr/employees/${row.id}`)}
        pagination={{
          page,
          pageSize,
          total,
          onPageChange: setPage,
        }}
      />
    </div>
  );
}
