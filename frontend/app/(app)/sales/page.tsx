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
  TrendingUp,
  Users,
  CalendarCheck,
  Activity,
  FileText,
  Building2,
  Target,
  ClipboardList,
  Receipt,
  MapPin,
  AlertTriangle,
} from "lucide-react";

interface PipelineSummary {
  stage: string;
  count: number;
  total_value: number;
}

interface FollowUp {
  id: string;
  contact_name: string;
  due_date: string;
  note: string;
}

interface ActivityItem {
  id: string;
  description: string;
  created_at: string;
  contact_name: string;
}

export default function SalesDashboardPage() {
  const [pipeline, setPipeline] = useState<PipelineSummary[]>([]);
  const [followUps, setFollowUps] = useState<FollowUp[]>([]);
  const [activities, setActivities] = useState<ActivityItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      api.get("/api/sales/pipeline/summary"),
      api.get("/api/sales/follow-ups?due=today"),
      api.get("/api/sales/activities?limit=10"),
    ])
      .then(async ([pipeResp, fuResp, actResp]) => {
        if (pipeResp.ok) {
          const pData = await pipeResp.json();
          if (Array.isArray(pData)) setPipeline(pData);
        }
        if (fuResp.ok) {
          const fData = await fuResp.json();
          if (Array.isArray(fData)) setFollowUps(fData);
        }
        if (actResp.ok) {
          const aData = await actResp.json();
          if (Array.isArray(aData)) setActivities(aData);
        }
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const totalDeals = Array.isArray(pipeline) ? pipeline.reduce((sum, s) => sum + (s.count || 0), 0) : 0;
  const totalValue = Array.isArray(pipeline) ? pipeline.reduce((sum, s) => sum + (s.total_value || 0), 0) : 0;

  return (
    <div>
      <PageHeader
        title="Sales Dashboard"
        subtitle="Pipeline overview and upcoming activities"
      />

      {/* KPI Row */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-6">
        {loading ? (
          Array.from({ length: 4 }).map((_, i) => (
            <Card key={i}>
              <CardContent className="p-4">
                <Skeleton className="h-4 w-24 mb-2" />
                <Skeleton className="h-8 w-16" />
              </CardContent>
            </Card>
          ))
        ) : (
          <>
            <KpiCard
              title="Total Deals"
              value={totalDeals}
              icon={TrendingUp}
            />
            <KpiCard
              title="Pipeline Value"
              value={totalValue.toLocaleString("en-IN", {
                style: "currency",
                currency: "INR",
                maximumFractionDigits: 0,
              })}
              icon={Receipt}
            />
            <KpiCard
              title="Follow-ups Today"
              value={followUps.length}
              icon={CalendarCheck}
            />
            <KpiCard
              title="Recent Activities"
              value={activities.length}
              icon={Activity}
            />
          </>
        )}
      </div>

      {/* Pipeline by Stage */}
      <Card className="mb-6">
        <CardHeader>
          <CardTitle>Pipeline by Stage</CardTitle>
        </CardHeader>
        <CardContent>
          {loading ? (
            <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
              {Array.from({ length: 6 }).map((_, i) => (
                <Skeleton key={i} className="h-20 w-full rounded-lg" />
              ))}
            </div>
          ) : pipeline.length === 0 ? (
            <EmptyState icon={TrendingUp} title="No pipeline data" />
          ) : (
            <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
              {pipeline.map((s) => (
                <div
                  key={s.stage}
                  className="rounded-lg border p-4"
                  style={{
                    borderColor: "var(--border-primary)",
                    background: "var(--bg-elevated)",
                  }}
                >
                  <p
                    className="text-sm font-medium"
                    style={{ color: "var(--text-secondary)" }}
                  >
                    {s.stage}
                  </p>
                  <p
                    className="text-xl font-bold"
                    style={{ color: "var(--text-primary)" }}
                  >
                    {s.count}
                  </p>
                  <p className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
                    {s.total_value.toLocaleString("en-IN", {
                      style: "currency",
                      currency: "INR",
                      maximumFractionDigits: 0,
                    })}
                  </p>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
        {/* Follow-ups Due Today */}
        <Card>
          <CardHeader>
            <CardTitle>Follow-ups Due Today</CardTitle>
          </CardHeader>
          <CardContent>
            {loading ? (
              <div className="space-y-3">
                {Array.from({ length: 3 }).map((_, i) => (
                  <Skeleton key={i} className="h-12 w-full" />
                ))}
              </div>
            ) : followUps.length === 0 ? (
              <EmptyState
                icon={CalendarCheck}
                title="No follow-ups due today"
                className="py-8"
              />
            ) : (
              <ul className="space-y-2">
                {followUps.map((f) => (
                  <li
                    key={f.id}
                    className="rounded-lg px-3 py-2 transition-colors duration-150"
                    style={{ background: "var(--bg-elevated)" }}
                  >
                    <p
                      className="text-sm font-medium"
                      style={{ color: "var(--text-primary)" }}
                    >
                      {f.contact_name}
                    </p>
                    <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
                      {f.note}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        {/* Recent Activities */}
        <Card>
          <CardHeader>
            <CardTitle>Recent Activities</CardTitle>
          </CardHeader>
          <CardContent>
            {loading ? (
              <div className="space-y-3">
                {Array.from({ length: 3 }).map((_, i) => (
                  <Skeleton key={i} className="h-12 w-full" />
                ))}
              </div>
            ) : activities.length === 0 ? (
              <EmptyState
                icon={Activity}
                title="No recent activities"
                className="py-8"
              />
            ) : (
              <ul className="space-y-2">
                {activities.map((a) => (
                  <li
                    key={a.id}
                    className="rounded-lg px-3 py-2"
                    style={{ background: "var(--bg-elevated)" }}
                  >
                    <p
                      className="text-sm"
                      style={{ color: "var(--text-primary)" }}
                    >
                      {a.description}
                    </p>
                    <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
                      {a.contact_name} &middot;{" "}
                      {new Date(a.created_at).toLocaleString()}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Quick Links */}
      <Card>
        <CardHeader>
          <CardTitle>Quick Links</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-5 gap-3">
            {[
              { label: "Contacts", href: "/sales/contacts", icon: Users },
              { label: "Distributors", href: "/sales/distributors", icon: Building2 },
              { label: "Leads", href: "/sales/leads", icon: Target },
              { label: "Enquiries", href: "/sales/enquiries", icon: ClipboardList },
              { label: "Pipeline", href: "/sales/pipeline", icon: TrendingUp },
              { label: "Quotations", href: "/sales/quotations", icon: FileText },
              { label: "Tour Plans", href: "/sales/tour-plans", icon: MapPin },
              { label: "Daily Activity", href: "/sales/daily-activity", icon: Activity },
              { label: "Complaints", href: "/sales/complaints", icon: AlertTriangle },
            ].map((link) => (
              <Link
                key={link.href}
                href={link.href}
                className="flex items-center gap-2 rounded-lg border p-3 text-sm font-medium transition-colors duration-150"
                style={{
                  borderColor: "var(--border-primary)",
                  color: "var(--text-secondary)",
                  background: "var(--bg-elevated)",
                }}
                onMouseEnter={(e) => {
                  e.currentTarget.style.borderColor = "var(--accent)";
                  e.currentTarget.style.color = "var(--accent)";
                }}
                onMouseLeave={(e) => {
                  e.currentTarget.style.borderColor = "var(--border-primary)";
                  e.currentTarget.style.color = "var(--text-secondary)";
                }}
              >
                <link.icon size={16} />
                {link.label}
              </Link>
            ))}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
