"use client";

import { useEffect, useState, useCallback } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { KpiCard } from "@/components/ui/kpi-card";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/loading";
import { Building2, Factory, Link2, Activity } from "lucide-react";
import {
  VERTICAL_LABELS,
  TIER_LABELS,
} from "@/lib/market-types";

interface CoverageRow {
  vertical: string;
  tier: string;
  country: string;
  companies_count: number;
  facilities_count: number;
  chemistry_edges_count: number;
  confirmed_edges_count: number;
}

interface DashboardData {
  total_companies: number;
  total_facilities: number;
  total_chemistry_edges: number;
  total_confirmed_edges: number;
  coverage: CoverageRow[];
}

const VERTICALS = ["pharma", "hpc", "ff"] as const;
const TIERS = ["tier_1", "tier_2", "tier_3"] as const;

const EMPTY_DATA: DashboardData = {
  total_companies: 0,
  total_facilities: 0,
  total_chemistry_edges: 0,
  total_confirmed_edges: 0,
  coverage: [],
};

export default function MarketDashboardPage() {
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);

  const loadDashboard = useCallback(() => {
    setLoading(true);
    api
      .get("/api/market/dashboard")
      .then(async (resp) => {
        if (resp.ok) setData(await resp.json());
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { loadDashboard(); }, [loadDashboard]);

  if (loading) {
    return (
      <div>
        <Skeleton className="h-8 w-64 mb-6" />
        <div className="grid grid-cols-4 gap-4 mb-6">
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
        </div>
        <Skeleton className="h-64" />
      </div>
    );
  }

  const d = data || EMPTY_DATA;

  // Aggregate coverage by vertical x tier (across countries)
  const coverageMap: Record<string, Record<string, { companies: number; edges: number }>> = {};
  for (const row of d.coverage) {
    if (!coverageMap[row.vertical]) coverageMap[row.vertical] = {};
    const existing = coverageMap[row.vertical][row.tier];
    if (existing) {
      existing.companies += row.companies_count;
      existing.edges += row.confirmed_edges_count;
    } else {
      coverageMap[row.vertical] = {
        ...coverageMap[row.vertical],
        [row.tier]: { companies: row.companies_count, edges: row.confirmed_edges_count },
      };
    }
  }

  return (
    <div>
      <PageHeader
        title="Market Map"
        subtitle="Addressable market coverage across Pharma, HPC, and F&F"
        breadcrumbs={[{ label: "Market Map" }]}
      />

      {/* KPI cards */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-6">
        <KpiCard title="Companies" value={d.total_companies.toLocaleString()} icon={Building2} />
        <KpiCard title="Facilities" value={d.total_facilities.toLocaleString()} icon={Factory} />
        <KpiCard title="Chemistry Edges" value={d.total_chemistry_edges.toLocaleString()} icon={Link2} />
        <KpiCard title="Confirmed Edges" value={d.total_confirmed_edges.toLocaleString()} icon={Activity} />
      </div>

      {/* Coverage heatmap */}
      <Card className="mb-6">
        <CardHeader>
          <CardTitle>Coverage Heatmap (Vertical x Tier)</CardTitle>
        </CardHeader>
        <CardContent>
          {d.coverage.length === 0 ? (
            <p className="text-sm py-4" style={{ color: "var(--text-muted)" }}>
              No coverage data yet. Import companies to populate the coverage heatmap.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b" style={{ borderColor: "var(--border-primary)" }}>
                    <th className="px-4 py-2 text-left text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>
                      Vertical
                    </th>
                    {TIERS.map((t) => (
                      <th key={t} className="px-4 py-2 text-left text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>
                        {TIER_LABELS[t] || t}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {VERTICALS.map((v) => (
                    <tr key={v} className="border-b" style={{ borderColor: "var(--border-subtle)" }}>
                      <td className="px-4 py-3 font-medium" style={{ color: "var(--text-primary)" }}>
                        {VERTICAL_LABELS[v] || v}
                      </td>
                      {TIERS.map((t) => {
                        const cell = coverageMap[v]?.[t];
                        const count = cell?.companies ?? 0;
                        const edges = cell?.edges ?? 0;
                        return (
                          <td key={t} className="px-4 py-3">
                            <div className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                              {count.toLocaleString()} companies
                            </div>
                            <div className="text-xs" style={{ color: "var(--text-muted)" }}>
                              {edges.toLocaleString()} confirmed edges
                            </div>
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

    </div>
  );
}
