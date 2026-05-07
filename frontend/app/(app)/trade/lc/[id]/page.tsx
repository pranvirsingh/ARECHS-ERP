"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { FileDown } from "lucide-react";

const STATUS_MAP: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  draft: "default", issued: "info", advised: "info", utilized: "success", expired: "error", cancelled: "error",
};

interface LC {
  id: string;
  lc_number: string;
  lc_date: string;
  lc_type: string;
  issuing_bank: string;
  advising_bank: string | null;
  beneficiary: string;
  amount: number;
  currency: string;
  expiry_date: string;
  status: string;
  amendment_count: number;
  shipment_id: string | null;
  notes: string | null;
  created_at: string;
}

export default function LcDetailPage() {
  const params = useParams();
  const id = params.id as string;
  const [lc, setLc] = useState<LC | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get(`/api/trade/lc/${id}`)
      .then(async (resp) => { if (resp.ok) setLc(await resp.json()); else setError("Failed to load LC"); })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, [id]);

  if (loading) return <div><PageHeader title="Loading..." breadcrumbs={[{ label: "Trade", href: "/trade" }, { label: "LCs", href: "/trade/lc" }, { label: "..." }]} /><p style={{ color: "var(--text-muted)" }}>Loading LC...</p></div>;
  if (error && !lc) return <div><PageHeader title="Error" breadcrumbs={[{ label: "Trade", href: "/trade" }, { label: "LCs", href: "/trade/lc" }]} /><p style={{ color: "var(--error)" }}>{error}</p></div>;
  if (!lc) return null;

  const fields: [string, string][] = [
    ["LC Number", lc.lc_number],
    ["LC Date", new Date(lc.lc_date).toLocaleDateString()],
    ["Type", lc.lc_type],
    ["Issuing Bank", lc.issuing_bank],
    ["Advising Bank", lc.advising_bank || "N/A"],
    ["Beneficiary", lc.beneficiary],
    ["Amount", `${lc.currency} ${Number(lc.amount).toLocaleString()}`],
    ["Expiry Date", new Date(lc.expiry_date).toLocaleDateString()],
    ["Amendments", String(lc.amendment_count)],
  ];

  return (
    <div>
      <PageHeader
        title={`LC: ${lc.lc_number}`}
        breadcrumbs={[{ label: "Trade", href: "/trade" }, { label: "LCs", href: "/trade/lc" }, { label: lc.lc_number }]}
        actions={
          <div className="flex items-center gap-2">
            <Badge variant={STATUS_MAP[lc.status] || "default"}>{lc.status}</Badge>
            <a href={`/api/trade/lc/${id}/pdf`} target="_blank"
              className="inline-flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium"
              style={{ background: "var(--bg-card)", color: "var(--text-secondary)", border: "1px solid var(--border-primary)" }}>
              <FileDown size={16} /> PDF
            </a>
          </div>
        }
      />

      <Card className="max-w-2xl">
        <CardHeader><CardTitle>LC Details</CardTitle></CardHeader>
        <CardContent>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-3 text-sm">
            {fields.map(([label, value]) => (
              <div key={label}>
                <dt style={{ color: "var(--text-muted)" }}>{label}</dt>
                <dd className="font-medium" style={{ color: "var(--text-primary)" }}>{value}</dd>
              </div>
            ))}
          </dl>
          {lc.notes && (
            <div className="mt-4 pt-4" style={{ borderTop: "1px solid var(--border-primary)" }}>
              <dt className="text-sm mb-1" style={{ color: "var(--text-muted)" }}>Notes</dt>
              <dd className="text-sm" style={{ color: "var(--text-primary)" }}>{lc.notes}</dd>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
