"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { showToast } from "@/components/ui/toast";
import { Skeleton } from "@/components/ui/loading";
import { EmptyState } from "@/components/ui/empty-state";
import { MessageSquare, Package, Save, X } from "lucide-react";

interface DA {
  id: string;
  da_number: string;
  status: string;
  dispatch_to_name: string | null;
  dispatch_to_city: string | null;
  dispatch_through: string | null;
  total_value: number | null;
}

const inputCls = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors duration-150";
const inputStyle: React.CSSProperties = {
  background: "var(--bg-card)",
  borderColor: "var(--border-primary)",
  color: "var(--text-primary)",
};
const labelCls = "block text-xs font-medium uppercase tracking-wider mb-1";
const labelStyle: React.CSSProperties = { color: "var(--text-muted)" };

export default function DAFollowUpPage() {
  const params = useParams();
  const router = useRouter();
  const daId = params.id as string;

  const [da, setDa] = useState<DA | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [followUpForm, setFollowUpForm] = useState({
    delivery_status: "in_transit",
    delivery_date: "",
    delay_reason: "",
    notes: "",
  });

  useEffect(() => {
    async function load() {
      try {
        const resp = await api.get(`/api/operations/dispatch-advice/${daId}`);
        if (resp.ok) setDa(await resp.json());
      } catch {
        // handled below
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [daId]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      const payload = {
        delivery_status: followUpForm.delivery_status,
        delivery_date: followUpForm.delivery_date || null,
        delay_reason: followUpForm.delay_reason || null,
        notes: followUpForm.notes || null,
      };
      const resp = await api.post(`/api/operations/dispatch-advice/${daId}/follow-up`, payload);
      if (resp.ok) {
        showToast("Follow-up recorded", "success");
        router.push(`/operations/dispatch-advice/${daId}`);
      } else {
        const errData = await resp.json().catch(() => null);
        showToast(errData?.detail || "Failed to record follow-up", "error");
      }
    } catch {
      showToast("Connection error", "error");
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

  if (!da) {
    return <EmptyState icon={Package} title="Dispatch advice not found" />;
  }

  if (da.status !== "dispatched") {
    return (
      <EmptyState
        icon={Package}
        title="Follow-up is only for dispatched DAs"
        description={`Current status: ${da.status.replace(/_/g, " ")}`}
        action={
          <button
            onClick={() => router.push(`/operations/dispatch-advice/${daId}`)}
            className="text-sm px-4 py-2 rounded-lg"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            Back to DA
          </button>
        }
      />
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Post-Dispatch Follow Up"
        subtitle={`Delivery tracking for ${da.da_number}`}
        breadcrumbs={[
          { label: "Operations", href: "/operations" },
          { label: "Dispatch Advice", href: "/operations/dispatch-advice" },
          { label: da.da_number, href: `/operations/dispatch-advice/${daId}` },
          { label: "Follow Up" },
        ]}
      />

      <Card>
        <CardHeader>
          <CardTitle>Shipment Info</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4 text-sm">
            <div>
              <dt className="text-xs uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>DA Number</dt>
              <dd className="mt-0.5 font-medium" style={{ color: "var(--text-primary)" }}>{da.da_number}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Customer</dt>
              <dd className="mt-0.5" style={{ color: "var(--text-primary)" }}>{da.dispatch_to_name || "\u2014"}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Destination</dt>
              <dd className="mt-0.5" style={{ color: "var(--text-primary)" }}>{da.dispatch_to_city || "\u2014"}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>Status</dt>
              <dd className="mt-0.5"><Badge variant="success">dispatched</Badge></dd>
            </div>
          </div>
        </CardContent>
      </Card>

      <form onSubmit={handleSubmit}>
        <Card>
          <CardHeader>
            <CardTitle>Follow Up Details</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className={labelCls} style={labelStyle}>Delivery Status</label>
                <select
                  value={followUpForm.delivery_status}
                  onChange={(e) => setFollowUpForm((f) => ({ ...f, delivery_status: e.target.value }))}
                  className={inputCls}
                  style={inputStyle}
                >
                  <option value="in_transit">In Transit</option>
                  <option value="delivered">Delivered</option>
                  <option value="delayed">Delayed</option>
                  <option value="partially_delivered">Partially Delivered</option>
                  <option value="returned">Returned</option>
                </select>
              </div>
              <div>
                <label className={labelCls} style={labelStyle}>Delivery Date</label>
                <input
                  type="date"
                  value={followUpForm.delivery_date}
                  onChange={(e) => setFollowUpForm((f) => ({ ...f, delivery_date: e.target.value }))}
                  className={inputCls}
                  style={inputStyle}
                />
              </div>
              <div className="md:col-span-2">
                <label className={labelCls} style={labelStyle}>Delay Reason</label>
                <input
                  type="text"
                  placeholder="If delayed, specify reason"
                  value={followUpForm.delay_reason}
                  onChange={(e) => setFollowUpForm((f) => ({ ...f, delay_reason: e.target.value }))}
                  className={inputCls}
                  style={inputStyle}
                />
              </div>
              <div className="md:col-span-2">
                <label className={labelCls} style={labelStyle}>Notes</label>
                <textarea
                  value={followUpForm.notes}
                  onChange={(e) => setFollowUpForm((f) => ({ ...f, notes: e.target.value }))}
                  rows={3}
                  className={inputCls}
                  style={inputStyle}
                  placeholder="Any additional delivery notes..."
                />
              </div>
            </div>
          </CardContent>
        </Card>

        <div className="flex gap-3 mt-6">
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 text-white text-sm font-medium px-4 py-2 rounded-lg disabled:opacity-50 transition-colors duration-150"
            style={{ background: "var(--accent)" }}
          >
            <Save size={14} />
            {saving ? "Saving..." : "Record Follow Up"}
          </button>
          <button
            type="button"
            onClick={() => router.push(`/operations/dispatch-advice/${daId}`)}
            className="inline-flex items-center gap-2 border text-sm px-4 py-2 rounded-lg transition-colors duration-150"
            style={{ background: "var(--bg-card)", borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
          >
            <X size={16} /> Cancel
          </button>
        </div>
      </form>
    </div>
  );
}
