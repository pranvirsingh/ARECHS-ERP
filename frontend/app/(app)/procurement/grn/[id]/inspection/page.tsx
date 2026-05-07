"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Skeleton } from "@/components/ui/loading";
import { Search } from "lucide-react";

interface GRNItem {
  id: string;
  item_name: string;
  received_qty: number | null;
  uom: string | null;
}

interface InspectionRow {
  grn_item_id: string;
  item_name: string;
  received_qty: number;
  approved_qty: string;
  rejected_qty: string;
  uom: string;
  remark: string;
}

const inputClass = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors";

export default function QCInspectionPage() {
  const params = useParams();
  const router = useRouter();
  const grnId = params.id as string;

  const [grnNumber, setGrnNumber] = useState("");
  const [rows, setRows] = useState<InspectionRow[]>([]);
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
              approved_qty: String(item.received_qty || 0),
              rejected_qty: "0",
              uom: item.uom || "",
              remark: "",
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

  function updateRow(idx: number, field: keyof InspectionRow, value: string) {
    setRows((prev) => {
      const copy = [...prev];
      copy[idx] = { ...copy[idx], [field]: value };
      // auto-calc: if approved changes, rejected = received - approved
      if (field === "approved_qty") {
        const approved = Number(value) || 0;
        copy[idx].rejected_qty = String(Math.max(0, copy[idx].received_qty - approved));
      } else if (field === "rejected_qty") {
        const rejected = Number(value) || 0;
        copy[idx].approved_qty = String(Math.max(0, copy[idx].received_qty - rejected));
      }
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
          approved_qty: Number(r.approved_qty) || 0,
          rejected_qty: Number(r.rejected_qty) || 0,
          remark: r.remark || null,
        })),
      };
      const resp = await api.post("/api/procurement/quality-inspections", payload);
      if (resp.ok) {
        showToast("QC inspection recorded", "success");
        router.push(`/procurement/grn/${grnId}`);
      } else {
        const body = await resp.json().catch(() => null);
        showToast(body?.detail || "Failed to save inspection", "error");
      }
    } catch {
      showToast("Failed to save inspection", "error");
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
        title="QC Inspection"
        subtitle={`GRN ${grnNumber}`}
        breadcrumbs={[
          { label: "Procurement", href: "/procurement" },
          { label: "GRN", href: "/procurement/grn" },
          { label: grnNumber || grnId, href: `/procurement/grn/${grnId}` },
          { label: "Inspection" },
        ]}
      />

      <form onSubmit={handleSubmit}>
        <Card>
          <CardContent className="p-5">
            <h2 className="text-sm font-semibold mb-4" style={{ color: "var(--text-primary)" }}>
              Enter approved and rejected quantities for each item
            </h2>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b" style={{ borderColor: "var(--border-primary)" }}>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Item</th>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Received Qty</th>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider w-28" style={{ color: "var(--text-muted)" }}>Approved Qty</th>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider w-28" style={{ color: "var(--text-muted)" }}>Rejected Qty</th>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>UOM</th>
                    <th className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Remark</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="px-4 py-8 text-center" style={{ color: "var(--text-muted)" }}>
                        No items to inspect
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
                            value={row.approved_qty}
                            onChange={(e) => updateRow(idx, "approved_qty", e.target.value)}
                            min="0"
                            max={row.received_qty}
                            className={inputClass}
                            style={{
                              background: "var(--bg-elevated)",
                              borderColor: "var(--border-primary)",
                              color: "var(--success)",
                            }}
                          />
                        </td>
                        <td className="px-4 py-3">
                          <input
                            type="number"
                            value={row.rejected_qty}
                            onChange={(e) => updateRow(idx, "rejected_qty", e.target.value)}
                            min="0"
                            max={row.received_qty}
                            className={inputClass}
                            style={{
                              background: "var(--bg-elevated)",
                              borderColor: "var(--border-primary)",
                              color: "var(--error)",
                            }}
                          />
                        </td>
                        <td className="px-4 py-3" style={{ color: "var(--text-secondary)" }}>{row.uom || "\u2014"}</td>
                        <td className="px-4 py-3">
                          <input
                            type="text"
                            value={row.remark}
                            onChange={(e) => updateRow(idx, "remark", e.target.value)}
                            placeholder="Remark"
                            className={inputClass}
                            style={{
                              background: "var(--bg-elevated)",
                              borderColor: "var(--border-primary)",
                              color: "var(--text-primary)",
                            }}
                          />
                        </td>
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
            <Search size={14} />
            {saving ? "Saving..." : "Submit Inspection"}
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
