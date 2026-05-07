"use client";

import { useEffect, useState } from "react";
import { humanize } from "@/lib/utils";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { DataTable } from "@/components/ui/data-table";
import { showToast } from "@/components/ui/toast";
import { Skeleton } from "@/components/ui/loading";
import { Modal } from "@/components/ui/modal";
import { Building2, ShoppingCart, Star, FileText, Edit } from "lucide-react";

interface VendorDetail {
  id: string;
  company_name: string;
  vendor_name: string | null;
  business_type: string | null;
  vendor_type: string | null;
  vendor_category: string | null;
  approval_status: string | null;
  is_active: boolean;
  email: string | null;
  phone: string | null;
  address: string | null;
  billing_address: string | null;
  shipping_address: string | null;
  state: string | null;
  country: string | null;
  gstin: string | null;
  pan: string | null;
  bank_name: string | null;
  bank_account: string | null;
  ifsc_swift_code: string | null;
  iso_certification: string | null;
  msme_udyam_reg: string | null;
  contract_validity: string | null;
  contact_name: string | null;
  contact_email: string | null;
  contact_phone: string | null;
  created_at: string | null;
  purchase_orders: VendorPO[];
  ratings: VendorRating[];
  documents: VendorDocument[];
}

interface VendorPO {
  id: string;
  po_number: string;
  po_date: string;
  total_amount: string | null;
  status: string;
}

interface VendorRating {
  id: string;
  rating: number;
  category: string | null;
  remark: string | null;
  rated_by: string | null;
  created_at: string | null;
}

interface VendorDocument {
  id: string;
  document_type: string;
  file_path: string;
  uploaded_at: string | null;
}

const APPROVAL_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  approved: "success",
  pending: "warning",
  rejected: "error",
  blacklisted: "error",
};

const PO_STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  draft: "default",
  submitted: "info",
  approved: "success",
  partially_received: "warning",
  completed: "success",
  cancelled: "error",
};

type Tab = "overview" | "po_history" | "ratings" | "documents";

const inputClass = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors";
const labelClass = "block text-sm font-medium mb-1";

export default function VendorDetailPage() {
  const params = useParams();
  const id = params.id as string;

  const [vendor, setVendor] = useState<VendorDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<Tab>("overview");
  const [editModal, setEditModal] = useState(false);
  const [editForm, setEditForm] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    async function load() {
      try {
        const resp = await api.get(`/api/procurement/vendors/${id}`);
        if (resp.ok) {
          const data = await resp.json();
          setVendor(data);
        } else {
          showToast("Failed to load vendor", "error");
        }
      } catch {
        showToast("Failed to load vendor", "error");
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [id]);

  function openEdit() {
    if (!vendor) return;
    setEditForm({
      company_name: vendor.company_name || "",
      vendor_name: vendor.vendor_name || "",
      email: vendor.email || "",
      phone: vendor.phone || "",
      vendor_category: vendor.vendor_category || "",
      approval_status: vendor.approval_status || "",
      address: vendor.address || "",
      state: vendor.state || "",
      country: vendor.country || "",
      gstin: vendor.gstin || "",
      pan: vendor.pan || "",
      iso_certification: vendor.iso_certification || "",
    });
    setEditModal(true);
  }

  async function handleSaveEdit() {
    setSaving(true);
    try {
      const payload: Record<string, string | null> = {};
      for (const [key, val] of Object.entries(editForm)) {
        payload[key] = val.trim() || null;
      }
      payload.company_name = editForm.company_name.trim();
      const resp = await api.put(`/api/procurement/vendors/${id}`, payload);
      if (resp.ok) {
        showToast("Vendor updated", "success");
        setEditModal(false);
        const reloadResp = await api.get(`/api/procurement/vendors/${id}`);
        if (reloadResp.ok) setVendor(await reloadResp.json());
      } else {
        const body = await resp.json().catch(() => null);
        showToast(body?.detail || "Failed to update vendor", "error");
      }
    } catch {
      showToast("Failed to update vendor", "error");
    } finally {
      setSaving(false);
    }
  }

  const tabs: { key: Tab; label: string }[] = [
    { key: "overview", label: "Overview" },
    { key: "po_history", label: "PO History" },
    { key: "ratings", label: "Ratings" },
    { key: "documents", label: "Documents" },
  ];

  const poColumns = [
    {
      key: "po_number",
      label: "PO Number",
      sortable: true,
      render: (row: Record<string, unknown>) => (
        <Link
          href={`/procurement/purchase-orders/${row.id}`}
          className="transition-colors hover:underline"
          style={{ color: "var(--accent)" }}
        >
          {row.po_number as string}
        </Link>
      ),
    },
    { key: "po_date", label: "Date", sortable: true },
    {
      key: "total_amount",
      label: "Amount",
      render: (row: Record<string, unknown>) =>
        row.total_amount != null ? `INR ${Number(row.total_amount).toLocaleString()}` : "\u2014",
    },
    {
      key: "status",
      label: "Status",
      render: (row: Record<string, unknown>) => (
        <Badge variant={PO_STATUS_VARIANT[row.status as string] || "default"}>
          {(row.status as string).replace(/_/g, " ")}
        </Badge>
      ),
    },
  ];

  const ratingColumns = [
    {
      key: "rating",
      label: "Rating",
      render: (row: Record<string, unknown>) => {
        const rating = row.rating as number;
        return (
          <div className="flex items-center gap-1">
            {Array.from({ length: 5 }).map((_, i) => (
              <Star
                key={i}
                size={14}
                style={{ color: i < rating ? "var(--warning)" : "var(--text-faint)" }}
                fill={i < rating ? "var(--warning)" : "none"}
              />
            ))}
            <span className="ml-1 text-xs" style={{ color: "var(--text-muted)" }}>{rating}/5</span>
          </div>
        );
      },
    },
    { key: "category", label: "Category" },
    { key: "remark", label: "Remark" },
    { key: "rated_by", label: "Rated By" },
    {
      key: "created_at",
      label: "Date",
      render: (row: Record<string, unknown>) => (row.created_at as string)?.slice(0, 10) || "\u2014",
    },
  ];

  const inputStyles = {
    background: "var(--bg-elevated)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-8 w-64" />
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {Array.from({ length: 8 }).map((_, i) => <Skeleton key={i} className="h-16" />)}
        </div>
      </div>
    );
  }

  if (!vendor) {
    return (
      <div className="py-16 text-center" style={{ color: "var(--text-muted)" }}>
        Vendor not found.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={vendor.company_name}
        subtitle={vendor.vendor_name ? `Contact: ${vendor.vendor_name}` : undefined}
        breadcrumbs={[
          { label: "Procurement", href: "/procurement" },
          { label: "Vendors", href: "/procurement/vendors" },
          { label: vendor.company_name },
        ]}
        actions={
          <button
            onClick={openEdit}
            className="flex items-center gap-1.5 px-3 py-2 text-sm font-medium rounded-lg transition-colors"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Edit size={14} /> Edit
          </button>
        }
      />

      {/* Tabs */}
      <div className="flex items-center gap-1 border-b" style={{ borderColor: "var(--border-primary)" }}>
        {tabs.map((tab) => (
          <button
            key={tab.key}
            onClick={() => setActiveTab(tab.key)}
            className="px-4 py-2.5 text-sm font-medium transition-colors relative"
            style={{
              color: activeTab === tab.key ? "var(--accent)" : "var(--text-muted)",
            }}
          >
            {tab.label}
            {activeTab === tab.key && (
              <div
                className="absolute bottom-0 left-0 right-0 h-0.5"
                style={{ background: "var(--accent)" }}
              />
            )}
          </button>
        ))}
      </div>

      {/* Tab Content: Overview */}
      {activeTab === "overview" && (
        <div className="space-y-6">
          <Card>
            <CardContent className="p-5">
              <h2 className="text-sm font-semibold mb-4" style={{ color: "var(--text-primary)" }}>Basic Information</h2>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
                <div>
                  <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Approval Status</p>
                  <div className="mt-1">
                    <Badge variant={APPROVAL_VARIANT[vendor.approval_status || ""] || "default"}>
                      {vendor.approval_status || "N/A"}
                    </Badge>
                  </div>
                </div>
                <div>
                  <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Active</p>
                  <div className="mt-1">
                    <Badge variant={vendor.is_active ? "success" : "error"}>
                      {vendor.is_active ? "Yes" : "No"}
                    </Badge>
                  </div>
                </div>
                <div>
                  <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Business Type</p>
                  <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{vendor.business_type?.replace(/_/g, " ") || "\u2014"}</p>
                </div>
                <div>
                  <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Category</p>
                  <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{vendor.vendor_category?.replace(/_/g, " ") || "\u2014"}</p>
                </div>
                <div>
                  <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Email</p>
                  <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{vendor.email || "\u2014"}</p>
                </div>
                <div>
                  <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Phone</p>
                  <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{vendor.phone || "\u2014"}</p>
                </div>
                <div>
                  <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>State</p>
                  <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{vendor.state || "\u2014"}</p>
                </div>
                <div>
                  <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Country</p>
                  <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{vendor.country || "\u2014"}</p>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Addresses */}
          <Card>
            <CardContent className="p-5">
              <h2 className="text-sm font-semibold mb-4" style={{ color: "var(--text-primary)" }}>Addresses</h2>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
                <div>
                  <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Address</p>
                  <p className="mt-1" style={{ color: "var(--text-secondary)" }}>{vendor.address || "\u2014"}</p>
                </div>
                <div>
                  <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Billing Address</p>
                  <p className="mt-1" style={{ color: "var(--text-secondary)" }}>{vendor.billing_address || "\u2014"}</p>
                </div>
                <div>
                  <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Shipping Address</p>
                  <p className="mt-1" style={{ color: "var(--text-secondary)" }}>{vendor.shipping_address || "\u2014"}</p>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Compliance */}
          <Card>
            <CardContent className="p-5">
              <h2 className="text-sm font-semibold mb-4" style={{ color: "var(--text-primary)" }}>Statutory & Compliance</h2>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
                <div>
                  <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>GSTIN</p>
                  <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{vendor.gstin || "\u2014"}</p>
                </div>
                <div>
                  <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>PAN</p>
                  <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{vendor.pan || "\u2014"}</p>
                </div>
                <div>
                  <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Bank</p>
                  <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{vendor.bank_name || "\u2014"}</p>
                </div>
                <div>
                  <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>IFSC/SWIFT</p>
                  <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{vendor.ifsc_swift_code || "\u2014"}</p>
                </div>
                <div>
                  <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>ISO Certification</p>
                  <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{vendor.iso_certification || "\u2014"}</p>
                </div>
                <div>
                  <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>MSME/Udyam</p>
                  <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{vendor.msme_udyam_reg || "\u2014"}</p>
                </div>
                <div>
                  <p className="text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Contract Validity</p>
                  <p className="mt-1 font-medium" style={{ color: "var(--text-primary)" }}>{vendor.contract_validity || "\u2014"}</p>
                </div>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Tab Content: PO History */}
      {activeTab === "po_history" && (
        <DataTable
          columns={poColumns}
          data={(vendor.purchase_orders || [])}
          emptyMessage="No purchase orders with this vendor"
          emptyIcon={ShoppingCart}
        />
      )}

      {/* Tab Content: Ratings */}
      {activeTab === "ratings" && (
        <DataTable
          columns={ratingColumns}
          data={(vendor.ratings || [])}
          emptyMessage="No ratings yet"
          emptyIcon={Star}
        />
      )}

      {/* Tab Content: Documents */}
      {activeTab === "documents" && (
        <>
          {(!vendor.documents || vendor.documents.length === 0) ? (
            <Card>
              <CardContent className="p-5">
                <div className="py-12 text-center" style={{ color: "var(--text-muted)" }}>
                  <FileText size={48} className="mx-auto mb-3" style={{ color: "var(--text-faint)" }} />
                  <p>No documents uploaded</p>
                </div>
              </CardContent>
            </Card>
          ) : (
            <Card>
              <CardContent className="p-5">
                <div className="space-y-2">
                  {vendor.documents.map((doc) => (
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
                        className="text-xs transition-colors hover:underline"
                        style={{ color: "var(--accent)" }}
                      >
                        Open
                      </a>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          )}
        </>
      )}

      {/* Edit Modal */}
      <Modal
        open={editModal}
        onClose={() => setEditModal(false)}
        title="Edit Vendor"
        size="lg"
        footer={
          <>
            <button
              onClick={() => setEditModal(false)}
              className="px-3 py-2 text-sm rounded-lg transition-colors"
              style={{ color: "var(--text-muted)", background: "var(--bg-elevated)" }}
            >
              Cancel
            </button>
            <button
              onClick={handleSaveEdit}
              disabled={saving}
              className="px-3 py-2 text-sm font-medium rounded-lg transition-colors disabled:opacity-50"
              style={{ background: "var(--accent)", color: "#fff" }}
            >
              {saving ? "Saving..." : "Save Changes"}
            </button>
          </>
        }
      >
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {[
            { key: "company_name", label: "Company Name" },
            { key: "vendor_name", label: "Vendor Name" },
            { key: "email", label: "Email" },
            { key: "phone", label: "Phone" },
            { key: "vendor_category", label: "Category" },
            { key: "approval_status", label: "Approval Status" },
            { key: "address", label: "Address" },
            { key: "state", label: "State" },
            { key: "country", label: "Country" },
            { key: "gstin", label: "GSTIN" },
            { key: "pan", label: "PAN" },
            { key: "iso_certification", label: "ISO Certification" },
          ].map((field) => (
            <div key={field.key}>
              <label className={labelClass} style={{ color: "var(--text-muted)" }}>{field.label}</label>
              <input
                type="text"
                value={editForm[field.key] || ""}
                onChange={(e) => setEditForm({ ...editForm, [field.key]: e.target.value })}
                className={inputClass}
                style={inputStyles}
              />
            </div>
          ))}
        </div>
      </Modal>
    </div>
  );
}
