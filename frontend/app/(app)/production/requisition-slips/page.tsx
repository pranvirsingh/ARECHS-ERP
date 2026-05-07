"use client";

import { useEffect, useState, useCallback } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { ClipboardList, Plus, Search } from "lucide-react";

interface RequisitionSlip {
  id: string;
  slip_no: string;
  batch_id: string;
  batch_no: string;
  recipe_code: string | null;
  product_name: string | null;
  created_at: string | null;
  status: string;
}

interface Batch {
  id: string;
  batch_no: string;
  product_name: string | null;
  recipe_id: string | null;
}

const SLIP_STATUS_BADGE: Record<string, "info" | "warning" | "success" | "default"> = {
  draft: "default",
  pending: "warning",
  issued: "info",
  fulfilled: "success",
};

export default function RequisitionSlipsPage() {
  const [slips, setSlips] = useState<RequisitionSlip[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [showGenerate, setShowGenerate] = useState(false);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [selectedBatchId, setSelectedBatchId] = useState("");
  const [generating, setGenerating] = useState(false);

  const fetchSlips = useCallback(async () => {
    setLoading(true);
    try {
      // Fetch requisition slips from batches that have them
      const batchRes = await api.get("/api/production/batches?page_size=100");
      if (batchRes.ok) {
        const batchData = await batchRes.json();
        const allBatches: Batch[] = batchData.items || [];
        setBatches(allBatches.filter((b) => b.recipe_id));

        // Fetch requisitions for each batch
        const allSlips: RequisitionSlip[] = [];
        for (const batch of allBatches) {
          try {
            const reqRes = await api.get(`/api/production/batches/${batch.id}/requisition`);
            if (reqRes.ok) {
              const reqData = await reqRes.json();
              const items = Array.isArray(reqData) ? reqData : reqData.items || [];
              allSlips.push(
                ...items.map((item: Record<string, unknown>, idx: number) => ({
                  id: (item.id as string) || `${batch.id}-${idx}`,
                  slip_no: (item.slip_no as string) || `REQ-${batch.batch_no}`,
                  batch_id: batch.id,
                  batch_no: batch.batch_no,
                  recipe_code: (item.recipe_code as string) || null,
                  product_name: batch.product_name,
                  created_at: (item.created_at as string) || null,
                  status: (item.status as string) || "pending",
                }))
              );
            }
          } catch {
            // skip batches with no requisitions
          }
        }
        setSlips(allSlips);
      }
    } catch {
      // handle silently
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchSlips();
  }, [fetchSlips]);

  async function handleGenerate() {
    if (!selectedBatchId) {
      showToast("Select a batch first", "warning");
      return;
    }
    setGenerating(true);
    try {
      const res = await api.post(`/api/production/batches/${selectedBatchId}/requisition`, {});
      if (res.ok) {
        showToast("Requisition slip generated", "success");
        setShowGenerate(false);
        setSelectedBatchId("");
        await fetchSlips();
      } else {
        const errData = await res.json().catch(() => null);
        showToast(errData?.detail || "Failed to generate requisition", "error");
      }
    } catch {
      showToast("Network error", "error");
    } finally {
      setGenerating(false);
    }
  }

  const filteredSlips = slips.filter((s) => {
    if (!search) return true;
    const q = search.toLowerCase();
    return (
      s.slip_no.toLowerCase().includes(q) ||
      s.batch_no.toLowerCase().includes(q) ||
      (s.product_name || "").toLowerCase().includes(q)
    );
  });

  const columns = [
    { key: "slip_no", label: "Slip No", sortable: true },
    {
      key: "batch_no",
      label: "Batch",
      sortable: true,
      render: (row: Record<string, unknown>) => (
        <span className="font-medium" style={{ color: "var(--accent)" }}>
          {row.batch_no as string}
        </span>
      ),
    },
    { key: "recipe_code", label: "Recipe" },
    { key: "product_name", label: "Product", sortable: true },
    { key: "created_at", label: "Date", sortable: true },
    {
      key: "status",
      label: "Status",
      render: (row: Record<string, unknown>) => (
        <Badge variant={SLIP_STATUS_BADGE[row.status as string] || "default"}>
          {(row.status as string).replace(/_/g, " ")}
        </Badge>
      ),
    },
  ];

  const inputCls = "rounded-lg border px-3 py-2 text-sm outline-none transition-colors duration-150";
  const inputStyle: React.CSSProperties = {
    background: "var(--bg-card)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  return (
    <div>
      <PageHeader
        title="Requisition Slips"
        subtitle="RM requisition slips generated from batch recipes."
        breadcrumbs={[
          { label: "Production", href: "/production" },
          { label: "Requisition Slips" },
        ]}
        actions={
          <button
            onClick={() => setShowGenerate(!showGenerate)}
            className="inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium text-white transition-colors duration-150"
            style={{ background: "var(--accent)" }}
          >
            {showGenerate ? "Cancel" : <><Plus size={16} /> Generate</>}
          </button>
        }
      />

      {showGenerate && (
        <Card className="mb-6 max-w-lg">
          <CardContent className="p-4">
            <p className="text-sm mb-3" style={{ color: "var(--text-secondary)" }}>
              Select a batch to generate a requisition slip from its recipe.
            </p>
            <div className="flex items-center gap-3">
              <select
                value={selectedBatchId}
                onChange={(e) => setSelectedBatchId(e.target.value)}
                className={`flex-1 ${inputCls}`}
                style={inputStyle}
                onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
              >
                <option value="">Select batch...</option>
                {batches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.batch_no} {b.product_name ? `(${b.product_name})` : ""}
                  </option>
                ))}
              </select>
              <button
                onClick={handleGenerate}
                disabled={generating || !selectedBatchId}
                className="rounded-lg px-4 py-2 text-sm font-medium text-white disabled:opacity-50 transition-colors duration-150"
                style={{ background: "var(--accent)" }}
              >
                {generating ? "Generating..." : "Generate"}
              </button>
            </div>
          </CardContent>
        </Card>
      )}

      <div className="mb-4">
        <div className="relative">
          <Search
            size={16}
            className="absolute left-3 top-1/2 -translate-y-1/2"
            style={{ color: "var(--text-faint)" }}
          />
          <input
            type="text"
            placeholder="Search slips..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className={`w-64 pl-9 pr-3 ${inputCls}`}
            style={inputStyle}
            onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
            onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
          />
        </div>
      </div>

      <DataTable
        columns={columns}
        data={filteredSlips}
        loading={loading}
        emptyMessage="No requisition slips found"
        emptyIcon={ClipboardList}
      />
    </div>
  );
}
