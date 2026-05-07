"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { StatusTimeline } from "@/components/ui/status-timeline";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { showToast } from "@/components/ui/toast";
import { Briefcase } from "lucide-react";

interface HiringRequest {
  id: string;
  request_number: string;
  position_title: string;
  department: string;
  requested_by: string;
  positions_count: number;
  status: string;
  priority: string;
  job_description: string | null;
  required_experience: string | null;
  salary_range_min: number | null;
  salary_range_max: number | null;
  justification: string | null;
  created_at: string;
}

const STEPS = ["draft", "manager_approval", "hr_review", "approved", "filled"];
const STEP_LABELS: Record<string, string> = {
  draft: "Draft",
  manager_approval: "Manager",
  hr_review: "HR Review",
  approved: "Approved",
  filled: "Filled",
};

const PRIORITY_VARIANT: Record<string, "success" | "warning" | "error" | "default"> = {
  low: "default",
  normal: "info" as any,
  high: "warning",
  urgent: "error",
};

export default function HiringDetailPage() {
  const { id } = useParams();
  const [data, setData] = useState<HiringRequest | null>(null);
  const [loading, setLoading] = useState(true);
  const [acting, setActing] = useState(false);

  const fetchData = () => {
    setLoading(true);
    api
      .get(`/api/hr/hiring-requests/${id}`)
      .then(async (resp) => {
        if (resp.ok) setData(await resp.json());
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => { fetchData(); }, [id]);

  const handleAction = async (action: string) => {
    setActing(true);
    try {
      const resp = await api.post(`/api/hr/hiring-requests/${id}/${action}`, {});
      if (resp.ok) {
        showToast("Status updated", "success");
        fetchData();
      } else {
        showToast("Action failed", "error");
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

  const currentIdx = STEPS.indexOf(data.status);
  const steps = STEPS.map((s, i) => ({
    label: STEP_LABELS[s],
    status: i < currentIdx ? "completed" as const : i === currentIdx ? "active" as const : "pending" as const,
  }));

  const actionMap: Record<string, { label: string; action: string }> = {
    draft: { label: "Submit for Approval", action: "submit" },
    manager_approval: { label: "Approve (Manager)", action: "manager-approve" },
    hr_review: { label: "Approve (HR)", action: "hr-approve" },
    approved: { label: "Mark Filled", action: "mark-filled" },
  };

  const currentAction = actionMap[data.status];

  const formatCurrency = (val: number) =>
    new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(val);

  return (
    <div>
      <PageHeader
        title={`${data.request_number}: ${data.position_title}`}
        breadcrumbs={[
          { label: "HR", href: "/hr" },
          { label: "Hiring", href: "/hr/hiring" },
          { label: data.request_number },
        ]}
        actions={
          <div className="flex items-center gap-2">
            <Badge variant={PRIORITY_VARIANT[data.priority] || "default"}>
              {data.priority}
            </Badge>
            {currentAction && (
              <button
                onClick={() => handleAction(currentAction.action)}
                disabled={acting}
                className="px-4 py-2 rounded-lg text-sm font-medium transition-colors duration-150 disabled:opacity-50"
                style={{ background: "var(--accent)", color: "#fff" }}
              >
                {acting ? "Processing..." : currentAction.label}
              </button>
            )}
          </div>
        }
      />

      <div className="mb-6">
        <StatusTimeline steps={steps} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card>
          <CardHeader>
            <CardTitle>Request Details</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="space-y-3 text-sm">
              {[
                ["Department", data.department],
                ["Requested By", data.requested_by],
                ["Positions", String(data.positions_count)],
                ["Experience", data.required_experience],
                [
                  "Salary Range",
                  data.salary_range_min && data.salary_range_max
                    ? `${formatCurrency(data.salary_range_min)} - ${formatCurrency(data.salary_range_max)}`
                    : null,
                ],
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

        <Card>
          <CardHeader>
            <CardTitle>Job Description</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-sm whitespace-pre-wrap" style={{ color: "var(--text-secondary)" }}>
              {data.job_description || "No description provided"}
            </p>
            {data.justification && (
              <>
                <h4 className="text-xs font-medium uppercase mt-4 mb-2" style={{ color: "var(--text-muted)" }}>
                  Justification
                </h4>
                <p className="text-sm whitespace-pre-wrap" style={{ color: "var(--text-secondary)" }}>
                  {data.justification}
                </p>
              </>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
