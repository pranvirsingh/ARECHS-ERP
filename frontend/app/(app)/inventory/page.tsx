"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { KpiCard } from "@/components/ui/kpi-card";
import { Package, Warehouse, ArrowRightLeft, AlertTriangle, PackageMinus, PackageOpen, Wrench, Building2 } from "lucide-react";
import Link from "next/link";

interface DashboardStats {
  total_stock_items: number;
  total_godowns: number;
  active_alerts: number;
  pending_transfers: number;
  low_stock_items: number;
  last_tally_sync: string | null;
}

export default function InventoryDashboardPage() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get("/api/inventory/dashboard")
      .then(async (resp) => { if (resp.ok) setStats(await resp.json()); else setError("Failed to load inventory dashboard"); })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, []);

  const quickLinks = [
    { href: "/inventory/stock", label: "Stock Items", icon: Package },
    { href: "/inventory/godowns", label: "Godowns", icon: Warehouse },
    { href: "/inventory/transfers", label: "Transfers", icon: ArrowRightLeft },
    { href: "/inventory/alerts", label: "Stock Alerts", icon: AlertTriangle, badge: stats?.active_alerts },
    { href: "/inventory/inward", label: "Inward Receipts", icon: PackageOpen },
    { href: "/inventory/equipment", label: "Equipment", icon: Wrench },
    { href: "/inventory/assets", label: "Assets", icon: Building2 },
  ];

  if (error && !stats) {
    return <div><PageHeader title="Inventory Dashboard" /><p style={{ color: "var(--error)" }}>{error}</p></div>;
  }

  return (
    <div>
      <PageHeader
        title="Inventory Dashboard"
        subtitle="Stock management, godowns, transfers, and alerts"
        actions={
          stats?.last_tally_sync ? (
            <span className="text-xs" style={{ color: "var(--text-muted)" }}>
              Last Tally sync: {new Date(stats.last_tally_sync).toLocaleString()}
            </span>
          ) : undefined
        }
      />

      <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mb-6">
        <KpiCard title="Stock Items" value={stats?.total_stock_items ?? 0} icon={Package} />
        <KpiCard title="Godowns" value={stats?.total_godowns ?? 0} icon={Warehouse} />
        <KpiCard title="Active Alerts" value={stats?.active_alerts ?? 0} icon={AlertTriangle} />
        <KpiCard title="Pending Transfers" value={stats?.pending_transfers ?? 0} icon={ArrowRightLeft} />
        <KpiCard title="Low Stock Items" value={stats?.low_stock_items ?? 0} icon={PackageMinus} />
      </div>

      <div className="flex flex-wrap gap-2">
        {quickLinks.map((link) => {
          const Icon = link.icon;
          return (
            <Link key={link.href} href={link.href}
              className="relative inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors duration-150"
              style={{ background: "var(--bg-card)", color: "var(--text-secondary)", border: "1px solid var(--border-primary)" }}>
              <Icon size={16} /> {link.label}
              {link.badge != null && link.badge > 0 && (
                <span className="absolute -top-2 -right-2 inline-flex items-center justify-center w-5 h-5 text-xs font-bold rounded-full"
                  style={{ background: "var(--error)", color: "#ffffff" }}>
                  {link.badge}
                </span>
              )}
            </Link>
          );
        })}
      </div>
    </div>
  );
}
