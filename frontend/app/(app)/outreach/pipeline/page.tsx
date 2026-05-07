"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { KpiCard } from "@/components/ui/kpi-card";
import { StatusTimeline } from "@/components/ui/status-timeline";
import { Badge } from "@/components/ui/badge";
import { DataTable, Column } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/loading";
import { GitBranch, Globe, Users, Search, CheckCircle, Mail } from "lucide-react";

interface PipelineStats {
  total_conferences: number;
  total_exhibitors: number;
  total_leads_generated: number;
  total_enriched: number;
  total_verified: number;
  total_contacted: number;
}

interface PipelineEntry {
  id: string;
  conference_name: string;
  company_name: string;
  contact_name: string | null;
  contact_email: string | null;
  stage: string;
  enrichment_status: string;
  verification_status: string | null;
  campaign_name: string | null;
  updated_at: string;
}

const STAGE_VARIANT: Record<string, "default" | "success" | "warning" | "info" | "error"> = {
  exhibitor: "default",
  lead: "info",
  enriched: "warning",
  verified: "success",
  contacted: "success",
  bounced: "error",
};

export default function LeadSourcingPipelinePage() {
  const [stats, setStats] = useState<PipelineStats | null>(null);
  const [entries, setEntries] = useState<PipelineEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [stageFilter, setStageFilter] = useState("");
  const [page, setPage] = useState(1);
  const pageSize = 25;

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams();
    if (stageFilter) params.set("stage", stageFilter);
    Promise.all([
      api.get("/api/outreach/pipeline/stats"),
      api.get(`/api/outreach/pipeline/entries?${params.toString()}`),
    ]).then(async ([sResp, eResp]) => {
      if (sResp.ok) setStats(await sResp.json());
      if (eResp.ok) setEntries(await eResp.json());
    }).catch(() => {}).finally(() => setLoading(false));
  }, [stageFilter]);

  const pipelineSteps = [
    { label: "Conferences", status: "completed" as const },
    { label: "Exhibitors", status: "completed" as const },
    { label: "Leads", status: "completed" as const },
    { label: "Enrichment", status: "active" as const },
    { label: "Verification", status: "pending" as const },
    { label: "Contacted", status: "pending" as const },
  ];

  const columns: Column[] = [
    { key: "conference_name", label: "Conference", sortable: true },
    { key: "company_name", label: "Company", sortable: true, render: (row: PipelineEntry) => <span className="font-medium" style={{ color: "var(--text-primary)" }}>{row.company_name}</span> },
    { key: "contact_name", label: "Contact" },
    { key: "contact_email", label: "Email" },
    { key: "stage", label: "Stage", sortable: true, render: (row: PipelineEntry) => <Badge variant={STAGE_VARIANT[row.stage] || "default"}>{row.stage}</Badge> },
    { key: "enrichment_status", label: "Enrichment", render: (row: PipelineEntry) => <Badge variant={row.enrichment_status === "done" ? "success" : "default"}>{row.enrichment_status}</Badge> },
    { key: "verification_status", label: "Verified", render: (row: PipelineEntry) => row.verification_status ? <Badge variant={row.verification_status === "valid" ? "success" : "error"}>{row.verification_status}</Badge> : null },
    { key: "campaign_name", label: "Campaign" },
    { key: "updated_at", label: "Updated", render: (row: PipelineEntry) => new Date(row.updated_at).toLocaleDateString() },
  ];

  const stages = ["", "exhibitor", "lead", "enriched", "verified", "contacted", "bounced"];
  const paged = entries.slice((page - 1) * pageSize, page * pageSize);

  if (loading && !stats) return <div><Skeleton className="h-8 w-64 mb-6" /><Skeleton className="h-16 w-full mb-6" /><div className="grid grid-cols-6 gap-4 mb-6">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-20" />)}</div><Skeleton className="h-60" /></div>;

  return (
    <div>
      <PageHeader
        title="Lead Sourcing Pipeline"
        subtitle="Conferences to exhibitors to leads to enrichment to verification"
        breadcrumbs={[{ label: "Outreach", href: "/outreach" }, { label: "Pipeline" }]}
      />

      {/* Pipeline Flow Visual */}
      <Card className="mb-6">
        <CardContent className="py-6">
          <StatusTimeline steps={pipelineSteps} />
        </CardContent>
      </Card>

      {/* KPIs */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4 mb-6">
        <KpiCard title="Conferences" value={stats?.total_conferences ?? 0} icon={Globe} />
        <KpiCard title="Exhibitors" value={stats?.total_exhibitors ?? 0} icon={Users} />
        <KpiCard title="Leads" value={stats?.total_leads_generated ?? 0} icon={Search} />
        <KpiCard title="Enriched" value={stats?.total_enriched ?? 0} icon={Search} />
        <KpiCard title="Verified" value={stats?.total_verified ?? 0} icon={CheckCircle} />
        <KpiCard title="Contacted" value={stats?.total_contacted ?? 0} icon={Mail} />
      </div>

      {/* Stage Filter */}
      <div className="flex gap-2 mb-4 flex-wrap">
        {stages.map((s) => (
          <button
            key={s}
            onClick={() => { setStageFilter(s); setPage(1); }}
            className="px-3 py-1.5 text-sm rounded-lg border transition-colors duration-150"
            style={{
              background: stageFilter === s ? "var(--accent)" : "var(--bg-card)",
              color: stageFilter === s ? "#ffffff" : "var(--text-secondary)",
              borderColor: stageFilter === s ? "var(--accent)" : "var(--border-primary)",
            }}
          >
            {s === "" ? "All" : s.charAt(0).toUpperCase() + s.slice(1)}
          </button>
        ))}
      </div>

      <DataTable
        columns={columns}
        data={paged}
        loading={loading}
        emptyMessage="No pipeline entries found"
        emptyIcon={GitBranch}
        pagination={{ page, pageSize, total: entries.length, onPageChange: setPage }}
      />
    </div>
  );
}
