"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { KpiCard } from "@/components/ui/kpi-card";
import { Globe, Users, CalendarDays, MapPin } from "lucide-react";

interface Conference {
  id: string;
  name: string;
  location: string | null;
  start_date: string | null;
  end_date: string | null;
  website: string | null;
  total_exhibitors: number;
  scraped_exhibitors: number;
  enriched_leads: number;
  status: string;
}

const STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "info"> = {
  upcoming: "info",
  scraping: "warning",
  scraped: "success",
  enriching: "warning",
  complete: "success",
};

export default function ConferencesPage() {
  const router = useRouter();
  const [conferences, setConferences] = useState<Conference[]>([]);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const pageSize = 25;

  useEffect(() => {
    api.get("/api/outreach/conferences")
      .then(async (resp) => { if (resp.ok) setConferences(unwrapList<Conference>(await resp.json())); })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const totalExhibitors = conferences.reduce((sum, c) => sum + c.total_exhibitors, 0);
  const totalLeads = conferences.reduce((sum, c) => sum + c.enriched_leads, 0);

  const columns: Column[] = [
    {
      key: "name",
      label: "Conference",
      sortable: true,
      render: (row: Conference) => (
        <Link href={`/outreach/conferences/${row.id}`} className="font-medium" style={{ color: "var(--accent)" }}>
          {row.name}
        </Link>
      ),
    },
    {
      key: "location",
      label: "Location",
      sortable: true,
      render: (row: Conference) => row.location ? (
        <span className="inline-flex items-center gap-1"><MapPin size={12} style={{ color: "var(--text-muted)" }} />{row.location}</span>
      ) : null,
    },
    {
      key: "start_date",
      label: "Dates",
      sortable: true,
      render: (row: Conference) => {
        if (!row.start_date) return null;
        const start = new Date(row.start_date).toLocaleDateString();
        const end = row.end_date ? new Date(row.end_date).toLocaleDateString() : null;
        return end ? `${start} \u2013 ${end}` : start;
      },
    },
    {
      key: "status",
      label: "Status",
      sortable: true,
      render: (row: Conference) => <Badge variant={STATUS_VARIANT[row.status] || "default"}>{row.status}</Badge>,
    },
    { key: "total_exhibitors", label: "Exhibitors", sortable: true },
    { key: "scraped_exhibitors", label: "Scraped", sortable: true },
    { key: "enriched_leads", label: "Leads", sortable: true },
  ];

  const paged = conferences.slice((page - 1) * pageSize, page * pageSize);

  return (
    <div>
      <PageHeader
        title="Conferences"
        subtitle="Conference exhibitor sourcing pipeline"
        breadcrumbs={[{ label: "Outreach", href: "/outreach" }, { label: "Conferences" }]}
      />

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
        <KpiCard title="Total Conferences" value={conferences.length} icon={Globe} />
        <KpiCard title="Total Exhibitors" value={totalExhibitors} icon={Users} />
        <KpiCard title="Enriched Leads" value={totalLeads} icon={CalendarDays} />
      </div>

      <DataTable
        columns={columns}
        data={paged}
        loading={loading}
        emptyMessage="No conferences found"
        emptyIcon={Globe}
        onRowClick={(row) => router.push(`/outreach/conferences/${row.id}`)}
        pagination={{ page, pageSize, total: conferences.length, onPageChange: setPage }}
      />
    </div>
  );
}
