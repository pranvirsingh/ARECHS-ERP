"use client";

import { useEffect, useState } from "react";
import { humanize } from "@/lib/utils";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { KpiCard } from "@/components/ui/kpi-card";
import { DataTable } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import {
  FileText,
  Truck,
  ClipboardList,
  DoorOpen,
  ArrowRight,
  Package,
  CalendarClock,
  CheckCircle,
} from "lucide-react";

interface DASummary {
  id: string;
  da_number: string;
  da_date: string;
  dispatch_to_name: string | null;
  status: string;
  total_value: number | null;
}

const STATUS_BADGE: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  draft: "default",
  pending_approval: "warning",
  factory_approved: "info",
  dispatched: "success",
  invoiced: "success",
  cancelled: "error",
};

const recentColumns = [
  {
    key: "da_number",
    label: "DA No.",
    sortable: true,
    render: (row: DASummary) => (
      <Link
        href={`/operations/dispatch-advice/${row.id}`}
        className="font-medium transition-colors duration-150"
        style={{ color: "var(--accent)" }}
        onMouseEnter={(e) => (e.currentTarget.style.opacity = "0.8")}
        onMouseLeave={(e) => (e.currentTarget.style.opacity = "1")}
      >
        {row.da_number}
      </Link>
    ),
  },
  {
    key: "da_date",
    label: "Date",
    sortable: true,
    render: (row: DASummary) =>
      row.da_date ? new Date(row.da_date).toLocaleDateString() : "\u2014",
  },
  {
    key: "dispatch_to_name",
    label: "Customer",
    sortable: true,
  },
  {
    key: "status",
    label: "Status",
    render: (row: DASummary) => (
      <Badge variant={STATUS_BADGE[row.status] || "default"}>
        {humanize(row.status)}
      </Badge>
    ),
  },
  {
    key: "total_value",
    label: "Total Value",
    className: "text-right",
    render: (row: DASummary) =>
      row.total_value != null ? Number(row.total_value).toLocaleString() : "\u2014",
  },
];

export default function OperationsDashboardPage() {
  const router = useRouter();
  const [stats, setStats] = useState({ total: 0, pending: 0, dispatched: 0, invoiced: 0 });
  const [recentDAs, setRecentDAs] = useState<DASummary[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      try {
        const [allRes, pendingRes, dispatchedRes, invoicedRes] = await Promise.all([
          api.get("/api/operations/dispatch-advice?page=1&page_size=5"),
          api.get("/api/operations/dispatch-advice?status=pending_approval&page=1&page_size=1"),
          api.get("/api/operations/dispatch-advice?status=dispatched&page=1&page_size=1"),
          api.get("/api/operations/dispatch-advice?status=invoiced&page=1&page_size=1"),
        ]);
        if (allRes.ok) {
          const allData = await allRes.json();
          setRecentDAs(allData.items || []);
          setStats((prev) => ({ ...prev, total: allData.total || 0 }));
        }
        if (pendingRes.ok) {
          const d = await pendingRes.json();
          setStats((prev) => ({ ...prev, pending: d.total || 0 }));
        }
        if (dispatchedRes.ok) {
          const d = await dispatchedRes.json();
          setStats((prev) => ({ ...prev, dispatched: d.total || 0 }));
        }
        if (invoicedRes.ok) {
          const d = await invoicedRes.json();
          setStats((prev) => ({ ...prev, invoiced: d.total || 0 }));
        }
      } catch {
        // silently fail for dashboard stats
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  const quickLinks = [
    { label: "Dispatch Advice", href: "/operations/dispatch-advice", desc: "Create and manage DAs", icon: ClipboardList },
    { label: "Invoices", href: "/operations/invoices", desc: "View and create invoices", icon: FileText },
    { label: "Transport Logs", href: "/operations/transport", desc: "Track transport and freight", icon: Truck },
    { label: "Gate Passes", href: "/operations/gate-passes", desc: "Inward, outward and returnable", icon: DoorOpen },
    { label: "Dispatched", href: "/operations/dispatched", desc: "Track dispatched shipments", icon: CheckCircle },
    { label: "Due Dates", href: "/operations/due-dates", desc: "Overdue and upcoming DAs", icon: CalendarClock },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Operations"
        subtitle="Dispatch advice, invoices, transport and gate pass management."
        breadcrumbs={[{ label: "Operations" }]}
      />

      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <KpiCard title="Total DAs" value={loading ? "..." : stats.total} icon={Package} />
        <KpiCard title="Pending Approval" value={loading ? "..." : stats.pending} icon={ClipboardList} />
        <KpiCard title="Dispatched" value={loading ? "..." : stats.dispatched} icon={Truck} />
        <KpiCard title="Invoiced" value={loading ? "..." : stats.invoiced} icon={FileText} />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Recent Dispatch Advice</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <DataTable
            columns={recentColumns}
            data={recentDAs}
            loading={loading}
            emptyMessage="No dispatch advice records yet"
            emptyIcon={Package}
            onRowClick={(row) => router.push(`/operations/dispatch-advice/${(row as unknown as DASummary).id}`)}
          />
        </CardContent>
      </Card>

      <div>
        <h2
          className="text-lg font-semibold mb-3"
          style={{ color: "var(--text-primary)" }}
        >
          Quick Links
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
          {quickLinks.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              className="group rounded-lg border p-4 transition-all duration-150"
              style={{
                background: "var(--bg-card)",
                borderColor: "var(--border-primary)",
              }}
              onMouseEnter={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
              onMouseLeave={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
            >
              <div className="flex items-center justify-between mb-2">
                <div
                  className="p-2 rounded-lg"
                  style={{ background: "var(--bg-elevated)" }}
                >
                  <link.icon size={16} style={{ color: "var(--text-muted)" }} />
                </div>
                <ArrowRight size={14} style={{ color: "var(--text-faint)" }} />
              </div>
              <p className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>{link.label}</p>
              <p className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>{link.desc}</p>
            </Link>
          ))}
        </div>
      </div>
    </div>
  );
}
