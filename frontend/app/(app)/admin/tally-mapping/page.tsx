"use client";

import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Database, RefreshCw } from "lucide-react";

interface TallyMapping {
  id: string;
  org_node_id: string;
  org_node_name: string;
  tally_company_name: string;
  tally_company_guid: string | null;
  is_active: boolean;
  last_synced_at: string | null;
}

export default function TallyMappingPage() {
  const [mappings, setMappings] = useState<TallyMapping[]>([]);
  const [loading, setLoading] = useState(true);

  const loadMappings = () => {
    setLoading(true);
    api
      .get("/api/admin/tally-mappings")
      .then(async (resp) => {
        if (resp.ok) setMappings(unwrapList<TallyMapping>(await resp.json()));
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadMappings();
  }, []);

  const columns: Column[] = [
    {
      key: "org_node_name",
      label: "ARECHS Company",
      sortable: true,
      render: (row: TallyMapping) => (
        <span className="font-medium" style={{ color: "var(--text-primary)" }}>
          {row.org_node_name}
        </span>
      ),
    },
    {
      key: "tally_company_name",
      label: "Tally Company",
      sortable: true,
    },
    {
      key: "tally_company_guid",
      label: "GUID",
      render: (row: TallyMapping) => (
        <span className="font-mono text-xs" style={{ color: "var(--text-faint)" }}>
          {row.tally_company_guid || "N/A"}
        </span>
      ),
    },
    {
      key: "is_active",
      label: "Status",
      render: (row: TallyMapping) => (
        <Badge variant={row.is_active ? "success" : "default"}>
          {row.is_active ? "Active" : "Inactive"}
        </Badge>
      ),
    },
    {
      key: "last_synced_at",
      label: "Last Synced",
      render: (row: TallyMapping) => (
        <span className="text-xs" style={{ color: "var(--text-muted)" }}>
          {row.last_synced_at
            ? new Date(row.last_synced_at).toLocaleString()
            : "Never"}
        </span>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Tally Company Mapping"
        subtitle="Map ARECHS companies to Tally instances"
        breadcrumbs={[
          { label: "Admin", href: "/admin" },
          { label: "Tally Mapping" },
        ]}
        actions={
          <button
            onClick={loadMappings}
            className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-sm font-medium transition-colors duration-150"
            style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
          >
            <RefreshCw size={14} />
            Refresh
          </button>
        }
      />
      <DataTable
        columns={columns}
        data={mappings}
        loading={loading}
        emptyMessage="No Tally mappings configured"
        emptyIcon={Database}
      />
    </div>
  );
}
