"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { TallyPdfButton } from "@/components/ui/tally-pdf-button";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { FileText } from "lucide-react";

interface VoucherLine {
  ledger_name: string;
  debit: number;
  credit: number;
}

interface VoucherDetail {
  id: string;
  voucher_number: string;
  voucher_type: string;
  narration: string;
  voucher_date: string;
  total_debit: number;
  total_credit: number;
  status: string;
  created_by: string;
  created_at: string;
  lines: VoucherLine[];
}

const STATUS_VARIANT: Record<string, "success" | "warning" | "error" | "default"> = {
  draft: "default",
  posted: "success",
  cancelled: "error",
};

export default function VoucherDetailPage() {
  const { id } = useParams();
  const [data, setData] = useState<VoucherDetail | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get(`/api/finance/vouchers/${id}`)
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

  const formatCurrency = (val: number) =>
    new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(val);

  const lineColumns: Column[] = [
    { key: "ledger_name", label: "Ledger" },
    {
      key: "debit",
      label: "Debit",
      className: "text-right",
      render: (row: VoucherLine) => row.debit > 0 ? formatCurrency(row.debit) : null,
    },
    {
      key: "credit",
      label: "Credit",
      className: "text-right",
      render: (row: VoucherLine) => row.credit > 0 ? formatCurrency(row.credit) : null,
    },
  ];

  return (
    <div>
      <PageHeader
        title={`Voucher: ${data.voucher_number}`}
        breadcrumbs={[
          { label: "Finance", href: "/finance" },
          { label: "Vouchers", href: "/finance/vouchers" },
          { label: data.voucher_number },
        ]}
        actions={
          <div className="flex items-center gap-2">
            <TallyPdfButton table="fin_voucher" arechsId={data.id} filenameHint={`Voucher-${data.voucher_number}`} />
            <Badge variant={STATUS_VARIANT[data.status] || "default"}>
              {data.status}
            </Badge>
          </div>
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 mb-6">
        <Card className="lg:col-span-1">
          <CardHeader><CardTitle>Details</CardTitle></CardHeader>
          <CardContent>
            <dl className="space-y-2 text-sm">
              {[
                ["Type", data.voucher_type],
                ["Date", new Date(data.voucher_date).toLocaleDateString()],
                ["Total Debit", formatCurrency(data.total_debit)],
                ["Total Credit", formatCurrency(data.total_credit)],
                ["Created By", data.created_by],
                ["Created", new Date(data.created_at).toLocaleDateString()],
              ].map(([label, value]) => (
                <div key={label as string} className="flex justify-between">
                  <dt style={{ color: "var(--text-muted)" }}>{label}</dt>
                  <dd className="font-medium" style={{ color: "var(--text-primary)" }}>{value}</dd>
                </div>
              ))}
            </dl>
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader><CardTitle>Narration</CardTitle></CardHeader>
          <CardContent>
            <p className="text-sm whitespace-pre-wrap" style={{ color: "var(--text-secondary)" }}>
              {data.narration}
            </p>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader><CardTitle>Journal Lines</CardTitle></CardHeader>
        <CardContent className="p-0">
          <DataTable
            columns={lineColumns}
            data={data.lines || []}
            emptyMessage="No lines"
            emptyIcon={FileText}
          />
        </CardContent>
      </Card>
    </div>
  );
}
