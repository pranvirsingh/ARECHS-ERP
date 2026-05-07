"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { DataTable } from "@/components/ui/data-table";
import { showToast } from "@/components/ui/toast";
import { Skeleton } from "@/components/ui/loading";
import { Package, ClipboardCheck, Search, FileText, ExternalLink } from "lucide-react";

interface GRNDetail {
  id: string;
  grn_number: string;
  purchase_order_id: string;
  po_number: string | null;
  receipt_date: string;
  inspection_status: string;
  quantity: string;
  transporter_name: string | null;
  vehicle_no: string | null;
  lr_no: string | null;
  invoice_number: string | null;
  invoice_date: string | null;
  stores_person: string | null;
  material_category: string | null;
  created_at: string | null;
  items: GRNItem[];
  documents: GRNDocument[];
}

interface GRNItem {
  id: string;
  item_name: string;
  po_qty: number | null;
  received_qty: number | null;
  accepted_qty: number | null;
  uom: string | null;
  imi_number: string | null;
  lot_number: string | null;
}

interface GRNDocument {
  id: string;
  document_type: string;
  file_path: string;
  uploaded_at: string | null;
}

const STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  pending: "warning",
  inspected: "info",
  accepted: "success",
  rejected: "error",
};

export default function GRNDetailPage() {
  const params = useParams();
  const id = params.id as string;

  const [grn, setGrn] = useState<GRNDetail | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      try {
        const resp = await api.get(`/api/procurement/grn/${id}`);
        if (resp.ok) {
          setGrn(await resp.json());
        } else {
          showToast("Failed to load GRN", "error");
        }
      } catch {
        showToast("Failed to load GRN", "error");
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [id]);

  const itemColumns = [
    { key: "item_name", label: "Item Name", sortable: true },
    { key: "po_qty", label: "PO Qty", sortable: true, render: (row: Record<string, unknown>) => row.po_qty ?? "\u2014" },
    { key: "received_qty", label: "Received Qty", sortable: true, render: (row: Record<string, unknown>) => row.received_qty ?? "\u2014" },
    { key: "accepted_qty", label: "Accepted Qty", render: (row: Record<string, unknown>) => row.accepted_qty ?? "\u2014" },
    { key: "uom", label: "UOM" },
    { key: "imi_number", label: "IMI No." },
    { key: "lot_number", label: "Lot No." },
  ];

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-4 w-96" />
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {Array.from({ length: 8 }).map((_, i) => <Skeleton key={i} className="h-16" />)}
        </div>
      </div>
    );
  }

  if (!grn) {
    return (
      <div className="py-16 text-center" style={{ color: "var(--text-muted)" }}>
        GRN not found.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={`GRN ${grn.grn_number}`}
        subtitle={`Receipt Date: ${grn.receipt_date}`}
        breadcrumbs={[
          { label: "Procurement", href: "/procurement" },
          { label: "GRN", href: "/procurement/grn" },
          { label: grn.grn_number },
        ]}
        actions={
          <div className="flex items-center gap-2">
            <Link
              href={`/procurement/grn/${id}/inspection`}
              className="flex items-center gap-1.5 px-3 py-2 text-sm font-medium rounded-lg transition-colors"
              style={{ background: "var(--info-bg)", color: "var(--info)" }}
            >
              <Search size={14} /> QC Inspection
            </Link>
            <Link
              href={`/procurement/grn/${id}/acceptance`}
              className="flex items-center gap-1.5 px-3 py-2 text-sm font-medium rounded-lg transition-colors"
              style={{ background: "var(--success-bg)", color: "var(--success)" }}
            >
              <ClipboardCheck size={14} /> Acceptance
            </Link>
          </div>
        }
      />

      {/* Info Grid */}
      <Card>
        <CardContent className="p-5">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Inspection Status</p>
              <div className="mt-1">
                <Badge variant={STATUS_VARIANT[grn.inspection_status] || "default"}>
                  {grn.inspection_status}
                </Badge>
              </div>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>PO Number</p>
              {grn.purchase_order_id ? (
                <Link
                  href={`/procurement/purchase-orders/${grn.purchase_order_id}`}
                  className="mt-1 inline-block text-sm font-medium transition-colors hover:underline"
                  style={{ color: "var(--accent)" }}
                >
                  {grn.po_number || "View PO"}
                </Link>
              ) : (
                <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{"\u2014"}</p>
              )}
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Total Qty</p>
              <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{grn.quantity}</p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Material Category</p>
              <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{grn.material_category?.replace(/_/g, " ") || "\u2014"}</p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Transporter</p>
              <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{grn.transporter_name || "\u2014"}</p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Vehicle No.</p>
              <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{grn.vehicle_no || "\u2014"}</p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Invoice No.</p>
              <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{grn.invoice_number || "\u2014"}</p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Invoice Date</p>
              <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{grn.invoice_date || "\u2014"}</p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>LR No.</p>
              <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{grn.lr_no || "\u2014"}</p>
            </div>
            <div>
              <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Stores Person</p>
              <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{grn.stores_person || "\u2014"}</p>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Items */}
      <div>
        <h2 className="text-sm font-semibold mb-3" style={{ color: "var(--text-primary)" }}>GRN Items</h2>
        <DataTable
          columns={itemColumns}
          data={(grn.items || [])}
          emptyMessage="No items"
          emptyIcon={Package}
        />
      </div>

      {/* Documents */}
      {grn.documents && grn.documents.length > 0 && (
        <Card>
          <CardContent className="p-5">
            <h2 className="text-sm font-semibold mb-3" style={{ color: "var(--text-primary)" }}>Attachments</h2>
            <div className="space-y-2">
              {grn.documents.map((doc) => (
                <div
                  key={doc.id}
                  className="flex items-center gap-3 p-3 rounded-lg"
                  style={{ background: "var(--bg-elevated)" }}
                >
                  <FileText size={16} style={{ color: "var(--text-muted)" }} />
                  <span className="text-sm font-medium flex-1" style={{ color: "var(--text-primary)" }}>
                    {doc.document_type}
                  </span>
                  {doc.uploaded_at && (
                    <span className="text-xs" style={{ color: "var(--text-muted)" }}>
                      {doc.uploaded_at.slice(0, 10)}
                    </span>
                  )}
                  <a
                    href={doc.file_path}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="flex items-center gap-1 text-xs transition-colors hover:underline"
                    style={{ color: "var(--accent)" }}
                  >
                    <ExternalLink size={12} /> Open
                  </a>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
