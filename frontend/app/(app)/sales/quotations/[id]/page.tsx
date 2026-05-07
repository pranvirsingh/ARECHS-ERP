"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { KpiCard } from "@/components/ui/kpi-card";
import { DataTable, Column } from "@/components/ui/data-table";
import { StatusTimeline } from "@/components/ui/status-timeline";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/loading";
import { showToast } from "@/components/ui/toast";
import { FileText, Send, DollarSign, CalendarCheck } from "lucide-react";

interface QuotationDetail {
  id: string; quotation_number: string; enquiry_id: string | null;
  enquiry_subject: string | null; company: string | null; contact_name: string | null;
  status: string; total_amount: number; currency: string; valid_until: string | null;
  payment_terms: string | null; delivery_terms: string | null; notes: string | null;
  sent_at: string | null; accepted_at: string | null; rejected_at: string | null;
  created_at: string;
}

interface LineItem {
  id: string; product_name: string; description: string | null;
  quantity: number; unit: string; unit_price: number; discount_percent: number;
  line_total: number;
}

const STATUS_STEPS = ["draft", "sent", "accepted"];

const STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  draft: "default", sent: "info", accepted: "success", rejected: "error", expired: "warning",
};

export default function QuotationDetailPage() {
  const params = useParams();
  const quoteId = params.id as string;
  const [quote, setQuote] = useState<QuotationDetail | null>(null);
  const [items, setItems] = useState<LineItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);

  useEffect(() => {
    Promise.all([
      api.get(`/api/sales/quotations/${quoteId}`),
      api.get(`/api/sales/quotations/${quoteId}/items`),
    ])
      .then(async ([qResp, iResp]) => {
        if (qResp.ok) setQuote(await qResp.json());
        if (iResp.ok) setItems(await iResp.json());
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [quoteId]);

  async function sendQuote() {
    setSending(true);
    try {
      const resp = await api.post(`/api/sales/quotations/${quoteId}/send`, {});
      if (resp.ok) {
        setQuote((prev) => prev ? { ...prev, status: "sent", sent_at: new Date().toISOString() } : prev);
        showToast("Quotation sent", "success");
      } else {
        showToast("Failed to send", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setSending(false);
    }
  }

  if (loading) return <div><Skeleton className="h-8 w-64 mb-2" /><Skeleton className="h-4 w-48 mb-6" /><Skeleton className="h-80 w-full" /></div>;
  if (!quote) return <EmptyState title="Quotation not found" />;

  const currentIdx = STATUS_STEPS.indexOf(quote.status);
  const timelineSteps = STATUS_STEPS.map((step, i) => ({
    label: step.charAt(0).toUpperCase() + step.slice(1),
    status: (i < currentIdx ? "completed" : i === currentIdx ? "active" : "pending") as "completed" | "active" | "pending",
  }));

  const itemColumns: Column[] = [
    { key: "product_name", label: "Product" },
    { key: "description", label: "Description" },
    { key: "quantity", label: "Qty", render: (row: LineItem) => `${row.quantity} ${row.unit}` },
    { key: "unit_price", label: "Unit Price", render: (row: LineItem) => row.unit_price.toLocaleString("en-IN", { style: "currency", currency: quote.currency, maximumFractionDigits: 2 }) },
    { key: "discount_percent", label: "Disc %", render: (row: LineItem) => row.discount_percent > 0 ? `${row.discount_percent}%` : null },
    { key: "line_total", label: "Total", render: (row: LineItem) => row.line_total.toLocaleString("en-IN", { style: "currency", currency: quote.currency, maximumFractionDigits: 0 }) },
  ];

  return (
    <div>
      <PageHeader
        title={quote.quotation_number}
        subtitle={`${quote.company || "No company"} \u00B7 ${new Date(quote.created_at).toLocaleDateString()}`}
        breadcrumbs={[
          { label: "Sales", href: "/sales" },
          { label: "Quotations", href: "/sales/quotations" },
          { label: quote.quotation_number },
        ]}
        actions={
          <div className="flex gap-2">
            <Badge variant={STATUS_VARIANT[quote.status] || "default"}>{quote.status}</Badge>
            {quote.status === "draft" && (
              <button
                onClick={sendQuote}
                disabled={sending}
                className="inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium text-white disabled:opacity-50 transition-colors duration-150"
                style={{ background: "var(--accent)" }}
              >
                <Send size={16} /> {sending ? "Sending..." : "Send Quote"}
              </button>
            )}
          </div>
        }
      />

      {/* Status Timeline */}
      <Card className="mb-6">
        <CardContent className="py-6">
          <StatusTimeline steps={timelineSteps} />
          {quote.status === "rejected" && (
            <div className="mt-3 text-center"><Badge variant="error">Rejected</Badge></div>
          )}
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
        <KpiCard title="Total Amount" value={quote.total_amount.toLocaleString("en-IN", { style: "currency", currency: quote.currency, maximumFractionDigits: 0 })} icon={DollarSign} />
        <KpiCard title="Valid Until" value={quote.valid_until ? new Date(quote.valid_until).toLocaleDateString() : "N/A"} icon={CalendarCheck} />
        <KpiCard title="Line Items" value={items.length} icon={FileText} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card>
          <CardHeader><CardTitle>Quote Details</CardTitle></CardHeader>
          <CardContent>
            <dl className="space-y-3 text-sm">
              {[
                { label: "Contact", value: quote.contact_name },
                { label: "Payment Terms", value: quote.payment_terms },
                { label: "Delivery Terms", value: quote.delivery_terms },
                ...(quote.enquiry_subject ? [{ label: "Enquiry", value: quote.enquiry_subject }] : []),
                ...(quote.sent_at ? [{ label: "Sent At", value: new Date(quote.sent_at).toLocaleString() }] : []),
                ...(quote.accepted_at ? [{ label: "Accepted At", value: new Date(quote.accepted_at).toLocaleString() }] : []),
              ].map(({ label, value }) => (
                <div key={label}>
                  <dt style={{ color: "var(--text-muted)" }}>{label}</dt>
                  <dd style={{ color: "var(--text-primary)" }}>{value || "\u2014"}</dd>
                </div>
              ))}
            </dl>
            {quote.notes && (
              <div className="mt-4 pt-4 border-t" style={{ borderColor: "var(--border-primary)" }}>
                <p className="text-sm mb-1" style={{ color: "var(--text-muted)" }}>Notes</p>
                <p className="text-sm whitespace-pre-wrap" style={{ color: "var(--text-secondary)" }}>{quote.notes}</p>
              </div>
            )}
          </CardContent>
        </Card>

        <div className="lg:col-span-2">
          <Card>
            <CardHeader><CardTitle>Line Items</CardTitle></CardHeader>
            <CardContent className="p-0">
              <DataTable columns={itemColumns} data={items} emptyMessage="No line items" emptyIcon={FileText} />
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
