"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { StatusTimeline } from "@/components/ui/status-timeline";
import { showToast } from "@/components/ui/toast";
import { FileDown, ChevronRight } from "lucide-react";

const STEP_LABELS: Record<number, string> = {
  1: "Draft LC Application",
  2: "Supplier Approved LC",
  3: "Transmitted LC Copy",
  4: "Supplier Confirmation",
  5: "Shipment Details",
  6: "Document Retired",
  7: "ADC/NOC",
  8: "Filed BE",
  9: "Duty Payment Challan",
  10: "DO Collection",
  11: "Shipping Bill + Transport",
  12: "Container Return",
  13: "Invoicing/Destuffing",
  14: "Bond Consignment",
  15: "Pending Bond",
  16: "Pending Ex-Bond",
};

const STEP_ROLES: Record<number, string> = {
  1: "Accounts", 2: "Imports", 3: "Imports", 4: "Imports",
  5: "Logistics", 6: "Accounts", 7: "Customs", 8: "CHA",
  9: "Accounts", 10: "Logistics", 11: "Logistics", 12: "Logistics",
  13: "Warehouse", 14: "Accounts", 15: "Accounts", 16: "Accounts",
};

const STATUS_MAP: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  draft: "default",
  in_progress: "info",
  completed: "success",
  cancelled: "error",
};

interface ImportShipment {
  id: string;
  po_number: string;
  po_date: string;
  vendor_name: string;
  product_description: string;
  vendor_sales_contact: string | null;
  quantity: number;
  quantity_unit: string | null;
  value: number;
  currency: string;
  payment_term: string | null;
  incoterm: string | null;
  high_seas_sale: boolean;
  status: string;
  current_step: number;
  created_at: string;
}

export default function ImportShipmentDetailPage() {
  const params = useParams();
  const id = params.id as string;
  const [shipment, setShipment] = useState<ImportShipment | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [advancing, setAdvancing] = useState(false);

  function loadShipment() {
    api
      .get(`/api/trade/imports/${id}`)
      .then(async (resp) => {
        if (resp.ok) setShipment(await resp.json());
        else setError("Failed to load shipment");
      })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    loadShipment();
  }, [id]);

  async function advanceStep() {
    if (!shipment) return;
    setAdvancing(true);
    try {
      const resp = await api.patch(`/api/trade/imports/${id}/step`, {
        step: shipment.current_step,
      });
      if (resp.ok) {
        setShipment(await resp.json());
        showToast(`Step ${shipment.current_step} completed`, "success");
      } else {
        const err = await resp.json().catch(() => null);
        setError(err?.detail || "Failed to advance step");
      }
    } catch {
      setError("Connection error");
    } finally {
      setAdvancing(false);
    }
  }

  if (loading) {
    return (
      <div>
        <PageHeader title="Loading..." breadcrumbs={[{ label: "Trade", href: "/trade" }, { label: "Imports", href: "/trade/imports" }, { label: "..." }]} />
        <p style={{ color: "var(--text-muted)" }}>Loading shipment...</p>
      </div>
    );
  }

  if (error && !shipment) {
    return (
      <div>
        <PageHeader title="Error" breadcrumbs={[{ label: "Trade", href: "/trade" }, { label: "Imports", href: "/trade/imports" }]} />
        <p style={{ color: "var(--error)" }}>{error}</p>
      </div>
    );
  }

  if (!shipment) return null;

  const timelineSteps = Array.from({ length: 16 }, (_, i) => i + 1).map((step) => ({
    label: STEP_LABELS[step],
    status: (step < shipment.current_step
      ? "completed"
      : step === shipment.current_step
        ? "active"
        : "pending") as "completed" | "active" | "pending",
  }));

  const detailFields: [string, string][] = [
    ["PO Date", new Date(shipment.po_date).toLocaleDateString()],
    ["Vendor", shipment.vendor_name],
    ["Product", shipment.product_description],
    ["Quantity", `${shipment.quantity} ${shipment.quantity_unit || ""}`],
    ["Value", `${shipment.currency} ${Number(shipment.value).toLocaleString()}`],
    ["Incoterm", shipment.incoterm || "N/A"],
    ["Payment Term", shipment.payment_term || "N/A"],
    ["High Seas Sale", shipment.high_seas_sale ? "Yes" : "No"],
  ];

  const canAdvance =
    shipment.current_step <= 16 &&
    shipment.status !== "completed" &&
    shipment.status !== "cancelled";

  return (
    <div>
      <PageHeader
        title={`Import: ${shipment.po_number}`}
        breadcrumbs={[
          { label: "Trade", href: "/trade" },
          { label: "Imports", href: "/trade/imports" },
          { label: shipment.po_number },
        ]}
        actions={
          <div className="flex items-center gap-2">
            <Badge variant={STATUS_MAP[shipment.status] || "default"}>
              {shipment.status?.replace(/_/g, " ")}
            </Badge>
            <a
              href={`/api/trade/imports/${id}/pdf`}
              target="_blank"
              className="inline-flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium transition-colors duration-150"
              style={{
                background: "var(--bg-card)",
                color: "var(--text-secondary)",
                border: "1px solid var(--border-primary)",
              }}
            >
              <FileDown size={16} />
              PDF
            </a>
          </div>
        }
      />

      {error && (
        <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>
          {error}
        </p>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card>
          <CardHeader>
            <CardTitle>Shipment Details</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="space-y-3 text-sm">
              {detailFields.map(([label, value]) => (
                <div key={label} className="flex justify-between">
                  <dt style={{ color: "var(--text-muted)" }}>{label}</dt>
                  <dd className="font-medium" style={{ color: "var(--text-primary)" }}>
                    {value}
                  </dd>
                </div>
              ))}
            </dl>
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <div className="flex items-center justify-between w-full">
              <CardTitle>
                Workflow Progress (Step {shipment.current_step} / 16)
              </CardTitle>
              {canAdvance && (
                <button
                  onClick={advanceStep}
                  disabled={advancing}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors duration-150 disabled:opacity-50"
                  style={{ background: "var(--accent)", color: "#ffffff" }}
                >
                  {advancing ? "Advancing..." : `Complete Step ${shipment.current_step}`}
                  <ChevronRight size={14} />
                </button>
              )}
            </div>
          </CardHeader>
          <CardContent>
            <div className="space-y-2">
              {Array.from({ length: 16 }, (_, i) => i + 1).map((step) => {
                const isDone = step < shipment.current_step;
                const isCurrent = step === shipment.current_step;

                let bg = "var(--bg-elevated)";
                let border = "var(--border-primary)";
                let dotBg = "var(--text-faint)";
                let textCol = "var(--text-muted)";
                let nameCol = "var(--text-muted)";

                if (isDone) {
                  bg = "var(--success-bg)";
                  border = "var(--success)";
                  dotBg = "var(--success)";
                  textCol = "var(--success)";
                  nameCol = "var(--text-primary)";
                } else if (isCurrent) {
                  bg = "var(--info-bg)";
                  border = "var(--info)";
                  dotBg = "var(--info)";
                  textCol = "var(--info)";
                  nameCol = "var(--text-primary)";
                }

                return (
                  <div
                    key={step}
                    className="flex items-center gap-3 px-3 py-2 rounded-lg border"
                    style={{ background: bg, borderColor: border }}
                  >
                    <div
                      className="w-2.5 h-2.5 rounded-full flex-shrink-0"
                      style={{ background: dotBg }}
                    />
                    <span
                      className="text-sm font-medium w-6"
                      style={{ color: textCol }}
                    >
                      {step}
                    </span>
                    <span className="text-sm flex-1" style={{ color: nameCol }}>
                      {STEP_LABELS[step]}
                    </span>
                    <span className="text-xs" style={{ color: "var(--text-muted)" }}>
                      {STEP_ROLES[step]}
                    </span>
                    <span className="text-xs font-medium" style={{ color: textCol }}>
                      {isDone ? "Done" : isCurrent ? "Current" : "Pending"}
                    </span>
                  </div>
                );
              })}
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
