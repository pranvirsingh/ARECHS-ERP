"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { DataTable, Column } from "@/components/ui/data-table";
import { showToast } from "@/components/ui/toast";
import { FlaskConical, CheckCircle, XCircle } from "lucide-react";

interface TestResult {
  id: string;
  parameter_name: string;
  parameter_unit: string | null;
  observed_value: string;
  range_from: string | null;
  range_to: string | null;
  range_rule: string | null;
  is_within_spec: boolean;
}

interface BatchTest {
  id: string;
  batch_number: string;
  product_name: string;
  specification_name: string | null;
  status: string;
  tested_by: string | null;
  tested_at: string | null;
  qc_approved_by: string | null;
  qc_approved_at: string | null;
  qa_approved_by: string | null;
  qa_approved_at: string | null;
  rejection_reason: string | null;
  results: TestResult[];
  created_at: string;
}

const STATUS_MAP: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  pending: "warning", qc_approved: "info", qa_approved: "success", rejected: "error",
};

export default function BatchTestDetailPage() {
  const params = useParams();
  const id = params.id as string;
  const [bt, setBt] = useState<BatchTest | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionLoading, setActionLoading] = useState(false);

  function loadBatchTest() {
    api.get(`/api/quality/batch-tests/${id}`)
      .then(async (resp) => { if (resp.ok) setBt(await resp.json()); else setError("Failed to load batch test"); })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }

  useEffect(() => { loadBatchTest(); }, [id]);

  async function handleAction(action: string, body?: Record<string, string>) {
    setActionLoading(true);
    try {
      const resp = await api.post(`/api/quality/batch-tests/${id}/${action}`, body || {});
      if (resp.ok) { setBt(await resp.json()); showToast(`Batch test ${action}d successfully`, "success"); }
      else { const err = await resp.json().catch(() => null); setError(err?.detail || `Failed to ${action}`); }
    } catch { setError("Connection error"); }
    finally { setActionLoading(false); }
  }

  if (loading) return <div><PageHeader title="Loading..." breadcrumbs={[{ label: "Quality", href: "/quality" }, { label: "Batch Testing", href: "/quality/batch-testing" }, { label: "..." }]} /></div>;
  if (error && !bt) return <div><PageHeader title="Error" breadcrumbs={[{ label: "Quality", href: "/quality" }, { label: "Batch Testing", href: "/quality/batch-testing" }]} /><p style={{ color: "var(--error)" }}>{error}</p></div>;
  if (!bt) return null;

  const resultColumns: Column[] = [
    { key: "parameter_name", label: "Parameter" },
    { key: "parameter_unit", label: "Unit", render: (row) => row.parameter_unit || "\u2014" },
    { key: "spec_range", label: "Spec Range", render: (row) => {
      if (row.range_from && row.range_to) return `${row.range_from} - ${row.range_to}`;
      if (row.range_from) return `>= ${row.range_from}`;
      if (row.range_to) return `<= ${row.range_to}`;
      return "N/A";
    }},
    { key: "observed_value", label: "Observed", render: (row) => <span className="font-medium" style={{ color: row.is_within_spec ? "var(--text-primary)" : "var(--error)" }}>{row.observed_value}</span> },
    { key: "is_within_spec", label: "Result", render: (row) => <Badge variant={row.is_within_spec ? "success" : "error"}>{row.is_within_spec ? "Pass" : "Fail"}</Badge> },
  ];

  const detailFields: [string, string | React.ReactNode][] = [
    ["Product", bt.product_name],
    ["Specification", bt.specification_name || "N/A"],
    ["Status", <Badge key="status" variant={STATUS_MAP[bt.status] || "default"}>{bt.status?.replace(/_/g, " ")}</Badge>],
    ...(bt.tested_by ? [["Tested By", bt.tested_by] as [string, string]] : []),
    ...(bt.qc_approved_by ? [["QC Approved By", bt.qc_approved_by] as [string, string]] : []),
    ...(bt.qa_approved_by ? [["QA Approved By", bt.qa_approved_by] as [string, string]] : []),
  ];

  return (
    <div>
      <PageHeader
        title={`Batch: ${bt.batch_number}`}
        breadcrumbs={[{ label: "Quality", href: "/quality" }, { label: "Batch Testing", href: "/quality/batch-testing" }, { label: bt.batch_number }]}
        actions={
          <div className="flex items-center gap-2">
            {bt.status === "pending" && (
              <>
                <button onClick={() => handleAction("approve")} disabled={actionLoading}
                  className="inline-flex items-center gap-1 px-3 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
                  style={{ background: "var(--success)", color: "#ffffff" }}>
                  <CheckCircle size={16} /> QC Approve
                </button>
                <button onClick={() => { const reason = prompt("Rejection reason:"); if (reason) handleAction("reject", { rejection_reason: reason }); }}
                  disabled={actionLoading}
                  className="inline-flex items-center gap-1 px-3 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
                  style={{ background: "var(--error)", color: "#ffffff" }}>
                  <XCircle size={16} /> Reject
                </button>
              </>
            )}
            {bt.status === "qc_approved" && (
              <button onClick={() => handleAction("qa-approve")} disabled={actionLoading}
                className="inline-flex items-center gap-1 px-3 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
                style={{ background: "var(--success)", color: "#ffffff" }}>
                <CheckCircle size={16} /> QA Approve
              </button>
            )}
          </div>
        }
      />

      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-6">
        <Card>
          <CardHeader><CardTitle>Details</CardTitle></CardHeader>
          <CardContent>
            <dl className="space-y-3 text-sm">
              {detailFields.map(([label, value]) => (
                <div key={label as string} className="flex justify-between items-center">
                  <dt style={{ color: "var(--text-muted)" }}>{label}</dt>
                  <dd className="font-medium" style={{ color: "var(--text-primary)" }}>{value}</dd>
                </div>
              ))}
            </dl>
            {bt.rejection_reason && (
              <div className="mt-3 pt-3" style={{ borderTop: "1px solid var(--border-primary)" }}>
                <dt className="text-xs mb-1" style={{ color: "var(--text-muted)" }}>Rejection Reason</dt>
                <dd className="text-sm" style={{ color: "var(--error)" }}>{bt.rejection_reason}</dd>
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader><CardTitle>Test Results vs Specification</CardTitle></CardHeader>
          <CardContent>
            <DataTable columns={resultColumns} data={bt.results || []} emptyMessage="No test results submitted yet" emptyIcon={FlaskConical} />
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
