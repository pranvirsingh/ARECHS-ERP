"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { ClipboardList, Search, X } from "lucide-react";

interface AuditEntry {
  id: string;
  user_id: string;
  user_name: string;
  action: string;
  entity_type: string;
  entity_id: string | null;
  module: string | null;
  ip_address: string | null;
  details: string | null;
  created_at: string;
}

export default function AuditLogPage() {
  const [entries, setEntries] = useState<AuditEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const pageSize = 25;

  const [filters, setFilters] = useState({
    user: "",
    module: "",
    action: "",
  });

  const loadEntries = () => {
    setLoading(true);
    const params = new URLSearchParams();
    params.set("page", String(page));
    params.set("page_size", String(pageSize));
    if (filters.user) params.set("user", filters.user);
    if (filters.module) params.set("module", filters.module);
    if (filters.action) params.set("action", filters.action);

    api
      .get(`/api/admin/audit-logs?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) {
          const data = await resp.json();
          if (Array.isArray(data)) {
            setEntries(data);
            setTotal(data.length);
          } else {
            setEntries(data.items || []);
            setTotal(data.total || 0);
          }
        }
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadEntries();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page, filters]);

  const clearFilters = () => {
    setFilters({ user: "", module: "", action: "" });
    setPage(1);
  };

  const hasFilters = filters.user || filters.module || filters.action;

  const inputStyle: React.CSSProperties = {
    background: "var(--bg-input)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  const columns: Column[] = [
    {
      key: "created_at",
      label: "Time",
      render: (row: AuditEntry) => (
        <span className="text-xs whitespace-nowrap" style={{ color: "var(--text-muted)" }}>
          {new Date(row.created_at).toLocaleString()}
        </span>
      ),
    },
    {
      key: "user_name",
      label: "User",
      sortable: true,
      render: (row: AuditEntry) => (
        <span className="font-medium" style={{ color: "var(--text-primary)" }}>
          {row.user_name}
        </span>
      ),
    },
    {
      key: "action",
      label: "Action",
      render: (row: AuditEntry) => <Badge variant="default">{row.action}</Badge>,
    },
    {
      key: "entity_type",
      label: "Entity",
      render: (row: AuditEntry) => (
        <div>
          <span style={{ color: "var(--text-secondary)" }}>{row.entity_type}</span>
          {row.entity_id && (
            <span className="ml-1 font-mono text-xs" style={{ color: "var(--text-faint)" }}>
              #{row.entity_id.slice(0, 8)}
            </span>
          )}
        </div>
      ),
    },
    {
      key: "module",
      label: "Module",
      render: (row: AuditEntry) =>
        row.module ? (
          <Badge variant="info">{row.module}</Badge>
        ) : (
          <span style={{ color: "var(--text-faint)" }}>system</span>
        ),
    },
    {
      key: "ip_address",
      label: "IP",
      render: (row: AuditEntry) => (
        <span className="font-mono text-xs" style={{ color: "var(--text-faint)" }}>
          {row.ip_address || "-"}
        </span>
      ),
    },
    {
      key: "details",
      label: "Details",
      className: "max-w-xs truncate",
    },
  ];

  return (
    <div>
      <PageHeader
        title="Audit Log"
        subtitle="Track all user actions across the system"
        breadcrumbs={[
          { label: "Admin", href: "/admin" },
          { label: "Audit Log" },
        ]}
      />

      {/* Filters */}
      <Card className="mb-4">
        <CardContent className="p-4">
          <div className="flex items-center gap-3">
            <Search size={14} style={{ color: "var(--text-muted)" }} />
            <input
              type="text"
              placeholder="Filter by user..."
              value={filters.user}
              onChange={(e) => { setFilters({ ...filters, user: e.target.value }); setPage(1); }}
              className="flex-1 rounded-lg border px-3 py-1.5 text-sm outline-none"
              style={inputStyle}
            />
            <input
              type="text"
              placeholder="Filter by module..."
              value={filters.module}
              onChange={(e) => { setFilters({ ...filters, module: e.target.value }); setPage(1); }}
              className="flex-1 rounded-lg border px-3 py-1.5 text-sm outline-none"
              style={inputStyle}
            />
            <input
              type="text"
              placeholder="Filter by action..."
              value={filters.action}
              onChange={(e) => { setFilters({ ...filters, action: e.target.value }); setPage(1); }}
              className="flex-1 rounded-lg border px-3 py-1.5 text-sm outline-none"
              style={inputStyle}
            />
            {hasFilters && (
              <button
                onClick={clearFilters}
                className="p-1.5 rounded-lg transition-colors duration-150"
                style={{ color: "var(--text-muted)" }}
              >
                <X size={14} />
              </button>
            )}
          </div>
        </CardContent>
      </Card>

      <DataTable
        columns={columns}
        data={entries}
        loading={loading}
        emptyMessage="No audit log entries"
        emptyIcon={ClipboardList}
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
