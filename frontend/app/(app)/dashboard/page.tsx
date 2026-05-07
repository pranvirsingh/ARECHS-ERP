"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { humanize } from "@/lib/utils";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageHeader } from "@/components/ui/page-header";
import { KpiCard } from "@/components/ui/kpi-card";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import Link from "next/link";
import {
  FileText,
  Factory,
  ShoppingCart,
  Receipt,
  Users,
  LifeBuoy,
  Plus,
  ArrowRight,
  Bell,
  Clock,
  Truck,
  FlaskConical,
} from "lucide-react";

interface DashboardData {
  total_das: number;
  active_batches: number;
  open_pos: number;
  pending_bills: number;
  employees: number;
  open_tickets: number;
  recent_dispatch: { id: string; da_number: string; customer: string; status: string; created_at: string }[];
  recent_batches: { id: string; batch_number: string; product: string; status: string; created_at: string }[];
  recent_indents: { id: string; indent_number: string; material: string; status: string; created_at: string }[];
  recent_pos: { id: string; po_number: string; vendor: string; status: string; created_at: string }[];
  recent_samples: { id: string; requisition_number: string; product_name: string; current_step: string; created_at: string }[];
}

const STATUS_VARIANT: Record<string, "success" | "warning" | "error" | "default" | "info"> = {
  draft: "default",
  pending: "warning",
  approved: "success",
  in_progress: "info",
  completed: "success",
  dispatched: "info",
  cancelled: "error",
  rejected: "error",
};

export default function DashboardPage() {
  const { user } = useAuth();
  const [data, setData] = useState<DashboardData | null>(null);
  const [pendingApprovals, setPendingApprovals] = useState<{ count: number; items: any[] }>({ count: 0, items: [] });
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get("/api/dashboard/summary")
      .then(async (resp) => {
        if (resp.ok) setData(await resp.json());
      })
      .catch(() => {})
      .finally(() => setLoading(false));

    api
      .get("/api/dashboard/pending-approvals")
      .then(async (r) => {
        if (r.ok) setPendingApprovals(await r.json());
      })
      .catch(() => {});
  }, []);

  const kpis = data
    ? [
        { title: "Total DAs", value: data.total_das, icon: Truck },
        { title: "Active Batches", value: data.active_batches, icon: Factory },
        { title: "Open POs", value: data.open_pos, icon: ShoppingCart },
        { title: "Pending Bills", value: data.pending_bills, icon: Receipt },
        { title: "Employees", value: data.employees, icon: Users },
        { title: "Open Tickets", value: data.open_tickets, icon: LifeBuoy },
      ]
    : [
        { title: "Total DAs", value: "-", icon: Truck },
        { title: "Active Batches", value: "-", icon: Factory },
        { title: "Open POs", value: "-", icon: ShoppingCart },
        { title: "Pending Bills", value: "-", icon: Receipt },
        { title: "Employees", value: "-", icon: Users },
        { title: "Open Tickets", value: "-", icon: LifeBuoy },
      ];

  const quickActions = [
    { label: "New DA", href: "/operations/dispatch-advice/new", icon: Truck },
    { label: "New Batch", href: "/production/batches/new", icon: Factory },
    { label: "New Indent", href: "/procurement/indents/new", icon: FileText },
    { label: "New PO", href: "/procurement/purchase-orders/new", icon: ShoppingCart },
    { label: "New Sample", href: "/samples/new", icon: FlaskConical },
  ];

  interface ActivityItem {
    id: string;
    label: string;
    sub: string;
    status: string;
    href: string;
    date: string;
  }

  const recentActivity: { section: string; items: ActivityItem[] }[] = [];

  if (data?.recent_dispatch?.length) {
    recentActivity.push({
      section: "Dispatch",
      items: data.recent_dispatch.map((d) => ({
        id: d.id,
        label: d.da_number,
        sub: d.customer,
        status: d.status,
        href: `/operations/dispatch-advice/${d.id}`,
        date: d.created_at,
      })),
    });
  }
  if (data?.recent_batches?.length) {
    recentActivity.push({
      section: "Production",
      items: data.recent_batches.map((b) => ({
        id: b.id,
        label: b.batch_number,
        sub: b.product,
        status: b.status,
        href: `/production/batches/${b.id}`,
        date: b.created_at,
      })),
    });
  }
  if (data?.recent_pos?.length) {
    recentActivity.push({
      section: "Purchase Orders",
      items: data.recent_pos.map((p) => ({
        id: p.id,
        label: p.po_number,
        sub: p.vendor,
        status: p.status,
        href: `/procurement/purchase-orders/${p.id}`,
        date: p.created_at,
      })),
    });
  }
  if (data?.recent_indents?.length) {
    recentActivity.push({
      section: "Indents",
      items: data.recent_indents.map((ind) => ({
        id: ind.id,
        label: ind.indent_number,
        sub: ind.material,
        status: ind.status,
        href: `/procurement/indents/${ind.id}`,
        date: ind.created_at,
      })),
    });
  }
  if (data?.recent_samples?.length) {
    recentActivity.push({
      section: "Samples",
      items: data.recent_samples.map((s) => ({
        id: s.id,
        label: s.requisition_number,
        sub: s.product_name,
        status: s.current_step,
        href: `/samples/${s.id}`,
        date: s.created_at,
      })),
    });
  }

  const approvalHref = (entityType: string): string => {
    const map: Record<string, string> = {
      leave_request: "/hr/leave",
      indent: "/procurement/indents",
      purchase_order: "/procurement/purchase-orders",
      expense_request: "/finance/expenses",
      dispatch_advice: "/operations/dispatch-advice",
    };
    return map[entityType] || "/dashboard";
  };

  return (
    <div>
      <PageHeader
        title="Dashboard"
        subtitle={`Welcome back, ${user?.full_name || "User"}`}
      />

      {/* Pending Approvals */}
      <Card
        className="mb-6"
        style={{
          borderLeft: "4px solid var(--accent)",
          background: "var(--bg-card)",
        }}
      >
        <CardHeader className="pb-2">
          <CardTitle className="flex items-center gap-2 text-base">
            <Bell size={18} style={{ color: "var(--accent)" }} />
            Pending Your Approval
            {pendingApprovals.count > 0 && (
              <span
                className="ml-auto inline-flex items-center justify-center rounded-full px-2.5 py-0.5 text-xs font-semibold"
                style={{ background: "var(--accent)", color: "#fff" }}
              >
                {pendingApprovals.count}
              </span>
            )}
          </CardTitle>
        </CardHeader>
        <CardContent>
          {pendingApprovals.count === 0 ? (
            <p className="text-sm" style={{ color: "var(--text-muted)" }}>
              No pending approvals
            </p>
          ) : (
            <div className="space-y-2">
              {pendingApprovals.items.map((item) => (
                <Link
                  key={item.id}
                  href={approvalHref(item.entity_type)}
                  className="flex items-center justify-between rounded-lg px-3 py-2 text-sm transition-colors duration-150"
                  style={{ background: "var(--bg-elevated)" }}
                  onMouseEnter={(e) => { e.currentTarget.style.background = "var(--bg-hover)"; }}
                  onMouseLeave={(e) => { e.currentTarget.style.background = "var(--bg-elevated)"; }}
                >
                  <div className="min-w-0 flex-1">
                    <span className="font-medium" style={{ color: "var(--text-primary)" }}>
                      {humanize(item.entity_type)}
                    </span>
                    <span className="mx-1.5" style={{ color: "var(--text-faint)" }}>
                      &middot;
                    </span>
                    <span style={{ color: "var(--text-secondary)" }}>Step {item.current_step}</span>
                  </div>
                  <span className="shrink-0 text-xs" style={{ color: "var(--text-muted)" }}>
                    {new Date(item.submitted_at).toLocaleDateString()}
                  </span>
                </Link>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4 mb-6">
        {kpis.map((k) => (
          <KpiCard key={k.title} title={k.title} value={k.value} icon={k.icon} />
        ))}
      </div>

      <Card className="mb-6">
        <CardHeader><CardTitle>Quick Actions</CardTitle></CardHeader>
        <CardContent>
          <div className="flex flex-wrap gap-2">
            {quickActions.map((qa) => {
              const Icon = qa.icon;
              return (
                <Link
                  key={qa.href}
                  href={qa.href}
                  className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg text-sm font-medium transition-colors duration-150"
                  style={{ background: "var(--bg-elevated)", color: "var(--text-secondary)" }}
                  onMouseEnter={(e) => {
                    e.currentTarget.style.background = "var(--accent)";
                    e.currentTarget.style.color = "#fff";
                  }}
                  onMouseLeave={(e) => {
                    e.currentTarget.style.background = "var(--bg-elevated)";
                    e.currentTarget.style.color = "var(--text-secondary)";
                  }}
                >
                  <Plus size={14} />
                  {qa.label}
                </Link>
              );
            })}
          </div>
        </CardContent>
      </Card>

      {recentActivity.length > 0 ? (
        <div className="grid grid-cols-1 lg:grid-cols-2 xl:grid-cols-3 gap-4">
          {recentActivity.map((section) => (
            <Card key={section.section}>
              <CardHeader><CardTitle>{section.section}</CardTitle></CardHeader>
              <CardContent>
                <div className="space-y-3">
                  {section.items.slice(0, 5).map((item) => (
                    <div key={item.id} className="flex items-center justify-between text-sm">
                      <div className="min-w-0 flex-1">
                        <Link
                          href={item.href}
                          className="font-medium hover:underline truncate block"
                          style={{ color: "var(--accent)" }}
                        >
                          {item.label}
                        </Link>
                        <span className="text-xs truncate block" style={{ color: "var(--text-muted)" }}>
                          {item.sub}
                        </span>
                      </div>
                      <div className="flex items-center gap-2 shrink-0 ml-2">
                        <Badge variant={STATUS_VARIANT[item.status] || "default"}>
                          {humanize(item.status)}
                        </Badge>
                      </div>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      ) : !loading ? (
        <Card>
          <CardContent className="py-12 text-center">
            <Clock size={32} style={{ color: "var(--text-faint)", margin: "0 auto" }} />
            <p className="mt-2 text-sm" style={{ color: "var(--text-muted)" }}>
              No recent activity. Use quick actions above to get started.
            </p>
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
