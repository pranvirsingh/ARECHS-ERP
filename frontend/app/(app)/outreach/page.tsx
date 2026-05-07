"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { KpiCard } from "@/components/ui/kpi-card";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/loading";
import {
  Send,
  Eye,
  MessageSquare,
  AlertTriangle,
  Inbox,
  Megaphone,
  ListOrdered,
  Mail,
  FileText,
  Globe,
  Flame,
  GitBranch,
} from "lucide-react";

interface DashboardStats {
  campaigns_active: number;
  campaigns_paused: number;
  campaigns_completed: number;
  sequences_active: number;
  total_sent: number;
  total_opened: number;
  total_replied: number;
  total_bounced: number;
}

interface InboxItem {
  id: string;
  from_email: string;
  subject: string;
  classification: string;
  campaign_name: string | null;
  received_at: string;
}

const CLASSIFICATION_VARIANT: Record<string, "default" | "success" | "warning" | "error"> = {
  reply: "success",
  bounce: "error",
  auto_reply: "warning",
  out_of_office: "default",
};

export default function OutreachDashboardPage() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [inbox, setInbox] = useState<InboxItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      api.get("/api/outreach/dashboard/stats"),
      api.get("/api/outreach/inbox?limit=10"),
    ])
      .then(async ([sResp, iResp]) => {
        if (sResp.ok) setStats(await sResp.json());
        if (iResp.ok) setInbox(await iResp.json());
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const replyRate = stats && stats.total_sent > 0 ? ((stats.total_replied / stats.total_sent) * 100).toFixed(1) : "0.0";
  const bounceRate = stats && stats.total_sent > 0 ? ((stats.total_bounced / stats.total_sent) * 100).toFixed(1) : "0.0";

  return (
    <div>
      <PageHeader title="Outreach Dashboard" subtitle="Campaign and sequence overview" />

      {/* KPI Row */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
        {loading ? (
          Array.from({ length: 4 }).map((_, i) => (
            <Card key={i}><CardContent className="p-4"><Skeleton className="h-4 w-24 mb-2" /><Skeleton className="h-8 w-16" /></CardContent></Card>
          ))
        ) : (
          <>
            <KpiCard
              title="Active Campaigns"
              value={stats?.campaigns_active ?? 0}
              subtitle={`${stats?.campaigns_paused ?? 0} paused, ${stats?.campaigns_completed ?? 0} completed`}
              icon={Megaphone}
            />
            <KpiCard title="Active Sequences" value={stats?.sequences_active ?? 0} icon={ListOrdered} />
            <KpiCard
              title="Reply Rate"
              value={`${replyRate}%`}
              subtitle={`${stats?.total_replied ?? 0} of ${stats?.total_sent ?? 0} sent`}
              icon={MessageSquare}
            />
            <KpiCard
              title="Bounce Rate"
              value={`${bounceRate}%`}
              subtitle={`${stats?.total_bounced ?? 0} bounced`}
              icon={AlertTriangle}
            />
          </>
        )}
      </div>

      {/* Delivery Stats */}
      <div className="grid grid-cols-4 gap-3 mb-6">
        {[
          { label: "Sent", value: stats?.total_sent ?? 0, icon: Send },
          { label: "Opened", value: stats?.total_opened ?? 0, icon: Eye },
          { label: "Replied", value: stats?.total_replied ?? 0, icon: MessageSquare },
          { label: "Bounced", value: stats?.total_bounced ?? 0, icon: AlertTriangle },
        ].map((s) => (
          <Card key={s.label}>
            <CardContent className="p-4 text-center">
              <s.icon size={18} className="mx-auto mb-1" style={{ color: "var(--text-muted)" }} />
              <p className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>{s.label}</p>
              <p className="text-xl font-bold mt-1" style={{ color: "var(--text-primary)" }}>{s.value.toLocaleString()}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Recent Inbox */}
      <Card className="mb-6">
        <CardHeader>
          <div className="flex items-center justify-between w-full">
            <CardTitle>Recent Inbox Activity</CardTitle>
            <Link href="/outreach/inbox" className="text-sm" style={{ color: "var(--accent)" }}>View All</Link>
          </div>
        </CardHeader>
        <CardContent>
          {loading ? (
            <div className="space-y-2">{Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-14 w-full" />)}</div>
          ) : inbox.length === 0 ? (
            <EmptyState icon={Inbox} title="No recent inbox activity" className="py-8" />
          ) : (
            <ul className="space-y-2">
              {inbox.map((item) => (
                <li key={item.id} className="flex justify-between items-start rounded-lg px-3 py-2" style={{ background: "var(--bg-elevated)" }}>
                  <div className="min-w-0">
                    <p className="text-sm font-medium truncate" style={{ color: "var(--text-primary)" }}>{item.from_email}</p>
                    <p className="text-sm truncate" style={{ color: "var(--text-secondary)" }}>{item.subject}</p>
                    {item.campaign_name && <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>Campaign: {item.campaign_name}</p>}
                  </div>
                  <div className="text-right shrink-0 ml-3">
                    <Badge variant={CLASSIFICATION_VARIANT[item.classification] || "default"}>{item.classification}</Badge>
                    <p className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>{new Date(item.received_at).toLocaleString()}</p>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      {/* Quick Links */}
      <Card>
        <CardHeader><CardTitle>Quick Links</CardTitle></CardHeader>
        <CardContent>
          <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-5 gap-3">
            {[
              { label: "Campaigns", href: "/outreach/campaigns", icon: Megaphone },
              { label: "Sequences", href: "/outreach/sequences", icon: ListOrdered },
              { label: "Inbox", href: "/outreach/inbox", icon: Inbox },
              { label: "Accounts", href: "/outreach/accounts", icon: Mail },
              { label: "Templates", href: "/outreach/templates", icon: FileText },
              { label: "Conferences", href: "/outreach/conferences", icon: Globe },
              { label: "Warmup", href: "/outreach/warmup", icon: Flame },
              { label: "Pipeline", href: "/outreach/pipeline", icon: GitBranch },
            ].map((link) => (
              <Link
                key={link.href}
                href={link.href}
                className="flex items-center gap-2 rounded-lg border p-3 text-sm font-medium transition-colors duration-150"
                style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)", background: "var(--bg-elevated)" }}
                onMouseEnter={(e) => { e.currentTarget.style.borderColor = "var(--accent)"; e.currentTarget.style.color = "var(--accent)"; }}
                onMouseLeave={(e) => { e.currentTarget.style.borderColor = "var(--border-primary)"; e.currentTarget.style.color = "var(--text-secondary)"; }}
              >
                <link.icon size={16} /> {link.label}
              </Link>
            ))}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
