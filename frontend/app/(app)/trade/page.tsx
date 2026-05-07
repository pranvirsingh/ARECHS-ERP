"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { KpiCard } from "@/components/ui/kpi-card";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { humanize } from "@/lib/utils";
import {
  Ship,
  Upload,
  Download,
  Landmark,
  DollarSign,
  ArrowRightLeft,
} from "lucide-react";
import Link from "next/link";

interface DashboardStats {
  active_imports: number;
  active_exports: number;
  pending_lcs: number;
  total_import_value_usd: number;
  total_export_value_usd: number;
  recent_shipments: Array<{
    id: string;
    type: string;
    reference: string;
    vendor_or_buyer: string;
    status: string;
    current_step?: number;
    created_at: string;
  }>;
}

const STATUS_MAP: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  draft: "default",
  in_progress: "info",
  shipped: "info",
  completed: "success",
  cancelled: "error",
};

export default function TradeDashboardPage() {
  const router = useRouter();
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .get("/api/trade/dashboard")
      .then(async (resp) => {
        if (resp.ok) setStats(await resp.json());
        else setError("Failed to load trade dashboard");
      })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, []);

  const columns: Column[] = [
    {
      key: "reference",
      label: "Reference",
      sortable: true,
      render: (row) => (
        <Link
          href={`/trade/${row.type === "import" ? "imports" : "exports"}/${row.id}`}
          className="font-medium hover:underline"
          style={{ color: "var(--accent)" }}
        >
          {row.reference}
        </Link>
      ),
    },
    {
      key: "type",
      label: "Type",
      render: (row) => (
        <Badge variant={row.type === "import" ? "info" : "success"}>
          {humanize(row.type)}
        </Badge>
      ),
    },
    { key: "vendor_or_buyer", label: "Vendor / Buyer", sortable: true },
    {
      key: "status",
      label: "Status",
      render: (row) => (
        <Badge variant={STATUS_MAP[row.status] || "default"}>
          {humanize(row.status)}
        </Badge>
      ),
    },
    {
      key: "created_at",
      label: "Date",
      render: (row) => new Date(row.created_at).toLocaleDateString(),
    },
  ];

  const quickLinks = [
    { href: "/trade/imports", label: "Imports", icon: Download },
    { href: "/trade/exports", label: "Exports", icon: Upload },
    { href: "/trade/lc", label: "Letters of Credit", icon: Landmark },
    { href: "/trade/customs", label: "Customs Docs", icon: Ship },
    { href: "/trade/forex", label: "Forex Rates", icon: ArrowRightLeft },
  ];

  if (error && !stats) {
    return (
      <div>
        <PageHeader title="Trade Dashboard" />
        <p style={{ color: "var(--error)" }}>{error}</p>
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        title="Trade Dashboard"
        subtitle="Import and export shipment tracking, LCs, and forex management"
      />

      <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mb-6">
        <KpiCard
          title="Active Imports"
          value={stats?.active_imports ?? 0}
          icon={Download}
        />
        <KpiCard
          title="Active Exports"
          value={stats?.active_exports ?? 0}
          icon={Upload}
        />
        <KpiCard
          title="Pending LCs"
          value={stats?.pending_lcs ?? 0}
          icon={Landmark}
        />
        <KpiCard
          title="Import Value (USD)"
          value={`$${(stats?.total_import_value_usd ?? 0).toLocaleString()}`}
          icon={DollarSign}
        />
        <KpiCard
          title="Export Value (USD)"
          value={`$${(stats?.total_export_value_usd ?? 0).toLocaleString()}`}
          icon={DollarSign}
        />
      </div>

      <div className="flex flex-wrap gap-2 mb-6">
        {quickLinks.map((link) => {
          const Icon = link.icon;
          return (
            <Link
              key={link.href}
              href={link.href}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors duration-150"
              style={{
                background: "var(--bg-card)",
                color: "var(--text-secondary)",
                border: "1px solid var(--border-primary)",
              }}
            >
              <Icon size={16} />
              {link.label}
            </Link>
          );
        })}
      </div>

      <div className="mb-2">
        <h2
          className="text-sm font-medium uppercase tracking-wider mb-3"
          style={{ color: "var(--text-muted)" }}
        >
          Recent Shipments
        </h2>
      </div>
      <DataTable
        columns={columns}
        data={stats?.recent_shipments || []}
        loading={loading}
        emptyMessage="No recent shipments"
        emptyIcon={Ship}
        onRowClick={(row) =>
          router.push(
            `/trade/${row.type === "import" ? "imports" : "exports"}/${row.id}`
          )
        }
      />
    </div>
  );
}
