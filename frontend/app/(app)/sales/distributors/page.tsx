"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/empty-state";
import { Building2, List, Map } from "lucide-react";

interface DistributorGeo {
  id: string;
  company_name: string;
  latitude: number;
  longitude: number;
  city: string | null;
  state: string | null;
  country: string | null;
  region: string | null;
  business_units: string[];
  product_type: string | null;
  enrichment_confidence: string | null;
  email_engagement_status: string | null;
  website: string | null;
  total_emails_sent: number;
  total_emails_replied: number;
  scrape_status: string | null;
}

const BU_OPTIONS = [
  "Paper & Pulp",
  "Environment & Water",
  "Textiles",
  "Pharmaceutical",
  "Home & Personal Care",
  "Flavors & Fragrances",
];

export default function DistributorsPage() {
  const router = useRouter();
  const [distributors, setDistributors] = useState<DistributorGeo[]>([]);
  const [loading, setLoading] = useState(true);
  const [view, setView] = useState<"list" | "map">("list");
  const [buFilter, setBuFilter] = useState("");
  const [countryFilter, setCountryFilter] = useState("");
  const [page, setPage] = useState(1);
  const pageSize = 25;

  useEffect(() => {
    const params = new URLSearchParams();
    if (buFilter) params.set("business_unit", buFilter);
    if (countryFilter) params.set("country", countryFilter);
    setLoading(true);
    api
      .get(`/api/sales/distributors/geo?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) setDistributors(unwrapList<DistributorGeo>(await resp.json()));
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [buFilter, countryFilter]);

  const columns: Column[] = [
    {
      key: "company_name",
      label: "Company",
      sortable: true,
      render: (row: DistributorGeo) => (
        <Link href={`/sales/distributors/${row.id}`} className="font-medium" style={{ color: "var(--accent)" }}>
          {row.company_name}
        </Link>
      ),
    },
    { key: "city", label: "City", sortable: true },
    { key: "state", label: "State", sortable: true },
    { key: "country", label: "Country", sortable: true },
    {
      key: "business_units",
      label: "Business Units",
      render: (row: DistributorGeo) => (
        <div className="flex flex-wrap gap-1">
          {(row.business_units || []).map((bu) => (
            <Badge key={bu} variant="info">{bu}</Badge>
          ))}
        </div>
      ),
    },
    {
      key: "email_engagement_status",
      label: "Engagement",
      render: (row: DistributorGeo) =>
        row.email_engagement_status ? (
          <Badge variant="default">{row.email_engagement_status}</Badge>
        ) : null,
    },
    {
      key: "total_emails_sent",
      label: "Emails",
      render: (row: DistributorGeo) => (
        <span className="text-xs" style={{ color: "var(--text-muted)" }}>
          {row.total_emails_sent} sent / {row.total_emails_replied} replied
        </span>
      ),
    },
  ];

  const paged = distributors.slice((page - 1) * pageSize, page * pageSize);

  const btnStyle = (active: boolean) => ({
    background: active ? "var(--accent)" : "var(--bg-card)",
    color: active ? "#ffffff" : "var(--text-secondary)",
    borderColor: active ? "var(--accent)" : "var(--border-primary)",
  });

  return (
    <div>
      <PageHeader
        title="Distributors"
        subtitle={`${distributors.length} distributors`}
        breadcrumbs={[
          { label: "Sales", href: "/sales" },
          { label: "Distributors" },
        ]}
        actions={
          <div className="flex gap-2">
            <button onClick={() => setView("list")} className="inline-flex items-center gap-1 px-3 py-1.5 text-sm rounded-lg border transition-colors duration-150" style={btnStyle(view === "list")}><List size={14} /> List</button>
            <button onClick={() => setView("map")} className="inline-flex items-center gap-1 px-3 py-1.5 text-sm rounded-lg border transition-colors duration-150" style={btnStyle(view === "map")}><Map size={14} /> Map</button>
          </div>
        }
      />

      {/* Filters */}
      <div className="flex gap-3 mb-4">
        <select
          value={buFilter}
          onChange={(e) => { setBuFilter(e.target.value); setPage(1); }}
          className="px-3 py-2 rounded-lg border text-sm outline-none"
          style={{ borderColor: "var(--border-primary)", background: "var(--bg-card)", color: "var(--text-primary)" }}
        >
          <option value="">All Business Units</option>
          {BU_OPTIONS.map((bu) => (
            <option key={bu} value={bu}>{bu}</option>
          ))}
        </select>
        <input
          type="text"
          placeholder="Country filter..."
          value={countryFilter}
          onChange={(e) => { setCountryFilter(e.target.value); setPage(1); }}
          className="px-3 py-2 rounded-lg border text-sm outline-none"
          style={{ borderColor: "var(--border-primary)", background: "var(--bg-card)", color: "var(--text-primary)" }}
        />
      </div>

      {view === "map" ? (
        <EmptyState
          icon={Map}
          title="Map view requires Leaflet"
          description={`${distributors.filter((d) => d.latitude && d.longitude).length} distributors with coordinates available. Install react-leaflet to enable the interactive map.`}
        />
      ) : (
        <DataTable
          columns={columns}
          data={paged}
          loading={loading}
          emptyMessage="No distributors found"
          emptyIcon={Building2}
          onRowClick={(row) => router.push(`/sales/distributors/${row.id}`)}
          pagination={{
            page,
            pageSize,
            total: distributors.length,
            onPageChange: setPage,
          }}
        />
      )}
    </div>
  );
}
