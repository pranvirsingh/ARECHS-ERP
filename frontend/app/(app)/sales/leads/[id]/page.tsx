"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { StatusTimeline } from "@/components/ui/status-timeline";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/loading";
import { Activity } from "lucide-react";

interface LeadDetail {
  id: string;
  contact_id: string;
  contact_name: string;
  company: string | null;
  email: string | null;
  phone: string | null;
  source: string | null;
  status: string;
  score: number | null;
  assigned_to_name: string | null;
  notes: string | null;
  converted_at: string | null;
  created_at: string;
}

interface ActivityItem {
  id: string;
  activity_type: string;
  description: string;
  created_at: string;
}

const STATUS_STEPS = ["new", "contacted", "qualified", "converted"];

export default function LeadDetailPage() {
  const params = useParams();
  const leadId = params.id as string;
  const [lead, setLead] = useState<LeadDetail | null>(null);
  const [activities, setActivities] = useState<ActivityItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      api.get(`/api/sales/leads/${leadId}`),
      api.get(`/api/sales/leads/${leadId}/activities`),
    ])
      .then(async ([lResp, aResp]) => {
        if (lResp.ok) setLead(await lResp.json());
        if (aResp.ok) setActivities(await aResp.json());
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [leadId]);

  if (loading) {
    return (
      <div>
        <Skeleton className="h-8 w-64 mb-2" />
        <Skeleton className="h-4 w-48 mb-6" />
        <Skeleton className="h-16 w-full mb-6" />
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <Skeleton className="h-60" />
          <Skeleton className="h-60 lg:col-span-2" />
        </div>
      </div>
    );
  }

  if (!lead) return <EmptyState title="Lead not found" />;

  const currentIdx = STATUS_STEPS.indexOf(lead.status);
  const timelineSteps = STATUS_STEPS.map((step, i) => ({
    label: step.charAt(0).toUpperCase() + step.slice(1),
    status: (i < currentIdx ? "completed" : i === currentIdx ? "active" : "pending") as "completed" | "active" | "pending",
  }));

  return (
    <div>
      <PageHeader
        title={lead.contact_name}
        subtitle={lead.company || "No company"}
        breadcrumbs={[
          { label: "Sales", href: "/sales" },
          { label: "Leads", href: "/sales/leads" },
          { label: lead.contact_name },
        ]}
        actions={
          <div className="flex gap-2">
            <Badge variant={lead.status === "lost" ? "error" : "info"}>{lead.status}</Badge>
          </div>
        }
      />

      {/* Conversion Flow */}
      <Card className="mb-6">
        <CardHeader><CardTitle>Conversion Flow</CardTitle></CardHeader>
        <CardContent>
          <StatusTimeline steps={timelineSteps} />
          {lead.status === "lost" && (
            <div className="mt-3 text-center">
              <Badge variant="error">Lost</Badge>
            </div>
          )}
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card>
          <CardHeader><CardTitle>Lead Information</CardTitle></CardHeader>
          <CardContent>
            <dl className="space-y-3 text-sm">
              {[
                { label: "Email", value: lead.email },
                { label: "Phone", value: lead.phone },
                { label: "Source", value: lead.source },
                { label: "Score", value: lead.score != null ? String(lead.score) : null },
                { label: "Assigned To", value: lead.assigned_to_name || "Unassigned" },
                { label: "Created", value: new Date(lead.created_at).toLocaleDateString() },
                ...(lead.converted_at ? [{ label: "Converted", value: new Date(lead.converted_at).toLocaleDateString() }] : []),
              ].map(({ label, value }) => (
                <div key={label}>
                  <dt style={{ color: "var(--text-muted)" }}>{label}</dt>
                  <dd style={{ color: "var(--text-primary)" }}>{value || "\u2014"}</dd>
                </div>
              ))}
            </dl>
            {lead.notes && (
              <div className="mt-4 pt-4 border-t" style={{ borderColor: "var(--border-primary)" }}>
                <p className="text-sm mb-1" style={{ color: "var(--text-muted)" }}>Notes</p>
                <p className="text-sm whitespace-pre-wrap" style={{ color: "var(--text-secondary)" }}>{lead.notes}</p>
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader><CardTitle>Activity Timeline</CardTitle></CardHeader>
          <CardContent>
            {activities.length === 0 ? (
              <EmptyState icon={Activity} title="No activities yet" className="py-8" />
            ) : (
              <div className="space-y-4">
                {activities.map((a) => (
                  <div key={a.id} className="flex gap-3">
                    <div className="flex-shrink-0 w-2 h-2 mt-2 rounded-full" style={{ background: "var(--accent)" }} />
                    <div>
                      <p className="text-sm" style={{ color: "var(--text-primary)" }}>{a.description}</p>
                      <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
                        {a.activity_type} &middot; {new Date(a.created_at).toLocaleString()}
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
