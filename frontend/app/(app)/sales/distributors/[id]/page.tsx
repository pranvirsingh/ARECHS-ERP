"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { DataTable, Column } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/loading";
import { Globe, MapPin, BarChart3, Users, Package } from "lucide-react";

interface Distributor {
  id: string;
  company_name: string;
  website: string | null;
  city: string | null;
  state: string | null;
  country: string | null;
  region: string | null;
  business_units: string[];
  product_type: string | null;
  enrichment_confidence: string | null;
  email_engagement_status: string | null;
  scrape_status: string | null;
  total_emails_sent: number;
  total_emails_replied: number;
  enrichment_data: Record<string, unknown> | null;
}

interface DistContact {
  id: string;
  full_name: string;
  email: string | null;
  title: string | null;
}

interface MatchScore {
  id: string;
  product_name: string;
  score: number;
  match_reason: string;
}

export default function DistributorDetailPage() {
  const params = useParams();
  const distId = params.id as string;
  const [distributor, setDistributor] = useState<Distributor | null>(null);
  const [contacts, setContacts] = useState<DistContact[]>([]);
  const [matches, setMatches] = useState<MatchScore[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      api.get(`/api/sales/distributors/${distId}`),
      api.get(`/api/sales/distributors/${distId}/contacts`),
      api.get(`/api/sales/distributors/${distId}/matches`),
    ])
      .then(async ([dResp, cResp, mResp]) => {
        if (dResp.ok) setDistributor(await dResp.json());
        if (cResp.ok) setContacts(await cResp.json());
        if (mResp.ok) setMatches(await mResp.json());
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [distId]);

  if (loading) {
    return (
      <div>
        <Skeleton className="h-8 w-64 mb-2" />
        <Skeleton className="h-4 w-48 mb-6" />
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <Skeleton className="h-80" />
          <Skeleton className="h-80 lg:col-span-2" />
        </div>
      </div>
    );
  }

  if (!distributor) return <EmptyState title="Distributor not found" />;

  const contactColumns: Column[] = [
    {
      key: "full_name",
      label: "Name",
      render: (row: DistContact) => (
        <Link href={`/sales/contacts/${row.id}`} style={{ color: "var(--accent)" }}>{row.full_name}</Link>
      ),
    },
    { key: "title", label: "Title" },
    { key: "email", label: "Email" },
  ];

  return (
    <div>
      <PageHeader
        title={distributor.company_name}
        subtitle={[distributor.city, distributor.state, distributor.country].filter(Boolean).join(", ")}
        breadcrumbs={[
          { label: "Sales", href: "/sales" },
          { label: "Distributors", href: "/sales/distributors" },
          { label: distributor.company_name },
        ]}
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Info */}
        <Card>
          <CardHeader><CardTitle>Distributor Info</CardTitle></CardHeader>
          <CardContent>
            <dl className="space-y-3 text-sm">
              {distributor.website && (
                <div>
                  <dt style={{ color: "var(--text-muted)" }}>Website</dt>
                  <dd><a href={distributor.website} target="_blank" rel="noopener noreferrer" style={{ color: "var(--accent)" }}>{distributor.website}</a></dd>
                </div>
              )}
              {[
                { label: "Region", value: distributor.region },
                { label: "Product Type", value: distributor.product_type },
                { label: "Enrichment Confidence", value: distributor.enrichment_confidence },
                { label: "Scrape Status", value: distributor.scrape_status },
                { label: "Engagement", value: distributor.email_engagement_status },
              ].map(({ label, value }) => (
                <div key={label}>
                  <dt style={{ color: "var(--text-muted)" }}>{label}</dt>
                  <dd style={{ color: "var(--text-primary)" }}>{value || "\u2014"}</dd>
                </div>
              ))}
              <div>
                <dt style={{ color: "var(--text-muted)" }}>Emails</dt>
                <dd style={{ color: "var(--text-primary)" }}>{distributor.total_emails_sent} sent, {distributor.total_emails_replied} replied</dd>
              </div>
            </dl>
            {distributor.business_units?.length > 0 && (
              <div className="mt-4 pt-4 border-t" style={{ borderColor: "var(--border-primary)" }}>
                <p className="text-sm mb-2" style={{ color: "var(--text-muted)" }}>Business Units</p>
                <div className="flex flex-wrap gap-1">
                  {distributor.business_units.map((bu) => (
                    <Badge key={bu} variant="info">{bu}</Badge>
                  ))}
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        <div className="lg:col-span-2 space-y-6">
          {/* Contacts */}
          <Card>
            <CardHeader><CardTitle>Contacts</CardTitle></CardHeader>
            <CardContent className="p-0">
              <DataTable
                columns={contactColumns}
                data={contacts}
                emptyMessage="No contacts linked to this distributor"
                emptyIcon={Users}
              />
            </CardContent>
          </Card>

          {/* Match Scores */}
          <Card>
            <CardHeader><CardTitle>Product Match Scores</CardTitle></CardHeader>
            <CardContent>
              {matches.length === 0 ? (
                <EmptyState icon={Package} title="No match scores computed yet" className="py-6" />
              ) : (
                <div className="space-y-3">
                  {matches.map((m) => (
                    <div key={m.id} className="flex items-center gap-4">
                      <span className="text-sm font-medium w-40 shrink-0" style={{ color: "var(--text-primary)" }}>{m.product_name}</span>
                      <div className="flex-1 h-2 rounded-full overflow-hidden" style={{ background: "var(--bg-elevated)" }}>
                        <div className="h-full rounded-full" style={{ width: `${Math.min(m.score * 100, 100)}%`, background: "var(--accent)" }} />
                      </div>
                      <span className="text-sm w-12 text-right" style={{ color: "var(--text-secondary)" }}>{(m.score * 100).toFixed(0)}%</span>
                      <span className="text-xs w-40 truncate" style={{ color: "var(--text-muted)" }}>{m.match_reason}</span>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
