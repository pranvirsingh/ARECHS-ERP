"use client";

import { useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Plus } from "lucide-react";

interface Reactor {
  id: string;
  reactor_name: string;
}

interface SOP {
  id: string;
  sop_name: string;
}

interface Recipe {
  id: string;
  recipe_code: string;
  product_name: string | null;
}

export default function BatchCreatePage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const rdProjectId = searchParams.get("rd_project_id") || "";
  const prefilledProduct = searchParams.get("product") || "";

  const [reactors, setReactors] = useState<Reactor[]>([]);
  const [sops, setSOPs] = useState<SOP[]>([]);
  const [recipes, setRecipes] = useState<Recipe[]>([]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const [form, setForm] = useState({
    batch_no: "",
    product_name: prefilledProduct,
    product_id: "",
    reactor_id: "",
    sop_id: "",
    recipe_id: "",
    planned_qty: "",
    date_of_mfg: "",
    location: "",
    batch_description: "",
  });

  useEffect(() => {
    async function loadDropdowns() {
      try {
        const [rRes, sRes, recRes] = await Promise.all([
          api.get("/api/production/reactors"),
          api.get("/api/production/sops"),
          api.get("/api/production/recipes"),
        ]);
        if (rRes.ok) setReactors(await rRes.json());
        if (sRes.ok) setSOPs(await sRes.json());
        if (recRes.ok) {
          const recData = await recRes.json();
          setRecipes(Array.isArray(recData) ? recData : recData.items || []);
        }
      } catch {
        // dropdowns fail silently
      }
    }
    loadDropdowns();
  }, []);

  function updateField(field: string, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (!form.batch_no.trim()) {
      setError("Batch number is required.");
      return;
    }
    setSaving(true);
    try {
      const body: Record<string, unknown> = {
        batch_no: form.batch_no,
        product_name: form.product_name || null,
        product_id: form.product_id || null,
        planned_qty: form.planned_qty ? Number(form.planned_qty) : null,
        date_of_mfg: form.date_of_mfg || null,
        location: form.location || null,
        batch_description: form.batch_description || null,
      };
      if (form.reactor_id) body.reactor_id = form.reactor_id;
      if (form.sop_id) body.sop_id = form.sop_id;
      if (form.recipe_id) body.recipe_id = form.recipe_id;
      if (rdProjectId) body.rd_project_id = rdProjectId;

      const res = await api.post("/api/production/batches", body);
      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        setError(errData?.detail || "Failed to create batch.");
        return;
      }
      const created = await res.json();
      showToast("Batch created successfully", "success");
      router.push(`/production/batches/${created.id}`);
    } catch {
      setError("Network error. Please try again.");
    } finally {
      setSaving(false);
    }
  }

  const inputStyle: React.CSSProperties = {
    background: "var(--bg-elevated)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  const inputCls = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors duration-150";

  return (
    <div>
      <PageHeader
        title="New Batch"
        subtitle="Create a new production batch."
        breadcrumbs={[
          { label: "Production", href: "/production" },
          { label: "Batches", href: "/production/batches" },
          { label: "New" },
        ]}
      />

      {rdProjectId && (
        <div
          className="mb-4 max-w-2xl p-3 rounded-lg border text-sm"
          style={{
            background: "var(--info-bg, rgba(59,130,246,0.1))",
            borderColor: "var(--info, #3b82f6)",
            color: "var(--info, #3b82f6)",
          }}
        >
          This batch will be linked to R&D project{prefilledProduct ? ` (${prefilledProduct})` : ""}.
        </div>
      )}

      <Card className="max-w-2xl">
        <CardContent className="p-6">
          {error && (
            <div
              className="mb-4 p-3 rounded-lg border text-sm"
              style={{
                background: "var(--error-bg)",
                borderColor: "var(--error)",
                color: "var(--error)",
              }}
            >
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit}>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                  Batch No. *
                </label>
                <input
                  type="text"
                  value={form.batch_no}
                  onChange={(e) => updateField("batch_no", e.target.value)}
                  className={inputCls}
                  style={inputStyle}
                  onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                  onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                  required
                />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                  Product Name
                </label>
                <input
                  type="text"
                  value={form.product_name}
                  onChange={(e) => updateField("product_name", e.target.value)}
                  className={inputCls}
                  style={inputStyle}
                  onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                  onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                  Product ID
                </label>
                <input
                  type="text"
                  value={form.product_id}
                  onChange={(e) => updateField("product_id", e.target.value)}
                  className={inputCls}
                  style={inputStyle}
                  onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                  onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                  Reactor
                </label>
                <select
                  value={form.reactor_id}
                  onChange={(e) => updateField("reactor_id", e.target.value)}
                  className={inputCls}
                  style={inputStyle}
                  onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                  onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                >
                  <option value="">Select reactor...</option>
                  {reactors.map((r) => (
                    <option key={r.id} value={r.id}>{r.reactor_name}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                  SOP
                </label>
                <select
                  value={form.sop_id}
                  onChange={(e) => updateField("sop_id", e.target.value)}
                  className={inputCls}
                  style={inputStyle}
                  onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                  onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                >
                  <option value="">Select SOP...</option>
                  {sops.map((s) => (
                    <option key={s.id} value={s.id}>{s.sop_name}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                  Recipe
                </label>
                <select
                  value={form.recipe_id}
                  onChange={(e) => updateField("recipe_id", e.target.value)}
                  className={inputCls}
                  style={inputStyle}
                  onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                  onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                >
                  <option value="">Select recipe...</option>
                  {recipes.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.recipe_code} {r.product_name ? `(${r.product_name})` : ""}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                  Planned Qty
                </label>
                <input
                  type="number"
                  step="0.01"
                  value={form.planned_qty}
                  onChange={(e) => updateField("planned_qty", e.target.value)}
                  className={inputCls}
                  style={inputStyle}
                  onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                  onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                  Production Date
                </label>
                <input
                  type="date"
                  value={form.date_of_mfg}
                  onChange={(e) => updateField("date_of_mfg", e.target.value)}
                  className={inputCls}
                  style={inputStyle}
                  onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                  onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                  Location
                </label>
                <input
                  type="text"
                  value={form.location}
                  onChange={(e) => updateField("location", e.target.value)}
                  className={inputCls}
                  style={inputStyle}
                  onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                  onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                />
              </div>
            </div>

            <div className="mt-4">
              <label className="block text-sm font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                Remarks
              </label>
              <textarea
                value={form.batch_description}
                onChange={(e) => updateField("batch_description", e.target.value)}
                rows={3}
                className={inputCls}
                style={inputStyle}
                onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
              />
            </div>

            <div className="mt-6 flex gap-3">
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium text-white disabled:opacity-50 transition-colors duration-150"
                style={{ background: "var(--accent)" }}
              >
                <Plus size={16} />
                {saving ? "Creating..." : "Create Batch"}
              </button>
              <Link
                href="/production/batches"
                className="rounded-lg border px-4 py-2 text-sm transition-colors duration-150"
                style={{
                  background: "var(--bg-elevated)",
                  borderColor: "var(--border-primary)",
                  color: "var(--text-secondary)",
                }}
              >
                Cancel
              </Link>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
