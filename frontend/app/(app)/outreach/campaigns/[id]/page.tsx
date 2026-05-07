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
import { Send, Eye, MousePointer, MessageSquare, AlertTriangle, Users } from "lucide-react";

interface CampaignDetail {
  id: string; name: string; status: string; sender_email: string | null; is_ab_test: boolean;
  total_sent: number; total_opened: number; total_clicked: number; total_replied: number; total_bounced: number; created_at: string;
}
interface Variant { id: string; variant_label: string; subject: string; traffic_percent: number; sent: number; opened: number; replied: number; }
interface Recipient { id: string; contact_name: string; email: string; status: string; sent_at: string | null; opened_at: string | null; replied_at: string | null; }

const STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "info"> = { draft: "default", sending: "info", paused: "warning", completed: "success" };

export default function CampaignDetailPage() {
  const params = useParams();
  const campaignId = params.id as string;
  const [campaign, setCampaign] = useState<CampaignDetail | null>(null);
  const [variants, setVariants] = useState<Variant[]>([]);
  const [recipients, setRecipients] = useState<Recipient[]>([]);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const pageSize = 25;

  useEffect(() => {
    Promise.all([
      api.get(`/api/outreach/campaigns/${campaignId}`),
      api.get(`/api/outreach/campaigns/${campaignId}/variants`),
      api.get(`/api/outreach/campaigns/${campaignId}/recipients`),
    ]).then(async ([cResp, vResp, rResp]) => {
      if (cResp.ok) setCampaign(await cResp.json());
      if (vResp.ok) setVariants(await vResp.json());
      if (rResp.ok) setRecipients(await rResp.json());
    }).catch(() => {}).finally(() => setLoading(false));
  }, [campaignId]);

  if (loading) return <div><Skeleton className="h-8 w-64 mb-6" /><div className="grid grid-cols-5 gap-3 mb-6">{Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-20" />)}</div><Skeleton className="h-60" /></div>;
  if (!campaign) return <EmptyState title="Campaign not found" />;

  const recipientColumns: Column[] = [
    { key: "contact_name", label: "Contact" },
    { key: "email", label: "Email" },
    { key: "status", label: "Status", render: (row: Recipient) => <Badge variant="default">{row.status}</Badge> },
    { key: "sent_at", label: "Sent", render: (row: Recipient) => row.sent_at ? new Date(row.sent_at).toLocaleString() : null },
    { key: "opened_at", label: "Opened", render: (row: Recipient) => row.opened_at ? new Date(row.opened_at).toLocaleString() : null },
    { key: "replied_at", label: "Replied", render: (row: Recipient) => row.replied_at ? new Date(row.replied_at).toLocaleString() : null },
  ];

  const variantColumns: Column[] = [
    { key: "variant_label", label: "Variant" },
    { key: "subject", label: "Subject" },
    { key: "traffic_percent", label: "Traffic", render: (row: Variant) => `${row.traffic_percent}%` },
    { key: "sent", label: "Sent" },
    { key: "opened", label: "Opened" },
    { key: "replied", label: "Replied" },
    { key: "reply_rate", label: "Reply Rate", render: (row: Variant) => row.sent > 0 ? `${((row.replied / row.sent) * 100).toFixed(1)}%` : "0.0%" },
  ];

  const paged = recipients.slice((page - 1) * pageSize, page * pageSize);

  return (
    <div>
      <PageHeader
        title={campaign.name}
        subtitle={`${campaign.sender_email || "No sender"} \u00B7 ${campaign.status}`}
        breadcrumbs={[{ label: "Outreach", href: "/outreach" }, { label: "Campaigns", href: "/outreach/campaigns" }, { label: campaign.name }]}
        actions={<Badge variant={STATUS_VARIANT[campaign.status] || "default"}>{campaign.status}</Badge>}
      />

      <div className="grid grid-cols-2 md:grid-cols-5 gap-3 mb-6">
        <KpiCard title="Sent" value={campaign.total_sent} icon={Send} />
        <KpiCard title="Opened" value={campaign.total_opened} icon={Eye} subtitle={campaign.total_sent > 0 ? `${((campaign.total_opened / campaign.total_sent) * 100).toFixed(1)}%` : undefined} />
        <KpiCard title="Clicked" value={campaign.total_clicked} icon={MousePointer} />
        <KpiCard title="Replied" value={campaign.total_replied} icon={MessageSquare} subtitle={campaign.total_sent > 0 ? `${((campaign.total_replied / campaign.total_sent) * 100).toFixed(1)}%` : undefined} />
        <KpiCard title="Bounced" value={campaign.total_bounced} icon={AlertTriangle} />
      </div>

      {campaign.is_ab_test && variants.length > 0 && (
        <Card className="mb-6">
          <CardHeader><CardTitle>A/B Variant Comparison</CardTitle></CardHeader>
          <CardContent className="p-0">
            <DataTable columns={variantColumns} data={variants} />
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader><CardTitle>Recipients ({recipients.length})</CardTitle></CardHeader>
        <CardContent className="p-0">
          <DataTable
            columns={recipientColumns}
            data={paged}
            emptyMessage="No recipients added yet"
            emptyIcon={Users}
            pagination={{ page, pageSize, total: recipients.length, onPageChange: setPage }}
          />
        </CardContent>
      </Card>
    </div>
  );
}
