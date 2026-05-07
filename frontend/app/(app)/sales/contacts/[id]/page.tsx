"use client";

import { useEffect, useState } from "react";
import { humanize } from "@/lib/utils";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/empty-state";
import { DataTable, Column } from "@/components/ui/data-table";
import { Skeleton } from "@/components/ui/loading";
import {
  Mail,
  Phone,
  Globe,
  Link2,
  MapPin,
  Tag,
  CreditCard,
  Activity,
  FileText,
} from "lucide-react";

interface ContactDetail {
  id: string;
  full_name: string;
  first_name: string;
  last_name: string | null;
  email: string | null;
  phone: string | null;
  alternate_emails: string[];
  alternate_phones: string[];
  title: string | null;
  company: string | null;
  website: string | null;
  linkedin_url: string | null;
  contact_type: string;
  address: string | null;
  city: string | null;
  state: string | null;
  country: string | null;
  tags: string[];
  notes: string | null;
  status: string;
  business_card_image_url: string | null;
  bank_name: string | null;
  bank_account_number: string | null;
  bank_ifsc: string | null;
  gst_number: string | null;
  pan_number: string | null;
}

interface ActivityItem {
  id: string;
  activity_type: string;
  description: string;
  created_at: string;
  created_by_name: string | null;
}

interface Enquiry {
  id: string;
  subject: string;
  status: string;
  created_at: string;
}

export default function ContactDetailPage() {
  const params = useParams();
  const contactId = params.id as string;
  const [contact, setContact] = useState<ContactDetail | null>(null);
  const [activities, setActivities] = useState<ActivityItem[]>([]);
  const [enquiries, setEnquiries] = useState<Enquiry[]>([]);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState<"overview" | "bank" | "activity" | "enquiries">("overview");

  useEffect(() => {
    Promise.all([
      api.get(`/api/sales/contacts/${contactId}`),
      api.get(`/api/sales/contacts/${contactId}/activities`),
      api.get(`/api/sales/contacts/${contactId}/enquiries`),
    ])
      .then(async ([cResp, aResp, eResp]) => {
        if (cResp.ok) setContact(await cResp.json());
        if (aResp.ok) setActivities(await aResp.json());
        if (eResp.ok) setEnquiries(await eResp.json());
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [contactId]);

  if (loading) {
    return (
      <div>
        <Skeleton className="h-8 w-64 mb-2" />
        <Skeleton className="h-4 w-48 mb-6" />
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <Skeleton className="h-80 w-full" />
          <Skeleton className="h-80 w-full lg:col-span-2" />
        </div>
      </div>
    );
  }

  if (!contact) {
    return <EmptyState title="Contact not found" />;
  }

  const tabs = [
    { key: "overview", label: "Overview" },
    { key: "bank", label: "Bank Details" },
    { key: "activity", label: "Activity" },
    { key: "enquiries", label: "Enquiries" },
  ] as const;

  const enquiryColumns: Column[] = [
    {
      key: "subject",
      label: "Subject",
      render: (row: Enquiry) => (
        <Link href={`/sales/enquiries/${row.id}`} style={{ color: "var(--accent)" }}>
          {row.subject}
        </Link>
      ),
    },
    {
      key: "status",
      label: "Status",
      render: (row: Enquiry) => <Badge variant="default">{humanize(row.status)}</Badge>,
    },
    {
      key: "created_at",
      label: "Created",
      render: (row: Enquiry) => new Date(row.created_at).toLocaleDateString(),
    },
  ];

  function InfoRow({ icon: Icon, label, value, href }: { icon: any; label: string; value: string | null; href?: string }) {
    if (!value) return null;
    return (
      <div className="flex items-start gap-3 py-2">
        <Icon size={16} className="mt-0.5 shrink-0" style={{ color: "var(--text-muted)" }} />
        <div>
          <p className="text-xs" style={{ color: "var(--text-muted)" }}>{label}</p>
          {href ? (
            <a href={href} target="_blank" rel="noopener noreferrer" className="text-sm" style={{ color: "var(--accent)" }}>
              {value}
            </a>
          ) : (
            <p className="text-sm" style={{ color: "var(--text-primary)" }}>{value}</p>
          )}
        </div>
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        title={contact.full_name}
        subtitle={`${contact.title ? contact.title + " at " : ""}${contact.company || "No company"}`}
        breadcrumbs={[
          { label: "Sales", href: "/sales" },
          { label: "Contacts", href: "/sales/contacts" },
          { label: contact.full_name },
        ]}
        actions={
          <Badge variant={contact.status === "active" ? "success" : "default"}>
            {contact.contact_type}
          </Badge>
        }
      />

      {/* Tabs */}
      <div className="flex gap-1 mb-6 border-b" style={{ borderColor: "var(--border-primary)" }}>
        {tabs.map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className="px-4 py-2 text-sm font-medium transition-colors duration-150 border-b-2"
            style={{
              color: tab === t.key ? "var(--accent)" : "var(--text-muted)",
              borderColor: tab === t.key ? "var(--accent)" : "transparent",
            }}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "overview" && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <Card>
            <CardHeader><CardTitle>Contact Information</CardTitle></CardHeader>
            <CardContent>
              <InfoRow icon={Mail} label="Email" value={contact.email} href={contact.email ? `mailto:${contact.email}` : undefined} />
              <InfoRow icon={Phone} label="Phone" value={contact.phone} href={contact.phone ? `tel:${contact.phone}` : undefined} />
              {contact.alternate_emails?.length > 0 && (
                <InfoRow icon={Mail} label="Alt Emails" value={contact.alternate_emails.join(", ")} />
              )}
              <InfoRow icon={MapPin} label="Location" value={[contact.city, contact.state, contact.country].filter(Boolean).join(", ") || null} />
              <InfoRow icon={Globe} label="Website" value={contact.website} href={contact.website || undefined} />
              <InfoRow icon={Link2} label="LinkedIn" value={contact.linkedin_url ? "Profile" : null} href={contact.linkedin_url || undefined} />
              {contact.tags?.length > 0 && (
                <div className="flex items-start gap-3 py-2">
                  <Tag size={16} className="mt-0.5 shrink-0" style={{ color: "var(--text-muted)" }} />
                  <div>
                    <p className="text-xs mb-1" style={{ color: "var(--text-muted)" }}>Tags</p>
                    <div className="flex flex-wrap gap-1">
                      {contact.tags.map((tag) => (
                        <Badge key={tag} variant="outline">{tag}</Badge>
                      ))}
                    </div>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>

          <div className="lg:col-span-2 space-y-6">
            {contact.business_card_image_url && (
              <Card>
                <CardHeader><CardTitle>Business Card</CardTitle></CardHeader>
                <CardContent>
                  <img src={contact.business_card_image_url} alt="Business card" className="w-full rounded border" style={{ borderColor: "var(--border-primary)" }} />
                </CardContent>
              </Card>
            )}
            {contact.notes && (
              <Card>
                <CardHeader><CardTitle>Notes</CardTitle></CardHeader>
                <CardContent>
                  <p className="text-sm whitespace-pre-wrap" style={{ color: "var(--text-secondary)" }}>{contact.notes}</p>
                </CardContent>
              </Card>
            )}
          </div>
        </div>
      )}

      {tab === "bank" && (
        <Card>
          <CardHeader><CardTitle>Bank &amp; Tax Details</CardTitle></CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <InfoRow icon={CreditCard} label="Bank Name" value={contact.bank_name} />
              <InfoRow icon={CreditCard} label="Account Number" value={contact.bank_account_number} />
              <InfoRow icon={CreditCard} label="IFSC Code" value={contact.bank_ifsc} />
              <InfoRow icon={FileText} label="GST Number" value={contact.gst_number} />
              <InfoRow icon={FileText} label="PAN Number" value={contact.pan_number} />
            </div>
            {!contact.bank_name && !contact.gst_number && !contact.pan_number && (
              <EmptyState icon={CreditCard} title="No bank or tax details on file" className="py-8" />
            )}
          </CardContent>
        </Card>
      )}

      {tab === "activity" && (
        <Card>
          <CardHeader><CardTitle>Activity Timeline</CardTitle></CardHeader>
          <CardContent>
            {activities.length === 0 ? (
              <EmptyState icon={Activity} title="No activities yet" className="py-8" />
            ) : (
              <div className="space-y-4">
                {activities.map((a) => (
                  <div key={a.id} className="flex gap-3">
                    <div className="flex-shrink-0 w-2 h-2 mt-2 rounded-full" style={{ background: "var(--accent)" }} />
                    <div>
                      <p className="text-sm" style={{ color: "var(--text-primary)" }}>{a.description}</p>
                      <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
                        {a.activity_type} &middot; {new Date(a.created_at).toLocaleString()}
                        {a.created_by_name && ` &middot; ${a.created_by_name}`}
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {tab === "enquiries" && (
        <DataTable
          columns={enquiryColumns}
          data={enquiries}
          emptyMessage="No enquiries linked"
          emptyIcon={FileText}
        />
      )}
    </div>
  );
}
