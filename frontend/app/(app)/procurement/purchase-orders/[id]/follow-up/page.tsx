"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { DataTable } from "@/components/ui/data-table";
import { showToast } from "@/components/ui/toast";
import { Skeleton } from "@/components/ui/loading";
import { Truck, Plus, CheckCircle } from "lucide-react";

interface FollowUp {
  id: string;
  purchase_order_id: string;
  follow_up_date: string | null;
  expected_delivery_date: string | null;
  actual_delivery_date: string | null;
  notes: string | null;
  is_done: boolean;
  created_by: string | null;
  created_at: string | null;
}

interface POInfo {
  po_number: string;
  vendor_company: string | null;
  status: string;
}

const inputClass = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors";
const labelClass = "block text-sm font-medium mb-1";

export default function FollowUpPage() {
  const params = useParams();
  const poId = params.id as string;

  const [followUps, setFollowUps] = useState<FollowUp[]>([]);
  const [poInfo, setPoInfo] = useState<POInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState({
    expected_delivery_date: "",
    notes: "",
  });

  useEffect(() => {
    async function load() {
      try {
        const [poResp, fuResp] = await Promise.all([
          api.get(`/api/procurement/purchase-orders/${poId}`),
          api.get(`/api/procurement/supplier-follow-ups?purchase_order_id=${poId}`),
        ]);
        if (poResp.ok) {
          const data = await poResp.json();
          setPoInfo({ po_number: data.po_number, vendor_company: data.vendor_company || data.vendor_name, status: data.status });
        }
        if (fuResp.ok) {
          setFollowUps(await fuResp.json());
        }
      } catch {
        showToast("Failed to load follow-up data", "error");
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [poId]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      const resp = await api.post("/api/procurement/supplier-follow-ups", {
        purchase_order_id: poId,
        expected_delivery_date: form.expected_delivery_date || null,
        notes: form.notes || null,
      });
      if (resp.ok) {
        showToast("Follow-up recorded", "success");
        setShowForm(false);
        setForm({ expected_delivery_date: "", notes: "" });
        const fuResp = await api.get(`/api/procurement/supplier-follow-ups?purchase_order_id=${poId}`);
        if (fuResp.ok) setFollowUps(await fuResp.json());
      } else {
        const body = await resp.json().catch(() => null);
        showToast(body?.detail || "Failed to create follow-up", "error");
      }
    } catch {
      showToast("Failed to create follow-up", "error");
    } finally {
      setSaving(false);
    }
  }

  async function toggleDone(fuId: string, currentDone: boolean) {
    try {
      const resp = await api.put(`/api/procurement/supplier-follow-ups/${fuId}`, { is_done: !currentDone });
      if (resp.ok) {
        showToast(currentDone ? "Marked as pending" : "Marked as done", "success");
        setFollowUps((prev) =>
          prev.map((fu) => (fu.id === fuId ? { ...fu, is_done: !currentDone } : fu))
        );
      }
    } catch {
      showToast("Failed to update", "error");
    }
  }

  const columns = [
    {
      key: "follow_up_date",
      label: "Follow-up Date",
      sortable: true,
      render: (row: Record<string, unknown>) => (row.follow_up_date as string) || (row.created_at as string)?.slice(0, 10) || "\u2014",
    },
    { key: "expected_delivery_date", label: "Expected Delivery", sortable: true },
    { key: "actual_delivery_date", label: "Actual Delivery" },
    {
      key: "notes",
      label: "Notes",
      render: (row: Record<string, unknown>) => (
        <span className="max-w-xs truncate block">{(row.notes as string) || "\u2014"}</span>
      ),
    },
    { key: "created_by", label: "Created By" },
    {
      key: "is_done",
      label: "Status",
      render: (row: Record<string, unknown>) => (
        <button
          onClick={(e) => {
            e.stopPropagation();
            toggleDone(row.id as string, row.is_done as boolean);
          }}
          className="flex items-center gap-1.5 text-xs font-medium transition-colors"
        >
          {row.is_done ? (
            <Badge variant="success">
              <CheckCircle size={12} className="mr-1" /> Done
            </Badge>
          ) : (
            <Badge variant="warning">Pending</Badge>
          )}
        </button>
      ),
    },
  ];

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
        title="Supplier Follow-Up"
        subtitle={poInfo ? `${poInfo.po_number} | ${poInfo.vendor_company || "Unknown Vendor"}` : undefined}
        breadcrumbs={[
          { label: "Procurement", href: "/procurement" },
          { label: "Purchase Orders", href: "/procurement/purchase-orders" },
          { label: poInfo?.po_number || poId, href: `/procurement/purchase-orders/${poId}` },
          { label: "Follow-Up" },
        ]}
        actions={
          <button
            onClick={() => setShowForm(!showForm)}
            className="flex items-center gap-1.5 px-3 py-2 text-sm font-medium rounded-lg transition-colors"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Plus size={14} /> New Follow-Up
          </button>
        }
      />

      {/* New Follow-Up Form */}
      {showForm && (
        <form onSubmit={handleCreate}>
          <Card>
            <CardContent className="p-5">
              <h2 className="text-sm font-semibold mb-4" style={{ color: "var(--text-primary)" }}>Record Follow-Up</h2>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className={labelClass} style={{ color: "var(--text-muted)" }}>Expected Delivery Date</label>
                  <input
                    type="date"
                    value={form.expected_delivery_date}
                    onChange={(e) => setForm({ ...form, expected_delivery_date: e.target.value })}
                    className={inputClass}
                    style={{
                      background: "var(--bg-elevated)",
                      borderColor: "var(--border-primary)",
                      color: "var(--text-primary)",
                    }}
                  />
                </div>
                <div>
                  <label className={labelClass} style={{ color: "var(--text-muted)" }}>Notes</label>
                  <textarea
                    value={form.notes}
                    onChange={(e) => setForm({ ...form, notes: e.target.value })}
                    rows={2}
                    className={inputClass}
                    style={{
                      background: "var(--bg-elevated)",
                      borderColor: "var(--border-primary)",
                      color: "var(--text-primary)",
                    }}
                    placeholder="Delivery status, vendor response, etc."
                  />
                </div>
              </div>
              <div className="flex items-center gap-2 mt-4">
                <button
                  type="submit"
                  disabled={saving}
                  className="px-3 py-2 text-sm font-medium rounded-lg transition-colors disabled:opacity-50"
                  style={{ background: "var(--accent)", color: "#fff" }}
                >
                  {saving ? "Saving..." : "Save Follow-Up"}
                </button>
                <button
                  type="button"
                  onClick={() => setShowForm(false)}
                  className="px-3 py-2 text-sm rounded-lg transition-colors"
                  style={{ color: "var(--text-muted)", background: "var(--bg-elevated)" }}
                >
                  Cancel
                </button>
              </div>
            </CardContent>
          </Card>
        </form>
      )}

      {/* Follow-Up History */}
      <DataTable
        columns={columns}
        data={followUps}
        loading={loading}
        emptyMessage="No follow-ups recorded yet"
        emptyIcon={Truck}
      />
    </div>
  );
}
