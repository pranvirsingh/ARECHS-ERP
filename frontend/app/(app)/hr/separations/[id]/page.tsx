"use client";

import { humanize } from "@/lib/utils";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { showToast } from "@/components/ui/toast";
import { UserMinus, CheckCircle, Circle } from "lucide-react";

interface ChecklistItem {
  id: string;
  task: string;
  department: string;
  completed: boolean;
  completed_by: string | null;
  completed_at: string | null;
}

interface SeparationDetail {
  id: string;
  employee_name: string;
  employee_code: string;
  resignation_date: string;
  last_working_day: string | null;
  reason: string | null;
  status: string;
  notice_period_days: number;
  exit_interview_date: string | null;
  exit_interview_notes: string | null;
  checklist: ChecklistItem[];
  created_at: string;
}

const STATUS_VARIANT: Record<string, "success" | "warning" | "error" | "default" | "info"> = {
  submitted: "warning",
  accepted: "info",
  notice_period: "warning",
  exit_interview: "info",
  clearance: "info",
  completed: "success",
  withdrawn: "default",
};

export default function SeparationDetailPage() {
  const { id } = useParams();
  const [data, setData] = useState<SeparationDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [acting, setActing] = useState(false);

  const fetchData = () => {
    setLoading(true);
    api
      .get(`/api/hr/separations/${id}`)
      .then(async (resp) => {
        if (resp.ok) setData(await resp.json());
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => { fetchData(); }, [id]);

  const toggleChecklist = async (itemId: string) => {
    setActing(true);
    try {
      const resp = await api.post(`/api/hr/separations/${id}/checklist/${itemId}/toggle`, {});
      if (resp.ok) {
        showToast("Checklist updated", "success");
        fetchData();
      } else {
        showToast("Failed to update", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setActing(false);
    }
  };

  if (loading || !data) {
    return (
      <div className="flex items-center justify-center py-20">
        <p style={{ color: "var(--text-muted)" }}>Loading...</p>
      </div>
    );
  }

  const completedCount = data.checklist?.filter((c) => c.completed).length || 0;
  const totalCount = data.checklist?.length || 0;

  return (
    <div>
      <PageHeader
        title={`Separation: ${data.employee_name}`}
        subtitle={data.employee_code}
        breadcrumbs={[
          { label: "HR", href: "/hr" },
          { label: "Separations", href: "/hr/separations" },
          { label: data.employee_name },
        ]}
        actions={
          <Badge variant={STATUS_VARIANT[data.status] || "default"}>
            {humanize(data.status)}
          </Badge>
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 mb-6">
        <Card>
          <CardHeader><CardTitle>Details</CardTitle></CardHeader>
          <CardContent>
            <dl className="space-y-2 text-sm">
              {[
                ["Resignation Date", new Date(data.resignation_date).toLocaleDateString()],
                ["Last Working Day", data.last_working_day ? new Date(data.last_working_day).toLocaleDateString() : null],
                ["Notice Period", `${data.notice_period_days} days`],
                ["Reason", data.reason],
                ["Exit Interview", data.exit_interview_date ? new Date(data.exit_interview_date).toLocaleDateString() : null],
              ].map(([label, value]) => (
                <div key={label as string} className="flex justify-between">
                  <dt style={{ color: "var(--text-muted)" }}>{label}</dt>
                  <dd className="font-medium text-right" style={{ color: "var(--text-primary)" }}>
                    {value || "\u2014"}
                  </dd>
                </div>
              ))}
            </dl>
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader><CardTitle>Exit Interview Notes</CardTitle></CardHeader>
          <CardContent>
            <p className="text-sm whitespace-pre-wrap" style={{ color: "var(--text-secondary)" }}>
              {data.exit_interview_notes || "No exit interview notes recorded"}
            </p>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <div className="flex items-center justify-between w-full">
            <CardTitle>Clearance Checklist</CardTitle>
            <span className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>
              {completedCount}/{totalCount} completed
            </span>
          </div>
        </CardHeader>
        <CardContent>
          {data.checklist && data.checklist.length > 0 ? (
            <div className="space-y-2">
              {data.checklist.map((item) => (
                <div
                  key={item.id}
                  className="flex items-center gap-3 p-3 rounded-lg cursor-pointer transition-colors duration-150"
                  style={{ background: item.completed ? "var(--success-bg)" : "var(--bg-elevated)" }}
                  onClick={() => !acting && toggleChecklist(item.id)}
                >
                  {item.completed ? (
                    <CheckCircle size={18} style={{ color: "var(--success)" }} />
                  ) : (
                    <Circle size={18} style={{ color: "var(--text-faint)" }} />
                  )}
                  <div className="flex-1">
                    <span
                      className="text-sm font-medium"
                      style={{ color: "var(--text-primary)" }}
                    >
                      {item.task}
                    </span>
                    <span
                      className="ml-2 text-xs"
                      style={{ color: "var(--text-muted)" }}
                    >
                      ({item.department})
                    </span>
                  </div>
                  {item.completed && item.completed_by && (
                    <span className="text-xs" style={{ color: "var(--text-muted)" }}>
                      {item.completed_by} on {item.completed_at ? new Date(item.completed_at).toLocaleDateString() : ""}
                    </span>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <p className="text-sm py-8 text-center" style={{ color: "var(--text-muted)" }}>
              No checklist items
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
