"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { FlaskConical, Plus } from "lucide-react";
import Link from "next/link";

interface SampleRequisition {
  id: string;
  requisition_number: string;
  product_name: string;
  requested_by: string;
  customer_name: string | null;
  quantity: string;
  current_step: string;
  status: string;
  created_at: string;
}

const STEPS = [
  "request",
  "hod_approve",
  "qc_spec",
  "qc_prepare",
  "coa",
  "pack",
  "dispatch",
  "received",
  "po",
  "close",
];

const STEP_LABELS: Record<string, string> = {
  request: "Request",
  hod_approve: "HOD Approve",
  qc_spec: "QC Spec",
  qc_prepare: "QC Prepare",
  coa: "COA",
  pack: "Pack",
  dispatch: "Dispatch",
  received: "Received",
  po: "PO",
  close: "Close",
};

const STEP_VARIANT: Record<string, "success" | "warning" | "error" | "default" | "info"> = {
  request: "warning",
  hod_approve: "warning",
  qc_spec: "info",
  qc_prepare: "info",
  coa: "info",
  pack: "info",
  dispatch: "info",
  received: "success",
  po: "success",
  close: "success",
};

export default function SamplesListPage() {
  const router = useRouter();
  const [items, setItems] = useState<SampleRequisition[]>([]);
  const [loading, setLoading] = useState(true);
  const [stepFilter, setStepFilter] = useState("");

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams();
    if (stepFilter) {
      const stepIndex = STEPS.indexOf(stepFilter);
      if (stepIndex >= 0) params.set("current_step", String(stepIndex + 1));
    }
    api
      .get(`/api/samples/requisitions?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) setItems(unwrapList<SampleRequisition>(await resp.json()));
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [stepFilter]);

  const columns: Column[] = [
    {
      key: "requisition_number",
      label: "Requisition #",
      sortable: true,
      render: (row: SampleRequisition) => (
        <Link
          href={`/samples/${row.id}`}
          className="font-medium hover:underline"
          style={{ color: "var(--accent)" }}
        >
          {row.requisition_number}
        </Link>
      ),
    },
    { key: "product_name", label: "Product", sortable: true },
    { key: "requested_by", label: "Requested By" },
    { key: "customer_name", label: "Customer" },
    { key: "quantity", label: "Qty" },
    {
      key: "current_step",
      label: "Current Step",
      render: (row: SampleRequisition) => (
        <Badge variant={STEP_VARIANT[row.current_step] || "default"}>
          {STEP_LABELS[row.current_step] || row.current_step}
        </Badge>
      ),
    },
    {
      key: "created_at",
      label: "Created",
      sortable: true,
      render: (row: SampleRequisition) => new Date(row.created_at).toLocaleDateString(),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Sample Requisitions"
        breadcrumbs={[{ label: "Samples" }]}
        actions={
          <Link
            href="/samples/new"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors duration-150"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Plus size={16} />
            New Requisition
          </Link>
        }
      />

      <div
        className="flex gap-1 mb-4 border-b overflow-x-auto"
        style={{ borderColor: "var(--border-primary)" }}
      >
        <button
          onClick={() => setStepFilter("")}
          className="px-3 py-2 text-xs font-medium border-b-2 transition-colors duration-150 whitespace-nowrap"
          style={{
            borderColor: stepFilter === "" ? "var(--accent)" : "transparent",
            color: stepFilter === "" ? "var(--accent)" : "var(--text-muted)",
          }}
        >
          All
        </button>
        {STEPS.map((step) => (
          <button
            key={step}
            onClick={() => setStepFilter(step)}
            className="px-3 py-2 text-xs font-medium border-b-2 transition-colors duration-150 whitespace-nowrap"
            style={{
              borderColor: stepFilter === step ? "var(--accent)" : "transparent",
              color: stepFilter === step ? "var(--accent)" : "var(--text-muted)",
            }}
          >
            {STEP_LABELS[step]}
          </button>
        ))}
      </div>

      <DataTable
        columns={columns}
        data={items}
        loading={loading}
        emptyMessage="No sample requisitions found"
        emptyIcon={FlaskConical}
        onRowClick={(row) => router.push(`/samples/${row.id}`)}
      />
    </div>
  );
}
