"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/loading";
import { KpiCard } from "@/components/ui/kpi-card";
import { showToast } from "@/components/ui/toast";
import { TrendingUp, DollarSign } from "lucide-react";

interface PipelineStage {
  id: string;
  name: string;
  color: string;
  sort_order: number;
}

interface Deal {
  id: string;
  title: string;
  value: number | null;
  contact_name: string | null;
  company: string | null;
  expected_close_date: string | null;
  stage_id: string;
}

interface Board {
  stages: PipelineStage[];
  deals: Deal[];
}

export default function PipelinePage() {
  const [board, setBoard] = useState<Board>({ stages: [], deals: [] });
  const [loading, setLoading] = useState(true);
  const [dragging, setDragging] = useState<string | null>(null);

  useEffect(() => {
    api
      .get("/api/sales/pipeline/board")
      .then(async (resp) => {
        if (resp.ok) setBoard(await resp.json());
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  async function moveDeal(dealId: string, newStageId: string) {
    const resp = await api.patch(`/api/sales/pipeline/deals/${dealId}`, { stage_id: newStageId });
    if (resp.ok) {
      setBoard((prev) => ({
        ...prev,
        deals: prev.deals.map((d) => (d.id === dealId ? { ...d, stage_id: newStageId } : d)),
      }));
      showToast("Deal moved", "success");
    }
  }

  function handleDrop(stageId: string) {
    if (dragging) {
      moveDeal(dragging, stageId);
      setDragging(null);
    }
  }

  if (loading) {
    return (
      <div>
        <Skeleton className="h-8 w-48 mb-6" />
        <div className="flex gap-4">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-80 w-72 shrink-0" />
          ))}
        </div>
      </div>
    );
  }

  const sortedStages = [...board.stages].sort((a, b) => a.sort_order - b.sort_order);
  const totalValue = board.deals.reduce((sum, d) => sum + (d.value || 0), 0);

  return (
    <div>
      <PageHeader
        title="Pipeline"
        breadcrumbs={[
          { label: "Sales", href: "/sales" },
          { label: "Pipeline" },
        ]}
      />

      <div className="grid grid-cols-2 md:grid-cols-3 gap-4 mb-6">
        <KpiCard title="Total Deals" value={board.deals.length} icon={TrendingUp} />
        <KpiCard
          title="Total Value"
          value={totalValue.toLocaleString("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 })}
          icon={DollarSign}
        />
        <KpiCard title="Stages" value={sortedStages.length} icon={TrendingUp} />
      </div>

      {sortedStages.length === 0 ? (
        <EmptyState icon={TrendingUp} title="No pipeline stages configured" />
      ) : (
        <div className="flex gap-4 overflow-x-auto pb-4">
          {sortedStages.map((stage) => {
            const stageDeals = board.deals.filter((d) => d.stage_id === stage.id);
            const stageValue = stageDeals.reduce((sum, d) => sum + (d.value || 0), 0);

            return (
              <div
                key={stage.id}
                className="flex-shrink-0 w-72"
                onDragOver={(e) => e.preventDefault()}
                onDrop={() => handleDrop(stage.id)}
              >
                <div className="flex items-center gap-2 mb-2">
                  <div className="w-3 h-3 rounded-full" style={{ backgroundColor: stage.color }} />
                  <h3 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>{stage.name}</h3>
                  <span className="text-xs ml-auto" style={{ color: "var(--text-muted)" }}>
                    {stageDeals.length}
                  </span>
                </div>
                <p className="text-xs mb-2" style={{ color: "var(--text-muted)" }}>
                  {stageValue.toLocaleString("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 })}
                </p>

                <div
                  className="space-y-2 min-h-[200px] rounded-lg p-2"
                  style={{ background: "var(--bg-elevated)" }}
                >
                  {stageDeals.length === 0 && (
                    <p className="text-xs text-center py-8" style={{ color: "var(--text-faint)" }}>No deals</p>
                  )}
                  {stageDeals.map((deal) => (
                    <Card
                      key={deal.id}
                      draggable
                      onDragStart={() => setDragging(deal.id)}
                      className={`cursor-grab active:cursor-grabbing ${dragging === deal.id ? "opacity-50" : ""}`}
                    >
                      <CardContent className="p-3">
                        <p className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>{deal.title}</p>
                        {deal.contact_name && (
                          <p className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>{deal.contact_name}</p>
                        )}
                        {deal.company && (
                          <p className="text-xs" style={{ color: "var(--text-faint)" }}>{deal.company}</p>
                        )}
                        <div className="flex justify-between items-center mt-2">
                          {deal.value != null && (
                            <span className="text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
                              {deal.value.toLocaleString("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 })}
                            </span>
                          )}
                          {deal.expected_close_date && (
                            <span className="text-xs" style={{ color: "var(--text-muted)" }}>
                              {new Date(deal.expected_close_date).toLocaleDateString()}
                            </span>
                          )}
                        </div>
                      </CardContent>
                    </Card>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
