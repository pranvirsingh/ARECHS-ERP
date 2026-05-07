"use client";

import { humanize } from "@/lib/utils";
import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { showToast } from "@/components/ui/toast";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { GitBranch, Plus, X, Save, Trash2, ArrowUpDown, User } from "lucide-react";
import Link from "next/link";

interface ApprovalStep {
  id: string;
  step_order: number;
  approver_type: string;
  approver_id: string | null;
  approver_name: string;
  can_skip: boolean;
}

interface ApprovalChain {
  id: string;
  entity_type: string;
  name: string;
  company_id: string;
  company_name: string;
  steps_count: number;
  steps: ApprovalStep[];
  is_active: boolean;
  created_at: string | null;
}

export default function ApprovalChainsPage() {
  const [chains, setChains] = useState<ApprovalChain[]>([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<ApprovalChain | null>(null);

  useEffect(() => {
    loadChains();
  }, []);

  async function loadChains() {
    setLoading(true);
    try {
      const resp = await api.get("/api/admin/approval-chains");
      if (resp.ok) setChains(unwrapList<ApprovalChain>(await resp.json()));
    } finally {
      setLoading(false);
    }
  }

  const columns: Column[] = [
    {
      key: "entity_type",
      label: "Entity Type",
      sortable: true,
      render: (row: ApprovalChain) => (
        <Badge variant="info">{humanize(row.entity_type)}</Badge>
      ),
    },
    {
      key: "name",
      label: "Name",
      sortable: true,
      render: (row: ApprovalChain) => (
        <span className="font-medium" style={{ color: "var(--text-primary)" }}>
          {row.name}
        </span>
      ),
    },
    {
      key: "company_name",
      label: "Company",
      sortable: true,
    },
    {
      key: "steps_count",
      label: "Steps",
      sortable: true,
      render: (row: ApprovalChain) => (
        <span style={{ color: "var(--text-secondary)" }}>
          {row.steps_count} step{row.steps_count !== 1 ? "s" : ""}
        </span>
      ),
    },
    {
      key: "is_active",
      label: "Status",
      render: (row: ApprovalChain) => (
        <Badge variant={row.is_active ? "success" : "default"}>
          {row.is_active ? "Active" : "Inactive"}
        </Badge>
      ),
    },
    {
      key: "created_at",
      label: "Created",
      render: (row: ApprovalChain) => (
        <span className="text-xs" style={{ color: "var(--text-muted)" }}>
          {row.created_at ? new Date(row.created_at).toLocaleDateString() : "\u2014"}
        </span>
      ),
    },
  ];

  return (
    <div className="flex gap-6">
      <div className={selected ? "flex-1" : "w-full"}>
        <PageHeader
          title="Approval Chains"
          subtitle="Configure multi-step approval workflows"
          breadcrumbs={[
            { label: "Admin", href: "/admin/users" },
            { label: "Delegation of Authority" },
          ]}
          actions={
            <Link
              href="/admin/approval-chains/new"
              className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors duration-150"
              style={{ background: "var(--accent)", color: "#ffffff" }}
            >
              <Plus size={16} />
              New Chain
            </Link>
          }
        />
        <DataTable
          columns={columns}
          data={chains}
          loading={loading}
          emptyMessage="No approval chains configured"
          emptyIcon={GitBranch}
          onRowClick={(row) => setSelected(row as unknown as ApprovalChain)}
        />
      </div>

      {selected && (
        <div className="w-96 shrink-0">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between pb-3">
              <CardTitle className="text-base">
                {selected.name}
              </CardTitle>
              <button
                onClick={() => setSelected(null)}
                className="p-1 rounded transition-colors"
                style={{ color: "var(--text-muted)" }}
              >
                <X size={16} />
              </button>
            </CardHeader>
            <CardContent className="space-y-4">
              <div>
                <p className="text-xs uppercase tracking-wide mb-1" style={{ color: "var(--text-faint)" }}>
                  Entity Type
                </p>
                <Badge variant="info">{humanize(selected.entity_type)}</Badge>
              </div>
              <div>
                <p className="text-xs uppercase tracking-wide mb-1" style={{ color: "var(--text-faint)" }}>
                  Company
                </p>
                <p className="text-sm" style={{ color: "var(--text-primary)" }}>
                  {selected.company_name || "\u2014"}
                </p>
              </div>
              <div>
                <p className="text-xs uppercase tracking-wide mb-2" style={{ color: "var(--text-faint)" }}>
                  Approval Steps ({selected.steps.length})
                </p>
                {selected.steps.length === 0 ? (
                  <p className="text-sm" style={{ color: "var(--text-muted)" }}>
                    No steps configured
                  </p>
                ) : (
                  <div className="space-y-2">
                    {selected.steps.map((step, i) => (
                      <div
                        key={step.id}
                        className="flex items-start gap-3 p-3 rounded-lg border"
                        style={{
                          borderColor: "var(--border-primary)",
                          background: "var(--bg-elevated)",
                        }}
                      >
                        <div
                          className="w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold shrink-0 mt-0.5"
                          style={{ background: "var(--accent)", color: "#fff" }}
                        >
                          {step.step_order}
                        </div>
                        <div className="flex-1 min-w-0">
                          <p className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                            {step.approver_type === "reporting_manager"
                              ? "Reporting Manager"
                              : step.approver_name || "Specific User"}
                          </p>
                          <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                            {step.approver_type === "reporting_manager"
                              ? "Auto-resolved from employee hierarchy"
                              : step.approver_name
                              ? `Assigned to ${step.approver_name}`
                              : "User not set"}
                          </p>
                          {step.can_skip && (
                            <Badge variant="warning" className="mt-1">Can skip</Badge>
                          )}
                        </div>
                        {i < selected.steps.length - 1 && (
                          <ArrowUpDown size={12} style={{ color: "var(--text-faint)" }} className="mt-1" />
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
              <div
                className="pt-3 border-t flex gap-2"
                style={{ borderColor: "var(--border-primary)" }}
              >
                <Link
                  href={`/admin/approval-chains/new?edit=${selected.id}`}
                  className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium border transition-colors"
                  style={{
                    borderColor: "var(--border-primary)",
                    color: "var(--text-primary)",
                    background: "var(--bg-card)",
                  }}
                >
                  <Save size={14} />
                  Edit Chain
                </Link>
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
