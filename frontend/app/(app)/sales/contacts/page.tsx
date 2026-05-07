"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { humanize } from "@/lib/utils";
import { Users, Plus } from "lucide-react";

interface Contact {
  id: string;
  full_name: string;
  company: string | null;
  email: string | null;
  phone: string | null;
  contact_type: string;
  tags: string[];
  status: string;
  last_activity_at: string | null;
}

const TYPE_VARIANTS: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  customer: "info",
  distributor_contact: "default",
  lead: "warning",
  field_contact: "success",
  prospect: "outline",
};

export default function ContactsListPage() {
  const router = useRouter();
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [page, setPage] = useState(1);
  const pageSize = 25;

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams();
    if (search) params.set("search", search);
    if (typeFilter) params.set("contact_type", typeFilter);
    params.set("page", String(page));
    params.set("page_size", String(pageSize));

    api
      .get(`/api/sales/contacts?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) {
          const json = await resp.json();
          setContacts(unwrapList<Contact>(json));
          setTotal(json?.total ?? 0);
        }
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [search, typeFilter, page]);

  const columns: Column[] = [
    {
      key: "full_name",
      label: "Name",
      sortable: true,
      render: (row: Contact) => (
        <Link
          href={`/sales/contacts/${row.id}`}
          className="font-medium transition-colors duration-150"
          style={{ color: "var(--accent)" }}
        >
          {row.full_name}
        </Link>
      ),
    },
    { key: "company", label: "Company", sortable: true },
    { key: "email", label: "Email", sortable: true },
    { key: "phone", label: "Phone" },
    {
      key: "contact_type",
      label: "Type",
      sortable: true,
      render: (row: Contact) => (
        <Badge variant={TYPE_VARIANTS[row.contact_type] || "default"}>
          {humanize(row.contact_type)}
        </Badge>
      ),
    },
    {
      key: "tags",
      label: "Tags",
      render: (row: Contact) => (
        <div className="flex flex-wrap gap-1">
          {(row.tags || []).map((tag) => (
            <Badge key={tag} variant="outline">
              {tag}
            </Badge>
          ))}
        </div>
      ),
    },
    {
      key: "last_activity_at",
      label: "Last Activity",
      sortable: true,
      render: (row: Contact) =>
        row.last_activity_at
          ? new Date(row.last_activity_at).toLocaleDateString()
          : null,
    },
  ];

  const paged = contacts;

  return (
    <div>
      <PageHeader
        title="Contacts"
        breadcrumbs={[
          { label: "Sales", href: "/sales" },
          { label: "Contacts" },
        ]}
        actions={
          <Link
            href="/sales/contacts/new"
            className="inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium text-white transition-colors duration-150"
            style={{ background: "var(--accent)" }}
          >
            <Plus size={16} /> Add Contact
          </Link>
        }
      />

      {/* Filters */}
      <div className="flex gap-3 mb-4">
        <input
          type="text"
          placeholder="Search by name, email, company..."
          value={search}
          onChange={(e) => { setSearch(e.target.value); setPage(1); }}
          className="flex-1 px-3 py-2 rounded-lg border text-sm outline-none transition-colors duration-150"
          style={{
            borderColor: "var(--border-primary)",
            background: "var(--bg-card)",
            color: "var(--text-primary)",
          }}
        />
        <select
          value={typeFilter}
          onChange={(e) => { setTypeFilter(e.target.value); setPage(1); }}
          className="px-3 py-2 rounded-lg border text-sm outline-none"
          style={{
            borderColor: "var(--border-primary)",
            background: "var(--bg-card)",
            color: "var(--text-primary)",
          }}
        >
          <option value="">All Types</option>
          <option value="customer">Customer</option>
          <option value="distributor_contact">Distributor Contact</option>
          <option value="lead">Lead</option>
          <option value="field_contact">Field Contact</option>
          <option value="prospect">Prospect</option>
        </select>
      </div>

      <DataTable
        columns={columns}
        data={paged}
        loading={loading}
        emptyMessage="No contacts found"
        emptyIcon={Users}
        onRowClick={(row) => router.push(`/sales/contacts/${row.id}`)}
        pagination={{
          page,
          pageSize,
          total,
          onPageChange: setPage,
        }}
      />
    </div>
  );
}
