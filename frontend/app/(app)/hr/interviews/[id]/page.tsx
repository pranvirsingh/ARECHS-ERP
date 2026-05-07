"use client";

import { humanize } from "@/lib/utils";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { showToast } from "@/components/ui/toast";
import { UserSearch } from "lucide-react";

interface InterviewRound {
  id: string;
  round_number: number;
  round_type: string;
  interviewer: string;
  scheduled_at: string;
  status: string;
  rating: number | null;
  feedback: string | null;
}

interface InterviewDetail {
  id: string;
  candidate_name: string;
  candidate_email: string | null;
  candidate_phone: string | null;
  position: string;
  department: string;
  status: string;
  interview_type: string;
  overall_rating: number | null;
  notes: string | null;
  rounds: InterviewRound[];
  created_at: string;
}

const STATUS_VARIANT: Record<string, "success" | "warning" | "error" | "default" | "info"> = {
  scheduled: "info",
  in_progress: "warning",
  completed: "success",
  cancelled: "default",
  selected: "success",
  rejected: "error",
};

export default function InterviewDetailPage() {
  const { id } = useParams();
  const [data, setData] = useState<InterviewDetail | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get(`/api/hr/interviews/${id}`)
      .then(async (resp) => {
        if (resp.ok) setData(await resp.json());
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [id]);

  if (loading || !data) {
    return (
      <div className="flex items-center justify-center py-20">
        <p style={{ color: "var(--text-muted)" }}>Loading...</p>
      </div>
    );
  }

  const roundColumns: Column[] = [
    { key: "round_number", label: "#", sortable: true },
    { key: "round_type", label: "Type" },
    { key: "interviewer", label: "Interviewer" },
    {
      key: "scheduled_at",
      label: "Scheduled",
      render: (row: InterviewRound) =>
        row.scheduled_at ? new Date(row.scheduled_at).toLocaleString() : null,
    },
    {
      key: "status",
      label: "Status",
      render: (row: InterviewRound) => (
        <Badge variant={STATUS_VARIANT[row.status] || "default"}>
          {humanize(row.status)}
        </Badge>
      ),
    },
    {
      key: "rating",
      label: "Rating",
      render: (row: InterviewRound) =>
        row.rating != null ? `${row.rating}/5` : null,
    },
    { key: "feedback", label: "Feedback", className: "max-w-48 truncate" },
  ];

  return (
    <div>
      <PageHeader
        title={data.candidate_name}
        subtitle={`${data.position} - ${data.department}`}
        breadcrumbs={[
          { label: "HR", href: "/hr" },
          { label: "Interviews", href: "/hr/interviews" },
          { label: data.candidate_name },
        ]}
        actions={
          <Badge variant={STATUS_VARIANT[data.status] || "default"}>
            {humanize(data.status)}
          </Badge>
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 mb-6">
        <Card>
          <CardHeader><CardTitle>Candidate Info</CardTitle></CardHeader>
          <CardContent>
            <dl className="space-y-2 text-sm">
              {[
                ["Email", data.candidate_email],
                ["Phone", data.candidate_phone],
                ["Type", data.interview_type?.replace(/_/g, " ")],
                ["Overall Rating", data.overall_rating != null ? `${data.overall_rating}/5` : null],
                ["Created", new Date(data.created_at).toLocaleDateString()],
              ].map(([label, value]) => (
                <div key={label as string} className="flex justify-between">
                  <dt style={{ color: "var(--text-muted)" }}>{label}</dt>
                  <dd className="font-medium" style={{ color: "var(--text-primary)" }}>
                    {value || "\u2014"}
                  </dd>
                </div>
              ))}
            </dl>
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader><CardTitle>Notes</CardTitle></CardHeader>
          <CardContent>
            <p className="text-sm whitespace-pre-wrap" style={{ color: "var(--text-secondary)" }}>
              {data.notes || "No notes"}
            </p>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader><CardTitle>Interview Rounds</CardTitle></CardHeader>
        <CardContent className="p-0">
          <DataTable
            columns={roundColumns}
            data={data.rounds || []}
            emptyMessage="No rounds scheduled"
            emptyIcon={UserSearch}
          />
        </CardContent>
      </Card>
    </div>
  );
}
