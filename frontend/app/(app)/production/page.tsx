"use client";

import { humanize } from "@/lib/utils";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { KpiCard } from "@/components/ui/kpi-card";
import { DataTable } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import {
  Factory,
  FlaskConical,
  CheckCircle,
  Send,
  Layers,
  Beaker,
  BookOpen,
  Tag,
  ArrowRight,
  History,
  ClipboardList,
} from "lucide-react";

interface BatchSummary {
  active: number;
  planned: number;
  completed_today: number;
  sent_to_qc: number;
}

interface Batch {
  id: string;
  batch_no: string;
  product_name: string | null;
  status: string;
  planned_qty: string | null;
  actual_produced: string | null;
  production_date: string | null;
}

const STATUS_BADGE: Record<string, "info" | "warning" | "success" | "default"> = {
  planned: "info",
  in_progress: "warning",
  produced: "success",
  sent_to_qc: "default",
};

export default function ProductionDashboardPage() {
  const router = useRouter();
  const [summary, setSummary] = useState<BatchSummary>({
    active: 0,
    planned: 0,
    completed_today: 0,
    sent_to_qc: 0,
  });
  const [recentBatches, setRecentBatches] = useState<Batch[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      try {
        const [allRes, plannedRes, qcRes] = await Promise.all([
          api.get("/api/production/batches?page_size=5"),
          api.get("/api/production/batches?status=planned&page_size=1"),
          api.get("/api/production/batches?status=sent_to_qc&page_size=1"),
        ]);

        const allData = await allRes.json();
        const plannedData = await plannedRes.json();
        const qcData = await qcRes.json();

        setRecentBatches(allData.items || []);

        const inProgressCount = (allData.items || []).filter(
          (b: Batch) => b.status === "in_progress"
        ).length;
        const completedTodayCount = (allData.items || []).filter(
          (b: Batch) =>
            b.status === "produced" &&
            b.production_date === new Date().toISOString().split("T")[0]
        ).length;

        setSummary({
          active: inProgressCount,
          planned: plannedData.total || 0,
          completed_today: completedTodayCount,
          sent_to_qc: qcData.total || 0,
        });
      } catch {
        // silently handle
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  const columns = [
    {
      key: "batch_no",
      label: "Batch No.",
      sortable: true,
      render: (row: Batch) => (
        <Link
          href={`/production/batches/${row.id}`}
          className="font-medium transition-colors duration-150"
          style={{ color: "var(--accent)" }}
          onMouseEnter={(e) => (e.currentTarget.style.opacity = "0.8")}
          onMouseLeave={(e) => (e.currentTarget.style.opacity = "1")}
        >
          {row.batch_no}
        </Link>
      ),
    },
    { key: "product_name", label: "Product", sortable: true },
    {
      key: "status",
      label: "Status",
      render: (row: Batch) => (
        <Badge variant={STATUS_BADGE[row.status] || "default"}>
          {humanize(row.status)}
        </Badge>
      ),
    },
    { key: "planned_qty", label: "Planned Qty" },
    { key: "actual_produced", label: "Actual" },
  ];

  const quickLinks = [
    { label: "Batches", href: "/production/batches", icon: Layers },
    { label: "Reactors", href: "/production/reactors", icon: Factory },
    { label: "Recipes", href: "/production/recipes", icon: Beaker },
    { label: "SOPs", href: "/production/sops", icon: BookOpen },
    { label: "FP Codes", href: "/production/fp-codes", icon: Tag },
    { label: "History", href: "/production/history", icon: History },
    { label: "Requisition Slips", href: "/production/requisition-slips", icon: ClipboardList },
  ];

  return (
    <div>
      <PageHeader
        title="Production"
        subtitle="Monitor batches, reactors, recipes and standard operating procedures."
      />

      <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-8">
        <KpiCard title="Active Batches" value={loading ? "..." : summary.active} icon={FlaskConical} />
        <KpiCard title="Planned" value={loading ? "..." : summary.planned} icon={Factory} />
        <KpiCard title="Completed Today" value={loading ? "..." : summary.completed_today} icon={CheckCircle} />
        <KpiCard title="Sent to QC" value={loading ? "..." : summary.sent_to_qc} icon={Send} />
      </div>

      <div className="mb-8">
        <h2
          className="text-sm font-medium mb-3"
          style={{ color: "var(--text-secondary)" }}
        >
          Recent Batches
        </h2>
        <DataTable
          columns={columns}
          data={(recentBatches)}
          loading={loading}
          emptyMessage="No batches found"
          emptyIcon={Layers}
          onRowClick={(row) => router.push(`/production/batches/${(row as unknown as Batch).id}`)}
        />
      </div>

      <div>
        <h2
          className="text-sm font-medium mb-3"
          style={{ color: "var(--text-secondary)" }}
        >
          Quick Links
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
          {quickLinks.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              className="group flex items-center gap-3 rounded-lg border p-4 text-sm font-medium transition-colors duration-150"
              style={{
                background: "var(--bg-card)",
                borderColor: "var(--border-primary)",
                color: "var(--text-muted)",
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.borderColor = "var(--accent)";
                e.currentTarget.style.color = "var(--accent)";
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.borderColor = "var(--border-primary)";
                e.currentTarget.style.color = "var(--text-muted)";
              }}
            >
              <link.icon size={16} />
              <span className="flex-1">{link.label}</span>
              <ArrowRight size={14} />
            </Link>
          ))}
        </div>
      </div>
    </div>
  );
}
