"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { KpiCard } from "@/components/ui/kpi-card";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { DataTable } from "@/components/ui/data-table";
import { humanize } from "@/lib/utils";
import {
  ShoppingCart,
  FileText,
  Package,
  Receipt,
  Plus,
  ClipboardList,
  Building2,
  CreditCard,
  Ticket,
  RotateCcw,
  ArrowRight,
} from "lucide-react";

interface DashboardCounts {
  pendingIndents: number;
  openPOs: number;
  pendingGRNs: number;
  pendingBills: number;
}

interface IndentRow {
  id: string;
  indent_no: string;
  indent_date: string | null;
  department_name: string | null;
  priority: string;
  status: string;
}

interface PORow {
  id: string;
  po_number: string;
  po_date: string;
  total_amount: string | null;
  status: string;
}

const STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  draft: "default",
  submitted: "info",
  pending_approval: "warning",
  approved: "success",
  rejected: "error",
  converted_to_po: "success",
  partially_received: "warning",
  completed: "success",
};

const PRIORITY_VARIANT: Record<string, "default" | "success" | "warning" | "error" | "info" | "outline"> = {
  low: "default",
  normal: "info",
  high: "warning",
  urgent: "error",
};

export default function ProcurementDashboardPage() {
  const [counts, setCounts] = useState<DashboardCounts>({
    pendingIndents: 0,
    openPOs: 0,
    pendingGRNs: 0,
    pendingBills: 0,
  });
  const [recentIndents, setRecentIndents] = useState<IndentRow[]>([]);
  const [recentPOs, setRecentPOs] = useState<PORow[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      try {
        const [indentsRes, posRes, grnsRes, billsRes] = await Promise.all([
          api.get("/api/procurement/indents?page_size=5"),
          api.get("/api/procurement/purchase-orders?page_size=5"),
          api.get("/api/procurement/grn"),
          api.get("/api/procurement/bill-approvals"),
        ]);

        const indentsData = indentsRes.ok ? await indentsRes.json() : { items: [], total: 0 };
        const posData = posRes.ok ? await posRes.json() : { items: [], total: 0 };
        const grnsData = grnsRes.ok ? await grnsRes.json() : [];
        const billsData = billsRes.ok ? await billsRes.json() : [];

        const pendingIndents = indentsData.items?.filter(
          (i: IndentRow) => i.status === "pending_approval" || i.status === "submitted"
        ).length || 0;
        const openPOs = posData.items?.filter(
          (p: PORow) => p.status !== "completed" && p.status !== "cancelled"
        ).length || 0;
        const pendingGRNs = Array.isArray(grnsData)
          ? grnsData.filter((g: { inspection_status: string }) => g.inspection_status === "pending").length
          : 0;
        const pendingBills = Array.isArray(billsData)
          ? billsData.filter((b: { bill_status: string }) => b.bill_status === "pending").length
          : 0;

        setCounts({ pendingIndents, openPOs, pendingGRNs, pendingBills });
        setRecentIndents(indentsData.items?.slice(0, 5) || []);
        setRecentPOs(posData.items?.slice(0, 5) || []);
      } catch {
        // silently handle
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  const quickLinks = [
    { label: "New Indent", href: "/procurement/indents/new", icon: Plus },
    { label: "New Purchase Order", href: "/procurement/purchase-orders/new", icon: FileText },
    { label: "New GRN", href: "/procurement/grn/new", icon: Package },
    { label: "Vendors", href: "/procurement/vendors", icon: Building2 },
    { label: "Bill Approvals", href: "/procurement/bill-approvals", icon: Receipt },
    { label: "Payment Chain", href: "/procurement/payments", icon: CreditCard },
    { label: "Help Tickets", href: "/procurement/help-tickets", icon: Ticket },
    { label: "Rejected Returns", href: "/procurement/rejected-returns", icon: RotateCcw },
  ];

  const indentColumns = [
    {
      key: "indent_no",
      label: "Indent No.",
      render: (row: Record<string, unknown>) => (
        <Link href={`/procurement/indents/${row.id}`} className="transition-colors hover:underline" style={{ color: "var(--accent)" }}>
          {row.indent_no as string}
        </Link>
      ),
    },
    {
      key: "priority",
      label: "Priority",
      render: (row: Record<string, unknown>) => (
        <Badge variant={PRIORITY_VARIANT[row.priority as string] || "default"}>
          {humanize(row.priority as string)}
        </Badge>
      ),
    },
    {
      key: "status",
      label: "Status",
      render: (row: Record<string, unknown>) => (
        <Badge variant={STATUS_VARIANT[row.status as string] || "default"}>
          {humanize(row.status as string)}
        </Badge>
      ),
    },
  ];

  const poColumns = [
    {
      key: "po_number",
      label: "PO No.",
      render: (row: Record<string, unknown>) => (
        <Link href={`/procurement/purchase-orders/${row.id}`} className="transition-colors hover:underline" style={{ color: "var(--accent)" }}>
          {row.po_number as string}
        </Link>
      ),
    },
    {
      key: "total_amount",
      label: "Amount",
      render: (row: Record<string, unknown>) =>
        row.total_amount ? `INR ${Number(row.total_amount).toLocaleString()}` : "\u2014",
    },
    {
      key: "status",
      label: "Status",
      render: (row: Record<string, unknown>) => (
        <Badge variant={STATUS_VARIANT[row.status as string] || "default"}>
          {humanize(row.status as string)}
        </Badge>
      ),
    },
  ];

  return (
    <div className="space-y-8">
      <PageHeader
        title="Procurement"
        subtitle="Purchase orders, vendors, GRN, and payment tracking."
      />

      {/* KPI Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <Link href="/procurement/indents?status=pending_approval">
          <KpiCard title="Pending Indents" value={loading ? "..." : counts.pendingIndents} icon={ClipboardList} />
        </Link>
        <Link href="/procurement/purchase-orders">
          <KpiCard title="Open POs" value={loading ? "..." : counts.openPOs} icon={ShoppingCart} />
        </Link>
        <Link href="/procurement/grn">
          <KpiCard title="Pending GRNs" value={loading ? "..." : counts.pendingGRNs} icon={Package} />
        </Link>
        <Link href="/procurement/bill-approvals">
          <KpiCard title="Pending Bills" value={loading ? "..." : counts.pendingBills} icon={Receipt} />
        </Link>
      </div>

      {/* Recent Tables */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div>
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>Recent Indents</h2>
            <Link href="/procurement/indents" className="text-xs flex items-center gap-1 transition-colors hover:underline" style={{ color: "var(--accent)" }}>
              View all <ArrowRight size={12} />
            </Link>
          </div>
          <DataTable
            columns={indentColumns}
            data={recentIndents}
            loading={loading}
            emptyMessage="No indents found"
            emptyIcon={ClipboardList}
          />
        </div>

        <div>
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>Recent Purchase Orders</h2>
            <Link href="/procurement/purchase-orders" className="text-xs flex items-center gap-1 transition-colors hover:underline" style={{ color: "var(--accent)" }}>
              View all <ArrowRight size={12} />
            </Link>
          </div>
          <DataTable
            columns={poColumns}
            data={recentPOs}
            loading={loading}
            emptyMessage="No purchase orders found"
            emptyIcon={ShoppingCart}
          />
        </div>
      </div>

      {/* Quick Links */}
      <div>
        <h2 className="text-sm font-semibold mb-3" style={{ color: "var(--text-primary)" }}>Quick Links</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
          {quickLinks.map((link) => (
            <Link key={link.href} href={link.href}>
              <Card className="hover:scale-[1.01] transition-transform cursor-pointer">
                <CardContent className="p-4 flex items-center gap-3">
                  <div className="p-2 rounded-lg" style={{ background: "var(--bg-elevated)" }}>
                    <link.icon size={16} style={{ color: "var(--text-muted)" }} />
                  </div>
                  <span className="text-sm font-medium" style={{ color: "var(--text-secondary)" }}>{link.label}</span>
                </CardContent>
              </Card>
            </Link>
          ))}
        </div>
      </div>
    </div>
  );
}
