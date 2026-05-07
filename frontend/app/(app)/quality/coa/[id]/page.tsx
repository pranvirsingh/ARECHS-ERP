"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DataTable, Column } from "@/components/ui/data-table";
import { FileDown, FlaskConical } from "lucide-react";

interface COA {
  id: string;
  coa_number: string;
  batch_number: string;
  product_name: string;
  customer_name: string | null;
  specification_name: string | null;
  test_results: Array<{
    parameter_name: string;
    parameter_unit: string | null;
    observed_value: string;
    range_from: string | null;
    range_to: string | null;
  }>;
  generated_at: string;
  created_at: string;
}

export default function CoaDetailPage() {
  const params = useParams();
  const id = params.id as string;
  const [coa, setCoa] = useState<COA | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get(`/api/quality/coa/${id}`)
      .then(async (resp) => { if (resp.ok) setCoa(await resp.json()); else setError("Failed to load COA"); })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, [id]);

  if (loading) return <div><PageHeader title="Loading..." breadcrumbs={[{ label: "Quality", href: "/quality" }, { label: "COA", href: "/quality/coa" }, { label: "..." }]} /></div>;
  if (error && !coa) return <div><PageHeader title="Error" breadcrumbs={[{ label: "Quality", href: "/quality" }, { label: "COA", href: "/quality/coa" }]} /><p style={{ color: "var(--error)" }}>{error}</p></div>;
  if (!coa) return null;

  const detailFields: [string, string][] = [
    ["Batch", coa.batch_number],
    ["Product", coa.product_name],
    ["Customer", coa.customer_name || "N/A"],
    ["Specification", coa.specification_name || "N/A"],
    ["Generated", new Date(coa.generated_at || coa.created_at).toLocaleDateString()],
  ];

  const resultColumns: Column[] = [
    { key: "parameter_name", label: "Parameter" },
    { key: "parameter_unit", label: "Unit", render: (row) => row.parameter_unit || "\u2014" },
    { key: "spec_range", label: "Spec Range", render: (row) => {
      if (row.range_from && row.range_to) return `${row.range_from} - ${row.range_to}`;
      if (row.range_from) return `>= ${row.range_from}`;
      if (row.range_to) return `<= ${row.range_to}`;
      return "N/A";
    }},
    { key: "observed_value", label: "Observed" },
  ];

  return (
    <div>
      <PageHeader
        title={`COA: ${coa.coa_number}`}
        breadcrumbs={[{ label: "Quality", href: "/quality" }, { label: "COA", href: "/quality/coa" }, { label: coa.coa_number }]}
        actions={
          <a href={`/api/quality/coa/${id}/pdf`} target="_blank"
            className="inline-flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium"
            style={{ background: "var(--accent)", color: "#ffffff" }}>
            <FileDown size={16} /> Download PDF
          </a>
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card>
          <CardHeader><CardTitle>COA Details</CardTitle></CardHeader>
          <CardContent>
            <dl className="space-y-3 text-sm">
              {detailFields.map(([label, value]) => (
                <div key={label} className="flex justify-between">
                  <dt style={{ color: "var(--text-muted)" }}>{label}</dt>
                  <dd className="font-medium" style={{ color: "var(--text-primary)" }}>{value}</dd>
                </div>
              ))}
            </dl>
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader><CardTitle>Test Results</CardTitle></CardHeader>
          <CardContent>
            <DataTable columns={resultColumns} data={coa.test_results || []} emptyMessage="No test results" emptyIcon={FlaskConical} />
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
