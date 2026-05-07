"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Badge } from "@/components/ui/badge";
import { DataTable } from "@/components/ui/data-table";
import { humanize } from "@/lib/utils";
import { Plus, Search, Building2 } from "lucide-react";

interface Vendor {
  id: string;
  company_name: string;
  vendor_name: string | null;
  email: string | null;
  phone: string | null;
  vendor_category: string | null;
  approval_status: string | null;
  is_active: boolean;
  business_type: string | null;
  state: string | null;
  country: string | null;
}

const APPROVAL_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  approved: "success",
  pending: "warning",
  rejected: "error",
  blacklisted: "error",
};

const CATEGORY_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  raw_material: "info",
  packing_material: "default",
  consumable: "warning",
  services: "success",
  capital: "outline",
};

export default function VendorsListPage() {
  const router = useRouter();
  const [vendors, setVendors] = useState<Vendor[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    async function load() {
      setLoading(true);
      setError("");
      try {
        const resp = await api.get("/api/procurement/vendors");
        if (resp.ok) {
          setVendors(unwrapList<Vendor>(await resp.json()));
        } else {
          setError("Failed to load vendors");
        }
      } catch {
        setError("Failed to load vendors. Please check your connection and try again.");
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  const filtered = search
    ? vendors.filter(
        (v) =>
          v.company_name.toLowerCase().includes(search.toLowerCase()) ||
          (v.vendor_name && v.vendor_name.toLowerCase().includes(search.toLowerCase()))
      )
    : vendors;

  const columns = [
    {
      key: "company_name",
      label: "Company Name",
      sortable: true,
      render: (row: Record<string, unknown>) => (
        <Link href={`/procurement/vendors/${row.id}`} className="transition-colors hover:underline" style={{ color: "var(--accent)" }}>
          {row.company_name as string}
        </Link>
      ),
    },
    { key: "vendor_name", label: "Contact Person" },
    { key: "email", label: "Email" },
    { key: "phone", label: "Phone" },
    {
      key: "vendor_category",
      label: "Category",
      render: (row: Record<string, unknown>) =>
        row.vendor_category ? (
          <Badge variant={CATEGORY_VARIANT[row.vendor_category as string] || "default"}>
            {humanize(row.vendor_category as string)}
          </Badge>
        ) : "\u2014",
    },
    {
      key: "approval_status",
      label: "Approval",
      render: (row: Record<string, unknown>) =>
        row.approval_status ? (
          <Badge variant={APPROVAL_VARIANT[row.approval_status as string] || "default"}>
            {humanize(row.approval_status as string)}
          </Badge>
        ) : "\u2014",
    },
    {
      key: "is_active",
      label: "Active",
      render: (row: Record<string, unknown>) => (
        <Badge variant={row.is_active ? "success" : "error"}>
          {row.is_active ? "Yes" : "No"}
        </Badge>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Vendors"
        subtitle="Manage supplier information and approvals."
        breadcrumbs={[
          { label: "Procurement", href: "/procurement" },
          { label: "Vendors" },
        ]}
        actions={
          <Link
            href="/procurement/vendors/new"
            className="flex items-center gap-1.5 px-3 py-2 text-sm font-medium rounded-lg transition-colors"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Plus size={14} /> Add Vendor
          </Link>
        }
      />

      {error && (
        <p className="text-sm" style={{ color: "var(--error)" }}>{error}</p>
      )}

      {/* Search */}
      <div className="relative max-w-md">
        <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: "var(--text-muted)" }} />
        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search by company or vendor name..."
          className="w-full rounded-lg border pl-10 pr-3 py-2 text-sm outline-none transition-colors"
          style={{
            background: "var(--bg-elevated)",
            borderColor: "var(--border-primary)",
            color: "var(--text-primary)",
          }}
        />
      </div>

      <DataTable
        columns={columns}
        data={filtered}
        loading={loading}
        emptyMessage="No vendors found"
        emptyIcon={Building2}
        onRowClick={(row) => router.push(`/procurement/vendors/${row.id}`)}
      />
    </div>
  );
}
