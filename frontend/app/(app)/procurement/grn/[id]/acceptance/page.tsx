"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Skeleton } from "@/components/ui/loading";
import { ClipboardCheck } from "lucide-react";

interface GRNItem {
  id: string;
  item_name: string;
  received_qty: number | null;
  accepted_qty: number | null;
  uom: string | null;
}

interface AcceptanceRow {
  grn_item_id: string;
  item_name: string;
  received_qty: number;
  accept_qty: string;
  uom: string;
}

const inputClass = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors";

export default function GoodsAcceptancePage() {
  const params = useParams();
  const router = useRouter();
  const grnId = params.id as string;

  const [grnNumber, setGrnNumber] = useState("");
  const [rows, setRows] = useState<AcceptanceRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    async function load() {
      try {
        const resp = await api.get(`/api/procurement/grn/${grnId}`);
        if (resp.ok) {
          const data = await resp.json();
          setGrnNumber(data.grn_number);
          setRows(
            (data.items || []).map((item: GRNItem) => ({
              grn_item_id: item.id,
              item_name: item.item_name,
              received_qty: item.received_qty || 0,
              accept_qty: String(item.accepted_qty || item.received_qty || 0),
              uom: item.uom || "",
            }))
          );
        } else {
          showToast("Failed to load GRN", "error");
        }
      } catch {
        showToast("Failed to load GRN", "error");
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [grnId]);

  function updateAcceptQty(idx: number, value: string) {
    setRows((prev) => {
      const copy = [...prev];
      copy[idx] = { ...copy[idx], accept_qty: value };
      return copy;
    });
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      const payload = {
        grn_id: grnId,
        items: rows.map((r) => ({
          grn_item_id: r.grn_item_id,
          accepted_qty: Number(r.accept_qty) || 0,
        })),
      };
      const resp = await api.post("/api/procurement/goods-acceptances", payload);
      if (resp.ok) {
        showToast("Goods acceptance recorded", "success");
        router.push(`/procurement/grn/${grnId}`);
      } else {
        const body = await resp.json().catch(() => null);
        showToast(body?.detail || "Failed to save acceptance", "error");
      }
    } catch {
      showToast("Failed to save acceptance", "error");
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-48 w-full" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Goods Acceptance"
        subtitle={`GRN ${grnNumber}`}
        breadcrumbs={[
          { label: "Procurement", href: "/procurement" },
          { label: "GRN", href: "/procurement/grn" },
          { label: grnNumber || grnId, href: `/procurement/grn/${grnId}` },
          { label: "Acceptance" },
        ]}
      />

      <form onSubmit={handleSubmit}>
        <Card>
          <CardContent className="p-5">
            <h2 className="text-sm font-semibold mb-4" style={{ color: "var(--text-primary)" }}>
              Enter accepted quantities for each item
            </h2>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b" style={{ borderColor: "var(--border-primary)" }}>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Item</th>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Received Qty</th>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider w-36" style={{ color: "var(--text-muted)" }}>Accept Qty</th>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>UOM</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.length === 0 ? (
                    <tr>
                      <td colSpan={4} className="px-4 py-8 text-center" style={{ color: "var(--text-muted)" }}>
                        No items to accept
                      </td>
                    </tr>
                  ) : (
                    rows.map((row, idx) => (
                      <tr key={row.grn_item_id} className="border-b" style={{ borderColor: "var(--border-subtle)" }}>
                        <td className="px-4 py-3" style={{ color: "var(--text-primary)" }}>{row.item_name}</td>
                        <td className="px-4 py-3" style={{ color: "var(--text-secondary)" }}>{row.received_qty}</td>
                        <td className="px-4 py-3">
                          <input
                            type="number"
                            value={row.accept_qty}
                            onChange={(e) => updateAcceptQty(idx, e.target.value)}
                            min="0"
                            max={row.received_qty}
                            className={inputClass}
                            style={{
                              background: "var(--bg-elevated)",
                              borderColor: "var(--border-primary)",
                              color: "var(--text-primary)",
                            }}
                          />
                        </td>
                        <td className="px-4 py-3" style={{ color: "var(--text-secondary)" }}>{row.uom || "\u2014"}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>

        <div className="flex items-center gap-2 mt-4">
          <button
            type="submit"
            disabled={saving || rows.length === 0}
            className="flex items-center gap-1.5 px-4 py-2 text-sm font-medium rounded-lg transition-colors disabled:opacity-50"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <ClipboardCheck size={14} />
            {saving ? "Saving..." : "Submit Acceptance"}
          </button>
          <button
            type="button"
            onClick={() => router.push(`/procurement/grn/${grnId}`)}
            className="px-4 py-2 text-sm rounded-lg transition-colors"
            style={{ color: "var(--text-muted)", background: "var(--bg-elevated)" }}
          >
            Cancel
          </button>
        </div>
      </form>
    </div>
  );
}
