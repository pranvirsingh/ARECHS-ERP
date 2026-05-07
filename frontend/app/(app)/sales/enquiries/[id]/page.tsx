"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { DataTable, Column } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/loading";
import { Package, CalendarCheck } from "lucide-react";

interface EnquiryDetail {
  id: string; subject: string; company: string | null; contact_id: string | null;
  contact_name: string | null; status: string; priority: string; source: string | null;
  business_unit: string | null; assigned_to_name: string | null; taken_by_name: string | null;
  notes: string | null; next_follow_up: string | null; created_at: string;
}

interface ProductRequirement {
  id: string; category: string; sub_category: string | null; product: string;
  quantity: string | null; unit: string | null; notes: string | null;
}

interface FollowUpEntry {
  id: string; note: string; follow_up_date: string;
  created_by_name: string | null; created_at: string;
}

const STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  open: "info", in_progress: "warning", quoted: "default", won: "success", lost: "error", closed: "default",
};

export default function EnquiryDetailPage() {
  const params = useParams();
  const enquiryId = params.id as string;
  const [enquiry, setEnquiry] = useState<EnquiryDetail | null>(null);
  const [products, setProducts] = useState<ProductRequirement[]>([]);
  const [followUps, setFollowUps] = useState<FollowUpEntry[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      api.get(`/api/sales/enquiries/${enquiryId}`),
      api.get(`/api/sales/enquiries/${enquiryId}/products`),
      api.get(`/api/sales/enquiries/${enquiryId}/follow-ups`),
    ])
      .then(async ([eResp, pResp, fResp]) => {
        if (eResp.ok) setEnquiry(await eResp.json());
        if (pResp.ok) setProducts(await pResp.json());
        if (fResp.ok) setFollowUps(await fResp.json());
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [enquiryId]);

  if (loading) {
    return <div><Skeleton className="h-8 w-64 mb-2" /><Skeleton className="h-4 w-48 mb-6" /><div className="grid grid-cols-1 lg:grid-cols-3 gap-6"><Skeleton className="h-80" /><Skeleton className="h-80 lg:col-span-2" /></div></div>;
  }
  if (!enquiry) return <EmptyState title="Enquiry not found" />;

  const productColumns: Column[] = [
    { key: "category", label: "Category" },
    { key: "sub_category", label: "Sub-Category" },
    { key: "product", label: "Product" },
    { key: "quantity", label: "Qty", render: (row: ProductRequirement) => row.quantity ? `${row.quantity} ${row.unit || ""}`.trim() : null },
    { key: "notes", label: "Notes" },
  ];

  return (
    <div>
      <PageHeader
        title={enquiry.subject}
        subtitle={`${enquiry.company || "No company"} \u00B7 ${new Date(enquiry.created_at).toLocaleDateString()}`}
        breadcrumbs={[
          { label: "Sales", href: "/sales" },
          { label: "Enquiries", href: "/sales/enquiries" },
          { label: enquiry.subject },
        ]}
        actions={
          <div className="flex gap-2">
            <Badge variant={STATUS_VARIANT[enquiry.status] || "default"}>{enquiry.status}</Badge>
            <Badge variant={enquiry.priority === "high" ? "error" : enquiry.priority === "medium" ? "warning" : "default"}>{enquiry.priority}</Badge>
          </div>
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card>
          <CardHeader><CardTitle>Enquiry Details</CardTitle></CardHeader>
          <CardContent>
            <dl className="space-y-3 text-sm">
              {[
                { label: "Source", value: enquiry.source },
                { label: "Business Unit", value: enquiry.business_unit },
                { label: "Contact", value: enquiry.contact_name, href: enquiry.contact_id ? `/sales/contacts/${enquiry.contact_id}` : undefined },
                { label: "Taken By", value: enquiry.taken_by_name },
                { label: "Assigned To", value: enquiry.assigned_to_name || "Unassigned" },
                { label: "Next Follow-up", value: enquiry.next_follow_up ? new Date(enquiry.next_follow_up).toLocaleDateString() : null },
              ].map(({ label, value, href }) => (
                <div key={label}>
                  <dt style={{ color: "var(--text-muted)" }}>{label}</dt>
                  <dd style={{ color: "var(--text-primary)" }}>
                    {href ? <Link href={href} style={{ color: "var(--accent)" }}>{value}</Link> : (value || "\u2014")}
                  </dd>
                </div>
              ))}
            </dl>
            {enquiry.notes && (
              <div className="mt-4 pt-4 border-t" style={{ borderColor: "var(--border-primary)" }}>
                <p className="text-sm mb-1" style={{ color: "var(--text-muted)" }}>Notes</p>
                <p className="text-sm whitespace-pre-wrap" style={{ color: "var(--text-secondary)" }}>{enquiry.notes}</p>
              </div>
            )}
          </CardContent>
        </Card>

        <div className="lg:col-span-2 space-y-6">
          <Card>
            <CardHeader><CardTitle>Product Requirements</CardTitle></CardHeader>
            <CardContent className="p-0">
              <DataTable columns={productColumns} data={products} emptyMessage="No product requirements added" emptyIcon={Package} />
            </CardContent>
          </Card>

          <Card>
            <CardHeader><CardTitle>Follow-up History</CardTitle></CardHeader>
            <CardContent>
              {followUps.length === 0 ? (
                <EmptyState icon={CalendarCheck} title="No follow-ups recorded" className="py-6" />
              ) : (
                <div className="space-y-4">
                  {followUps.map((f) => (
                    <div key={f.id} className="flex gap-3">
                      <div className="flex-shrink-0 w-2 h-2 mt-2 rounded-full" style={{ background: "var(--accent)" }} />
                      <div>
                        <p className="text-sm" style={{ color: "var(--text-primary)" }}>{f.note}</p>
                        <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
                          {new Date(f.follow_up_date).toLocaleDateString()}
                          {f.created_by_name && ` by ${f.created_by_name}`}
                        </p>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
