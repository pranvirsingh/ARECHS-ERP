"use client";

import { useEffect, useState, useCallback } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DataTable } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { showToast } from "@/components/ui/toast";
import { Skeleton } from "@/components/ui/loading";
import { BookOpen, Factory, Package, Thermometer, Save } from "lucide-react";

interface SOP {
  id: string;
  sop_name: string;
  reactor_id: string;
  product_id: string | null;
  product_name: string | null;
  description: string | null;
  plant_type: string;
  is_active: boolean;
  raw_materials?: SOPRawMaterial[];
  parameters?: SOPParameter[];
}

interface SOPRawMaterial {
  id: string;
  raw_material_name: string;
  raw_material_id: string | null;
  quantity: string;
  unit: string | null;
}

interface SOPParameter {
  id: string;
  parameter_name: string;
  min_value: string | null;
  max_value: string | null;
  unit: string | null;
}

interface Reactor {
  id: string;
  reactor_name: string;
}

const PLANT_BADGE: Record<string, "info" | "warning"> = {
  polymer: "info",
  ms_plant: "warning",
};

export default function SOPDetailPage() {
  const params = useParams();
  const sopId = params.id as string;

  const [sop, setSOP] = useState<SOP | null>(null);
  const [reactor, setReactor] = useState<Reactor | null>(null);
  const [loading, setLoading] = useState(true);
  const [editingRM, setEditingRM] = useState<string | null>(null);
  const [editForm, setEditForm] = useState({ quantity: "", unit: "" });
  const [saving, setSaving] = useState(false);

  const loadSOP = useCallback(async () => {
    try {
      // Fetch all SOPs and find by id
      const sopsRes = await api.get("/api/production/sops");
      if (sopsRes.ok) {
        const allSOPs: SOP[] = await sopsRes.json();
        const found = allSOPs.find((s) => s.id === sopId);
        if (found) {
          setSOP(found);
          // Fetch reactor info
          if (found.reactor_id) {
            const rRes = await api.get("/api/production/reactors");
            if (rRes.ok) {
              const reactors: Reactor[] = await rRes.json();
              setReactor(reactors.find((r) => r.id === found.reactor_id) || null);
            }
          }
        }
      }
    } catch {
      // handle silently
    } finally {
      setLoading(false);
    }
  }, [sopId]);

  useEffect(() => {
    loadSOP();
  }, [loadSOP]);

  function startEditRM(rm: SOPRawMaterial) {
    setEditingRM(rm.id);
    setEditForm({ quantity: rm.quantity, unit: rm.unit || "" });
  }

  async function handleSaveRM(rmId: string) {
    setSaving(true);
    try {
      const res = await api.put(`/api/production/sops/${sopId}/raw-materials/${rmId}`, {
        quantity: Number(editForm.quantity),
        unit: editForm.unit || null,
      });
      if (res.ok) {
        showToast("Raw material updated", "success");
        setEditingRM(null);
        await loadSOP();
      } else {
        showToast("Failed to update", "error");
      }
    } catch {
      showToast("Network error", "error");
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <div>
        <PageHeader
          title="Loading..."
          breadcrumbs={[
            { label: "Production", href: "/production" },
            { label: "SOPs", href: "/production/sops" },
          ]}
        />
        <div className="space-y-4">
          <Skeleton className="h-32 w-full" />
          <Skeleton className="h-48 w-full" />
        </div>
      </div>
    );
  }

  if (!sop) {
    return (
      <div>
        <PageHeader
          title="SOP Not Found"
          breadcrumbs={[
            { label: "Production", href: "/production" },
            { label: "SOPs", href: "/production/sops" },
          ]}
        />
        <p className="text-sm" style={{ color: "var(--error)" }}>SOP not found.</p>
      </div>
    );
  }

  const inputCls = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors duration-150";
  const inputStyle: React.CSSProperties = {
    background: "var(--bg-elevated)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  const infoFields = [
    { label: "Reactor", value: reactor?.reactor_name || sop.reactor_id, icon: Factory },
    { label: "Product", value: sop.product_name || sop.product_id || "\u2014", icon: Package },
    {
      label: "Plant Type",
      value: (
        <Badge variant={PLANT_BADGE[sop.plant_type] || "default"}>
          {sop.plant_type.replace(/_/g, " ")}
        </Badge>
      ),
    },
    {
      label: "Status",
      value: (
        <Badge variant={sop.is_active ? "success" : "error"}>
          {sop.is_active ? "Active" : "Inactive"}
        </Badge>
      ),
    },
  ];

  const rmColumns = [
    { key: "raw_material_name", label: "Material", sortable: true },
    { key: "raw_material_id", label: "Material ID" },
    {
      key: "quantity",
      label: "Quantity",
      render: (row: Record<string, unknown>) => {
        const rm = row as unknown as SOPRawMaterial;
        if (editingRM === rm.id) {
          return (
            <input
              type="number"
              step="0.01"
              value={editForm.quantity}
              onChange={(e) => setEditForm((prev) => ({ ...prev, quantity: e.target.value }))}
              className="w-24 rounded border px-2 py-1 text-sm outline-none"
              style={inputStyle}
              onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
              onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
            />
          );
        }
        return rm.quantity;
      },
    },
    {
      key: "unit",
      label: "Unit",
      render: (row: Record<string, unknown>) => {
        const rm = row as unknown as SOPRawMaterial;
        if (editingRM === rm.id) {
          return (
            <input
              type="text"
              value={editForm.unit}
              onChange={(e) => setEditForm((prev) => ({ ...prev, unit: e.target.value }))}
              className="w-20 rounded border px-2 py-1 text-sm outline-none"
              style={inputStyle}
              onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
              onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
            />
          );
        }
        return rm.unit || "\u2014";
      },
    },
    {
      key: "actions",
      label: "Actions",
      render: (row: Record<string, unknown>) => {
        const rm = row as unknown as SOPRawMaterial;
        if (editingRM === rm.id) {
          return (
            <div className="flex items-center gap-2">
              <button
                onClick={(e) => { e.stopPropagation(); handleSaveRM(rm.id); }}
                disabled={saving}
                className="inline-flex items-center gap-1 text-xs font-medium transition-colors duration-150"
                style={{ color: "var(--success)" }}
              >
                <Save size={12} />
                {saving ? "Saving..." : "Save"}
              </button>
              <button
                onClick={(e) => { e.stopPropagation(); setEditingRM(null); }}
                className="text-xs font-medium transition-colors duration-150"
                style={{ color: "var(--text-muted)" }}
              >
                Cancel
              </button>
            </div>
          );
        }
        return (
          <button
            onClick={(e) => { e.stopPropagation(); startEditRM(rm); }}
            className="text-xs font-medium transition-colors duration-150"
            style={{ color: "var(--accent)" }}
          >
            Edit
          </button>
        );
      },
    },
  ];

  const paramColumns = [
    { key: "parameter_name", label: "Parameter", sortable: true },
    { key: "min_value", label: "Min Value" },
    { key: "max_value", label: "Max Value" },
    { key: "unit", label: "Unit" },
  ];

  return (
    <div>
      <PageHeader
        title={sop.sop_name}
        subtitle={sop.description || undefined}
        breadcrumbs={[
          { label: "Production", href: "/production" },
          { label: "SOPs", href: "/production/sops" },
          { label: sop.sop_name },
        ]}
      />

      {/* Info card */}
      <Card className="mb-6">
        <CardContent className="p-4">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            {infoFields.map((f) => (
              <div key={f.label}>
                <p className="text-[11px] uppercase tracking-wider mb-1" style={{ color: "var(--text-faint)" }}>
                  {f.label}
                </p>
                {typeof f.value === "string" ? (
                  <p className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                    {f.value}
                  </p>
                ) : (
                  f.value
                )}
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* Raw Materials */}
      <Card className="mb-6">
        <CardHeader>
          <CardTitle>Raw Materials</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <DataTable
            columns={rmColumns}
            data={(sop.raw_materials || [])}
            emptyMessage="No raw materials defined for this SOP"
            emptyIcon={Package}
          />
        </CardContent>
      </Card>

      {/* Parameter Ranges */}
      <Card>
        <CardHeader>
          <CardTitle>Parameter Ranges</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <DataTable
            columns={paramColumns}
            data={(sop.parameters || [])}
            emptyMessage="No parameter ranges defined"
            emptyIcon={Thermometer}
          />
        </CardContent>
      </Card>
    </div>
  );
}
