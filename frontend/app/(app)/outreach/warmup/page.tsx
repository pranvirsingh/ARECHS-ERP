"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { KpiCard } from "@/components/ui/kpi-card";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/loading";
import { Flame, Mail, Shield, TrendingUp, AlertTriangle } from "lucide-react";

interface WarmupAccount {
  id: string;
  email: string;
  provider: string;
  warmup_enabled: boolean;
  warmup_day: number;
  warmup_target_per_day: number;
  warmup_sent_today: number;
  warmup_received_today: number;
  warmup_reputation: number | null;
  warmup_inbox_rate: number | null;
  warmup_spam_rate: number | null;
  domain: string;
  is_active: boolean;
}

interface DomainSummary {
  domain: string;
  accounts: number;
  avg_reputation: number | null;
  avg_inbox_rate: number | null;
  email_pattern: string | null;
}

export default function WarmupDashboardPage() {
  const [accounts, setAccounts] = useState<WarmupAccount[]>([]);
  const [domains, setDomains] = useState<DomainSummary[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      api.get("/api/outreach/warmup/accounts"),
      api.get("/api/outreach/warmup/domains"),
    ]).then(async ([aResp, dResp]) => {
      if (aResp.ok) setAccounts(await aResp.json());
      if (dResp.ok) setDomains(await dResp.json());
    }).catch(() => {}).finally(() => setLoading(false));
  }, []);

  function repColor(score: number | null): string {
    if (score == null) return "var(--text-muted)";
    if (score >= 80) return "var(--success)";
    if (score >= 50) return "var(--warning)";
    return "var(--error)";
  }

  function repBg(score: number | null): string {
    if (score == null) return "var(--bg-elevated)";
    if (score >= 80) return "var(--success-bg)";
    if (score >= 50) return "var(--warning-bg)";
    return "var(--error-bg)";
  }

  const activeAccounts = accounts.filter((a) => a.warmup_enabled);
  const avgReputation = activeAccounts.length > 0 ? Math.round(activeAccounts.reduce((sum, a) => sum + (a.warmup_reputation || 0), 0) / activeAccounts.length) : null;
  const totalSentToday = accounts.reduce((sum, a) => sum + a.warmup_sent_today, 0);

  if (loading) return <div><Skeleton className="h-8 w-48 mb-6" /><div className="grid grid-cols-4 gap-4 mb-6">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-20" />)}</div><div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-48" />)}</div></div>;

  return (
    <div>
      <PageHeader
        title="Warmup Dashboard"
        subtitle="Monitor email warmup progress and domain reputation"
        breadcrumbs={[{ label: "Outreach", href: "/outreach" }, { label: "Warmup" }]}
      />

      {/* Global KPIs */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
        <KpiCard title="Active Warmup" value={activeAccounts.length} subtitle={`of ${accounts.length} accounts`} icon={Flame} />
        <KpiCard title="Avg Reputation" value={avgReputation != null ? `${avgReputation}%` : "N/A"} icon={Shield} />
        <KpiCard title="Warmup Sent Today" value={totalSentToday} icon={Mail} />
        <KpiCard title="Domains" value={domains.length} icon={TrendingUp} />
      </div>

      {/* Account Grid */}
      <h2 className="text-base font-semibold mb-3" style={{ color: "var(--text-primary)" }}>Account Grid</h2>
      {accounts.length === 0 ? (
        <EmptyState icon={Mail} title="No accounts found" description="Connect email accounts and enable warmup" />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 mb-8">
          {accounts.map((acc) => (
            <Card key={acc.id}>
              <CardContent className="p-5">
                <div className="flex justify-between items-start mb-3">
                  <div>
                    <p className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>{acc.email}</p>
                    <p className="text-xs" style={{ color: "var(--text-muted)" }}>{acc.provider} &middot; Day {acc.warmup_day}</p>
                  </div>
                  <Badge variant={acc.warmup_enabled ? "success" : "default"}>
                    {acc.warmup_enabled ? "Active" : "Paused"}
                  </Badge>
                </div>

                {/* Reputation Score */}
                <div className="flex items-center gap-3 mb-3">
                  <div
                    className="w-14 h-14 rounded-full flex items-center justify-center text-lg font-bold"
                    style={{ background: repBg(acc.warmup_reputation), color: repColor(acc.warmup_reputation) }}
                  >
                    {acc.warmup_reputation != null ? acc.warmup_reputation : "?"}
                  </div>
                  <div className="flex-1">
                    <div className="flex justify-between text-xs mb-1">
                      <span style={{ color: "var(--text-muted)" }}>Reputation</span>
                      <span style={{ color: repColor(acc.warmup_reputation) }}>{acc.warmup_reputation != null ? `${acc.warmup_reputation}%` : "N/A"}</span>
                    </div>
                    <div className="w-full h-2 rounded-full overflow-hidden" style={{ background: "var(--bg-elevated)" }}>
                      <div className="h-full rounded-full transition-all duration-300" style={{ width: `${acc.warmup_reputation || 0}%`, background: repColor(acc.warmup_reputation) }} />
                    </div>
                  </div>
                </div>

                {/* Warmup Progress */}
                <div className="space-y-1.5 text-xs">
                  <div className="flex justify-between">
                    <span style={{ color: "var(--text-muted)" }}>Sent today</span>
                    <span style={{ color: "var(--text-primary)" }}>{acc.warmup_sent_today} / {acc.warmup_target_per_day}</span>
                  </div>
                  <div className="w-full h-1.5 rounded-full overflow-hidden" style={{ background: "var(--bg-elevated)" }}>
                    <div className="h-full rounded-full" style={{ width: `${Math.min((acc.warmup_sent_today / Math.max(acc.warmup_target_per_day, 1)) * 100, 100)}%`, background: "var(--accent)" }} />
                  </div>
                  <div className="flex justify-between">
                    <span style={{ color: "var(--text-muted)" }}>Received today</span>
                    <span style={{ color: "var(--text-primary)" }}>{acc.warmup_received_today}</span>
                  </div>
                  {acc.warmup_inbox_rate != null && (
                    <div className="flex justify-between">
                      <span style={{ color: "var(--text-muted)" }}>Inbox rate</span>
                      <span style={{ color: acc.warmup_inbox_rate >= 80 ? "var(--success)" : "var(--warning)" }}>{acc.warmup_inbox_rate}%</span>
                    </div>
                  )}
                  {acc.warmup_spam_rate != null && acc.warmup_spam_rate > 0 && (
                    <div className="flex justify-between">
                      <span style={{ color: "var(--text-muted)" }}>Spam rate</span>
                      <span style={{ color: "var(--error)" }}>{acc.warmup_spam_rate}%</span>
                    </div>
                  )}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {/* Domain Panels */}
      <h2 className="text-base font-semibold mb-3" style={{ color: "var(--text-primary)" }}>Domain Overview</h2>
      {domains.length === 0 ? (
        <EmptyState icon={Shield} title="No domain data" className="py-8" />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {domains.map((d) => (
            <Card key={d.domain}>
              <CardContent className="p-5">
                <div className="flex justify-between items-start mb-3">
                  <div>
                    <p className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>{d.domain}</p>
                    <p className="text-xs" style={{ color: "var(--text-muted)" }}>{d.accounts} account{d.accounts !== 1 ? "s" : ""}</p>
                  </div>
                  <div className="text-right">
                    <p className="text-lg font-bold" style={{ color: repColor(d.avg_reputation) }}>{d.avg_reputation != null ? `${d.avg_reputation}%` : "N/A"}</p>
                    <p className="text-xs" style={{ color: "var(--text-muted)" }}>avg reputation</p>
                  </div>
                </div>
                {d.avg_inbox_rate != null && (
                  <div className="flex justify-between text-xs mb-2">
                    <span style={{ color: "var(--text-muted)" }}>Avg inbox rate</span>
                    <span style={{ color: d.avg_inbox_rate >= 80 ? "var(--success)" : "var(--warning)" }}>{d.avg_inbox_rate}%</span>
                  </div>
                )}
                {d.email_pattern && (
                  <div className="flex justify-between text-xs">
                    <span style={{ color: "var(--text-muted)" }}>Email pattern</span>
                    <Badge variant="outline">{d.email_pattern}</Badge>
                  </div>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
