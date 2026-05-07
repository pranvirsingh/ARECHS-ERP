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
import { Users, ListOrdered, Mail, Clock, GitBranch } from "lucide-react";

interface SequenceDetail { id: string; name: string; status: string; total_enrolled: number; total_completed: number; total_replied: number; created_at: string; }
interface SequenceStep { id: string; step_order: number; step_type: string; subject: string | null; body: string | null; wait_days: number | null; condition: string | null; sent_count: number; opened_count: number; replied_count: number; }
interface Enrollment { id: string; contact_name: string; email: string; current_step: number; status: string; enrolled_at: string; }

const STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "info"> = { draft: "default", active: "success", paused: "warning", archived: "default" };
const STEP_VARIANT: Record<string, "default" | "info" | "warning"> = { email: "info", wait: "default", condition: "warning" };

export default function SequenceDetailPage() {
  const params = useParams();
  const seqId = params.id as string;
  const [sequence, setSequence] = useState<SequenceDetail | null>(null);
  const [steps, setSteps] = useState<SequenceStep[]>([]);
  const [enrollments, setEnrollments] = useState<Enrollment[]>([]);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const pageSize = 25;

  useEffect(() => {
    Promise.all([
      api.get(`/api/outreach/sequences/${seqId}`),
      api.get(`/api/outreach/sequences/${seqId}/steps`),
      api.get(`/api/outreach/sequences/${seqId}/enrollments`),
    ]).then(async ([sResp, stResp, eResp]) => {
      if (sResp.ok) setSequence(await sResp.json());
      if (stResp.ok) setSteps(await stResp.json());
      if (eResp.ok) setEnrollments(await eResp.json());
    }).catch(() => {}).finally(() => setLoading(false));
  }, [seqId]);

  if (loading) return <div><Skeleton className="h-8 w-64 mb-6" /><div className="grid grid-cols-3 gap-4 mb-6">{Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-20" />)}</div><Skeleton className="h-60" /></div>;
  if (!sequence) return <EmptyState title="Sequence not found" />;

  const sortedSteps = [...steps].sort((a, b) => a.step_order - b.step_order);
  const stepIcons: Record<string, any> = { email: Mail, wait: Clock, condition: GitBranch };

  const enrollmentColumns: Column[] = [
    { key: "contact_name", label: "Contact" },
    { key: "email", label: "Email" },
    { key: "current_step", label: "Current Step", render: (row: Enrollment) => `Step ${row.current_step}` },
    { key: "status", label: "Status", render: (row: Enrollment) => <Badge variant="default">{row.status}</Badge> },
    { key: "enrolled_at", label: "Enrolled", render: (row: Enrollment) => new Date(row.enrolled_at).toLocaleDateString() },
  ];

  const paged = enrollments.slice((page - 1) * pageSize, page * pageSize);

  return (
    <div>
      <PageHeader
        title={sequence.name}
        subtitle={`${sequence.status} \u00B7 ${sequence.total_enrolled} enrolled`}
        breadcrumbs={[{ label: "Outreach", href: "/outreach" }, { label: "Sequences", href: "/outreach/sequences" }, { label: sequence.name }]}
        actions={<Badge variant={STATUS_VARIANT[sequence.status] || "default"}>{sequence.status}</Badge>}
      />

      <div className="grid grid-cols-3 gap-4 mb-6">
        <KpiCard title="Enrolled" value={sequence.total_enrolled} icon={Users} />
        <KpiCard title="Completed" value={sequence.total_completed} icon={ListOrdered} />
        <KpiCard title="Replied" value={sequence.total_replied} icon={Mail} />
      </div>

      <Card className="mb-6">
        <CardHeader><CardTitle>Sequence Flow</CardTitle></CardHeader>
        <CardContent>
          {sortedSteps.length === 0 ? (
            <EmptyState icon={ListOrdered} title="No steps defined" className="py-6" />
          ) : (
            <div className="space-y-3">
              {sortedSteps.map((st, i) => {
                const Icon = stepIcons[st.step_type] || Mail;
                return (
                  <div key={st.id}>
                    <div className="flex items-start gap-4 p-4 rounded-lg border" style={{ borderColor: "var(--border-primary)" }}>
                      <div className="flex-shrink-0 w-8 h-8 rounded-full flex items-center justify-center text-sm font-medium" style={{ background: "var(--bg-elevated)", color: "var(--text-secondary)" }}>{st.step_order}</div>
                      <div className="flex-1">
                        <div className="flex items-center gap-2 mb-1">
                          <Badge variant={STEP_VARIANT[st.step_type] || "default"}>{st.step_type}</Badge>
                          {st.wait_days != null && st.step_type === "wait" && <span className="text-xs" style={{ color: "var(--text-muted)" }}>Wait {st.wait_days} day(s)</span>}
                        </div>
                        {st.subject && <p className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>{st.subject}</p>}
                        {st.condition && <p className="text-xs" style={{ color: "var(--text-muted)" }}>Condition: {st.condition}</p>}
                        <div className="flex gap-4 mt-2 text-xs" style={{ color: "var(--text-muted)" }}>
                          <span>Sent: {st.sent_count}</span><span>Opened: {st.opened_count}</span><span>Replied: {st.replied_count}</span>
                        </div>
                      </div>
                    </div>
                    {i < sortedSteps.length - 1 && <div className="flex justify-center py-1"><div className="w-0.5 h-4" style={{ background: "var(--border-primary)" }} /></div>}
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Enrollments ({enrollments.length})</CardTitle></CardHeader>
        <CardContent className="p-0">
          <DataTable columns={enrollmentColumns} data={paged} emptyMessage="No contacts enrolled" emptyIcon={Users} pagination={{ page, pageSize, total: enrollments.length, onPageChange: setPage }} />
        </CardContent>
      </Card>
    </div>
  );
}
