"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Save } from "lucide-react";

export default function NewSampleRequisitionPage() {
  const router = useRouter();
  const [form, setForm] = useState({
    product_name: "",
    customer_name: "",
    quantity: "",
    unit: "kg",
    purpose: "",
    special_instructions: "",
    delivery_address: "",
    expected_date: "",
  });
  const [saving, setSaving] = useState(false);

  const handleChange = (field: string, value: string) => {
    setForm((prev) => ({ ...prev, [field]: value }));
  };

  const handleSave = async () => {
    if (!form.product_name.trim()) {
      showToast("Product name is required", "warning");
      return;
    }
    if (!form.quantity.trim()) {
      showToast("Quantity is required", "warning");
      return;
    }
    setSaving(true);
    try {
      const resp = await api.post("/api/samples/requisitions", form);
      if (resp.ok) {
        const data = await resp.json();
        showToast("Sample requisition created", "success");
        router.push(`/samples/${data.id}`);
      } else {
        const err = await resp.json().catch(() => null);
        showToast(err?.detail || "Failed to create requisition", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setSaving(false);
    }
  };

  const inputStyle = {
    background: "var(--bg-primary)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  return (
    <div>
      <PageHeader
        title="New Sample Requisition"
        breadcrumbs={[
          { label: "Samples", href: "/samples" },
          { label: "New" },
        ]}
      />

      <Card>
        <CardContent className="p-6">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                Product Name
              </label>
              <input
                type="text"
                value={form.product_name}
                onChange={(e) => handleChange("product_name", e.target.value)}
                className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                style={inputStyle}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                Customer Name
              </label>
              <input
                type="text"
                value={form.customer_name}
                onChange={(e) => handleChange("customer_name", e.target.value)}
                className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                style={inputStyle}
              />
            </div>
            <div className="flex gap-3">
              <div className="flex-1">
                <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                  Quantity
                </label>
                <input
                  type="text"
                  value={form.quantity}
                  onChange={(e) => handleChange("quantity", e.target.value)}
                  placeholder="e.g. 500"
                  className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                  style={inputStyle}
                />
              </div>
              <div className="w-24">
                <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                  Unit
                </label>
                <select
                  value={form.unit}
                  onChange={(e) => handleChange("unit", e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                  style={inputStyle}
                >
                  <option value="kg">kg</option>
                  <option value="g">g</option>
                  <option value="l">L</option>
                  <option value="ml">mL</option>
                  <option value="pcs">pcs</option>
                </select>
              </div>
            </div>
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                Expected Date
              </label>
              <input
                type="date"
                value={form.expected_date}
                onChange={(e) => handleChange("expected_date", e.target.value)}
                className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                style={inputStyle}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                Purpose
              </label>
              <input
                type="text"
                value={form.purpose}
                onChange={(e) => handleChange("purpose", e.target.value)}
                placeholder="e.g. Customer trial, Exhibition"
                className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                style={inputStyle}
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                Delivery Address
              </label>
              <input
                type="text"
                value={form.delivery_address}
                onChange={(e) => handleChange("delivery_address", e.target.value)}
                className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                style={inputStyle}
              />
            </div>
          </div>

          <div className="mt-4">
            <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
              Special Instructions
            </label>
            <textarea
              value={form.special_instructions}
              onChange={(e) => handleChange("special_instructions", e.target.value)}
              rows={3}
              className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
              style={inputStyle}
            />
          </div>

          <div className="flex gap-3 mt-6">
            <button
              onClick={handleSave}
              disabled={saving}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
              style={{ background: "var(--accent)", color: "#fff" }}
            >
              <Save size={16} />
              {saving ? "Creating..." : "Create Requisition"}
            </button>
            <button
              onClick={() => router.push("/samples")}
              className="px-4 py-2 rounded-lg border text-sm font-medium"
              style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
            >
              Cancel
            </button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
