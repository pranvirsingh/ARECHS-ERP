"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";

const inputClass = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors";
const labelClass = "block text-sm font-medium mb-1";

const inputStyles = {
  background: "var(--bg-elevated)",
  borderColor: "var(--border-primary)",
  color: "var(--text-primary)",
};

export default function VendorCreatePage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);

  const [form, setForm] = useState({
    company_name: "",
    vendor_name: "",
    business_type: "",
    vendor_type: "",
    email: "",
    phone: "",
    address: "",
    billing_address: "",
    shipping_address: "",
    state: "",
    country: "",
    gstin: "",
    pan: "",
    bank_name: "",
    bank_account: "",
    ifsc_swift_code: "",
    vendor_category: "",
    contract_validity: "",
    approval_status: "pending",
    iso_certification: "",
    msme_udyam_reg: "",
    contact_name: "",
    contact_email: "",
    contact_phone: "",
  });

  function updateField(field: string, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!form.company_name.trim()) {
      showToast("Company name is required", "warning");
      return;
    }
    setSaving(true);

    try {
      const payload: Record<string, string | null> = {};
      for (const [key, val] of Object.entries(form)) {
        payload[key] = val.trim() || null;
      }
      payload.company_name = form.company_name.trim();

      const resp = await api.post("/api/procurement/vendors", payload);
      if (!resp.ok) {
        const body = await resp.json().catch(() => null);
        throw new Error(body?.detail || "Failed to create vendor");
      }
      showToast("Vendor created successfully", "success");
      router.push("/procurement/vendors");
    } catch (err: unknown) {
      showToast(err instanceof Error ? err.message : "Something went wrong", "error");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Add Vendor"
        subtitle="Register a new supplier in the system."
        breadcrumbs={[
          { label: "Procurement", href: "/procurement" },
          { label: "Vendors", href: "/procurement/vendors" },
          { label: "New" },
        ]}
      />

      <form onSubmit={handleSubmit} className="space-y-6">
        {/* Basic Info */}
        <Card>
          <CardContent className="p-5">
            <h2 className="text-sm font-semibold mb-4" style={{ color: "var(--text-primary)" }}>Basic Information</h2>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Company Name *</label>
                <input type="text" value={form.company_name} onChange={(e) => updateField("company_name", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Vendor Name</label>
                <input type="text" value={form.vendor_name} onChange={(e) => updateField("vendor_name", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Business Type</label>
                <select value={form.business_type} onChange={(e) => updateField("business_type", e.target.value)} className={inputClass} style={inputStyles}>
                  <option value="">Select</option>
                  <option value="manufacturer">Manufacturer</option>
                  <option value="trader">Trader</option>
                  <option value="distributor">Distributor</option>
                  <option value="service_provider">Service Provider</option>
                </select>
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Vendor Type</label>
                <input type="text" value={form.vendor_type} onChange={(e) => updateField("vendor_type", e.target.value)} placeholder="e.g., Domestic, Import" className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Vendor Category</label>
                <select value={form.vendor_category} onChange={(e) => updateField("vendor_category", e.target.value)} className={inputClass} style={inputStyles}>
                  <option value="">Select</option>
                  <option value="raw_material">Raw Material</option>
                  <option value="packing_material">Packing Material</option>
                  <option value="consumable">Consumable</option>
                  <option value="services">Services</option>
                  <option value="capital">Capital</option>
                </select>
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Approval Status</label>
                <select value={form.approval_status} onChange={(e) => updateField("approval_status", e.target.value)} className={inputClass} style={inputStyles}>
                  <option value="pending">Pending</option>
                  <option value="approved">Approved</option>
                  <option value="rejected">Rejected</option>
                  <option value="blacklisted">Blacklisted</option>
                </select>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Contact */}
        <Card>
          <CardContent className="p-5">
            <h2 className="text-sm font-semibold mb-4" style={{ color: "var(--text-primary)" }}>Contact Details</h2>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Contact Person</label>
                <input type="text" value={form.contact_name} onChange={(e) => updateField("contact_name", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Email</label>
                <input type="email" value={form.email} onChange={(e) => updateField("email", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Phone</label>
                <input type="tel" value={form.phone} onChange={(e) => updateField("phone", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Contact Email</label>
                <input type="email" value={form.contact_email} onChange={(e) => updateField("contact_email", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Contact Phone</label>
                <input type="tel" value={form.contact_phone} onChange={(e) => updateField("contact_phone", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Address */}
        <Card>
          <CardContent className="p-5">
            <h2 className="text-sm font-semibold mb-4" style={{ color: "var(--text-primary)" }}>Address</h2>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Address</label>
                <textarea value={form.address} onChange={(e) => updateField("address", e.target.value)} rows={2} className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Billing Address</label>
                <textarea value={form.billing_address} onChange={(e) => updateField("billing_address", e.target.value)} rows={2} className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Shipping Address</label>
                <textarea value={form.shipping_address} onChange={(e) => updateField("shipping_address", e.target.value)} rows={2} className={inputClass} style={inputStyles} />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className={labelClass} style={{ color: "var(--text-muted)" }}>State</label>
                  <input type="text" value={form.state} onChange={(e) => updateField("state", e.target.value)} className={inputClass} style={inputStyles} />
                </div>
                <div>
                  <label className={labelClass} style={{ color: "var(--text-muted)" }}>Country</label>
                  <input type="text" value={form.country} onChange={(e) => updateField("country", e.target.value)} className={inputClass} style={inputStyles} />
                </div>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Statutory & Bank */}
        <Card>
          <CardContent className="p-5">
            <h2 className="text-sm font-semibold mb-4" style={{ color: "var(--text-primary)" }}>Statutory & Bank Details</h2>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>GSTIN</label>
                <input type="text" value={form.gstin} onChange={(e) => updateField("gstin", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>PAN Number</label>
                <input type="text" value={form.pan} onChange={(e) => updateField("pan", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Bank Name</label>
                <input type="text" value={form.bank_name} onChange={(e) => updateField("bank_name", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Account Number</label>
                <input type="text" value={form.bank_account} onChange={(e) => updateField("bank_account", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>IFSC / SWIFT Code</label>
                <input type="text" value={form.ifsc_swift_code} onChange={(e) => updateField("ifsc_swift_code", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Certifications */}
        <Card>
          <CardContent className="p-5">
            <h2 className="text-sm font-semibold mb-4" style={{ color: "var(--text-primary)" }}>Certifications & Compliance</h2>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>ISO Certification</label>
                <input type="text" value={form.iso_certification} onChange={(e) => updateField("iso_certification", e.target.value)} placeholder="e.g., ISO 9001:2015" className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>MSME / Udyam Registration</label>
                <input type="text" value={form.msme_udyam_reg} onChange={(e) => updateField("msme_udyam_reg", e.target.value)} className={inputClass} style={inputStyles} />
              </div>
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>Contract Validity</label>
                <input type="text" value={form.contract_validity} onChange={(e) => updateField("contract_validity", e.target.value)} placeholder="e.g., 2026-12-31" className={inputClass} style={inputStyles} />
              </div>
            </div>
          </CardContent>
        </Card>

        <div className="flex items-center gap-3">
          <button type="submit" disabled={saving} className="px-4 py-2 text-sm font-medium rounded-lg transition-colors disabled:opacity-50" style={{ background: "var(--accent)", color: "#fff" }}>
            {saving ? "Saving..." : "Add Vendor"}
          </button>
          <Link href="/procurement/vendors" className="px-4 py-2 text-sm rounded-lg transition-colors" style={{ color: "var(--text-muted)", background: "var(--bg-elevated)" }}>
            Cancel
          </Link>
        </div>
      </form>
    </div>
  );
}
