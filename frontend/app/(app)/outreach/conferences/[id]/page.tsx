"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { KpiCard } from "@/components/ui/kpi-card";
import { Badge } from "@/components/ui/badge";
import { DataTable, Column } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/loading";
import { Globe, Users, MapPin, Mail, Building2 } from "lucide-react";

interface ConferenceDetail {
  id: string; name: string; location: string | null; start_date: string | null;
  end_date: string | null; website: string | null; total_exhibitors: number;
  scraped_exhibitors: number; enriched_leads: number; status: string;
}

interface Exhibitor {
  id: string; company_name: string; booth: string | null; website: string | null;
  country: string | null; contact_name: string | null; contact_email: string | null;
  enrichment_status: string; lead_status: string | null;
}

const ENRICHMENT_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  pending: "default", enriched: "success", failed: "error", skipped: "warning",
};

export default function ConferenceDetailPage() {
  const params = useParams();
  const confId = params.id as string;
  const [conference, setConference] = useState<ConferenceDetail | null>(null);
  const [exhibitors, setExhibitors] = useState<Exhibitor[]>([]);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const pageSize = 25;

  useEffect(() => {
    Promise.all([
      api.get(`/api/outreach/conferences/${confId}`),
      api.get(`/api/outreach/conferences/${confId}/exhibitors`),
    ]).then(async ([cResp, eResp]) => {
      if (cResp.ok) setConference(await cResp.json());
      if (eResp.ok) setExhibitors(await eResp.json());
    }).catch(() => {}).finally(() => setLoading(false));
  }, [confId]);

  if (loading) return <div><Skeleton className="h-8 w-64 mb-6" /><div className="grid grid-cols-4 gap-4 mb-6">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-20" />)}</div><Skeleton className="h-60" /></div>;
  if (!conference) return <EmptyState title="Conference not found" />;

  const filtered = search ? exhibitors.filter((e) => e.company_name.toLowerCase().includes(search.toLowerCase()) || (e.contact_name || "").toLowerCase().includes(search.toLowerCase())) : exhibitors;
  const paged = filtered.slice((page - 1) * pageSize, page * pageSize);

  const columns: Column[] = [
    { key: "company_name", label: "Company", sortable: true, render: (row: Exhibitor) => <span className="font-medium" style={{ color: "var(--text-primary)" }}>{row.company_name}</span> },
    { key: "booth", label: "Booth" },
    { key: "country", label: "Country", sortable: true },
    { key: "website", label: "Website", render: (row: Exhibitor) => row.website ? <a href={row.website} target="_blank" rel="noopener noreferrer" className="text-xs" style={{ color: "var(--accent)" }}>{row.website}</a> : null },
    { key: "contact_name", label: "Contact" },
    { key: "contact_email", label: "Email" },
    { key: "enrichment_status", label: "Enrichment", render: (row: Exhibitor) => <Badge variant={ENRICHMENT_VARIANT[row.enrichment_status] || "default"}>{row.enrichment_status}</Badge> },
    { key: "lead_status", label: "Lead Status", render: (row: Exhibitor) => row.lead_status ? <Badge variant="info">{row.lead_status}</Badge> : null },
  ];

  return (
    <div>
      <PageHeader
        title={conference.name}
        subtitle={[conference.location, conference.start_date ? new Date(conference.start_date).toLocaleDateString() : null].filter(Boolean).join(" \u00B7 ")}
        breadcrumbs={[{ label: "Outreach", href: "/outreach" }, { label: "Conferences", href: "/outreach/conferences" }, { label: conference.name }]}
        actions={<Badge variant={conference.status === "complete" ? "success" : "info"}>{conference.status}</Badge>}
      />

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
        <KpiCard title="Total Exhibitors" value={conference.total_exhibitors} icon={Building2} />
        <KpiCard title="Scraped" value={conference.scraped_exhibitors} icon={Globe} />
        <KpiCard title="Enriched Leads" value={conference.enriched_leads} icon={Users} />
        <KpiCard title="Coverage" value={conference.total_exhibitors > 0 ? `${((conference.scraped_exhibitors / conference.total_exhibitors) * 100).toFixed(0)}%` : "N/A"} icon={MapPin} />
      </div>

      <div className="mb-4">
        <input
          type="text"
          placeholder="Search exhibitors by company or contact..."
          value={search}
          onChange={(e) => { setSearch(e.target.value); setPage(1); }}
          className="w-full max-w-md px-3 py-2 rounded-lg border text-sm outline-none"
          style={{ borderColor: "var(--border-primary)", background: "var(--bg-card)", color: "var(--text-primary)" }}
        />
      </div>

      <DataTable
        columns={columns}
        data={paged}
        emptyMessage="No exhibitors found"
        emptyIcon={Users}
        pagination={{ page, pageSize, total: filtered.length, onPageChange: setPage }}
      />
    </div>
  );
}
