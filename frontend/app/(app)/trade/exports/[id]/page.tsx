"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { FileDown } from "lucide-react";

const STATUS_MAP: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  draft: "default", in_progress: "info", shipped: "info", completed: "success", cancelled: "error",
};

interface ExportShipment {
  id: string;
  export_number: string;
  export_date: string;
  buyer_name: string;
  buyer_country: string | null;
  product_description: string;
  quantity: number;
  quantity_unit: string | null;
  value: number;
  currency: string;
  incoterm: string | null;
  shipping_bill_number: string | null;
  bl_number: string | null;
  port_of_loading: string | null;
  port_of_discharge: string | null;
  hts_code: string | null;
  hsn_code: string | null;
  duty_drawback_claimed: boolean;
  status: string;
  created_at: string;
}

export default function ExportShipmentDetailPage() {
  const params = useParams();
  const id = params.id as string;
  const [shipment, setShipment] = useState<ExportShipment | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .get(`/api/trade/exports/${id}`)
      .then(async (resp) => {
        if (resp.ok) setShipment(await resp.json());
        else setError("Failed to load export shipment");
      })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, [id]);

  if (loading) {
    return (
      <div>
        <PageHeader title="Loading..." breadcrumbs={[{ label: "Trade", href: "/trade" }, { label: "Exports", href: "/trade/exports" }, { label: "..." }]} />
        <p style={{ color: "var(--text-muted)" }}>Loading export shipment...</p>
      </div>
    );
  }
  if (error && !shipment) {
    return (
      <div>
        <PageHeader title="Error" breadcrumbs={[{ label: "Trade", href: "/trade" }, { label: "Exports", href: "/trade/exports" }]} />
        <p style={{ color: "var(--error)" }}>{error}</p>
      </div>
    );
  }
  if (!shipment) return null;

  const fields: [string, string][] = [
    ["Export Number", shipment.export_number],
    ["Export Date", new Date(shipment.export_date).toLocaleDateString()],
    ["Buyer", shipment.buyer_name],
    ["Country", shipment.buyer_country || "N/A"],
    ["Product", shipment.product_description],
    ["Quantity", `${shipment.quantity} ${shipment.quantity_unit || ""}`],
    ["Value", `${shipment.currency} ${Number(shipment.value).toLocaleString()}`],
    ["Incoterm", shipment.incoterm || "N/A"],
    ["Shipping Bill", shipment.shipping_bill_number || "N/A"],
    ["BL Number", shipment.bl_number || "N/A"],
    ["Port of Loading", shipment.port_of_loading || "N/A"],
    ["Port of Discharge", shipment.port_of_discharge || "N/A"],
    ["HTS Code", shipment.hts_code || "N/A"],
    ["HSN Code", shipment.hsn_code || "N/A"],
    ["Duty Drawback", shipment.duty_drawback_claimed ? "Claimed" : "Not Claimed"],
  ];

  return (
    <div>
      <PageHeader
        title={`Export: ${shipment.export_number}`}
        breadcrumbs={[{ label: "Trade", href: "/trade" }, { label: "Exports", href: "/trade/exports" }, { label: shipment.export_number }]}
        actions={
          <div className="flex items-center gap-2">
            <Badge variant={STATUS_MAP[shipment.status] || "default"}>{shipment.status?.replace(/_/g, " ")}</Badge>
            <a href={`/api/trade/exports/${id}/pdf`} target="_blank"
              className="inline-flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium"
              style={{ background: "var(--bg-card)", color: "var(--text-secondary)", border: "1px solid var(--border-primary)" }}>
              <FileDown size={16} /> PDF
            </a>
          </div>
        }
      />

      <Card className="max-w-2xl">
        <CardHeader><CardTitle>Shipment Details</CardTitle></CardHeader>
        <CardContent>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-3 text-sm">
            {fields.map(([label, value]) => (
              <div key={label}>
                <dt style={{ color: "var(--text-muted)" }}>{label}</dt>
                <dd className="font-medium" style={{ color: "var(--text-primary)" }}>{value}</dd>
              </div>
            ))}
          </dl>
        </CardContent>
      </Card>
    </div>
  );
}
