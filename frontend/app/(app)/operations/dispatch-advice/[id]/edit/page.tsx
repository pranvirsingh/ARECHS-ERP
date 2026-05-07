"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Skeleton } from "@/components/ui/loading";
import { EmptyState } from "@/components/ui/empty-state";
import { Plus, Trash2, Save, X, Package } from "lucide-react";

interface LineItem {
  key: number;
  id?: string;
  product_id: string;
  description_of_goods: string;
  packing: string;
  quantity: string;
  rate: string;
  basic_value: string;
  amount_charged_to_customer: string;
}

let lineKeyCounter = 1000;

function emptyLine(): LineItem {
  return {
    key: lineKeyCounter++,
    product_id: "",
    description_of_goods: "",
    packing: "",
    quantity: "",
    rate: "",
    basic_value: "",
    amount_charged_to_customer: "",
  };
}

const inputCls =
  "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors duration-150";
const inputStyle: React.CSSProperties = {
  background: "var(--bg-card)",
  borderColor: "var(--border-primary)",
  color: "var(--text-primary)",
};
const labelCls = "block text-xs font-medium uppercase tracking-wider mb-1";
const labelStyle: React.CSSProperties = { color: "var(--text-muted)" };
const lineInputCls = "rounded border px-2 py-1.5 text-sm outline-none transition-colors duration-150";

export default function DAEditPage() {
  const params = useParams();
  const router = useRouter();
  const daId = params.id as string;

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notDraft, setNotDraft] = useState(false);

  const [form, setForm] = useState({
    da_type: "",
    dispatch_from_id: "",
    invoice_type: "",
    dispatch_to_customer_code: "",
    dispatch_to_name: "",
    dispatch_to_address: "",
    dispatch_to_city: "",
    dispatch_to_country: "",
    dispatch_to_pincode: "",
    invoice_to_customer_code: "",
    invoice_to_name: "",
    invoice_to_address: "",
    invoice_to_city: "",
    terms_of_payment: "",
    terms_of_delivery: "",
    buyers_reference: "",
    po_date: "",
    dispatch_through: "",
    destination: "",
    lr_basis: "",
    delivery_basis: "",
    remarks: "",
    due_on: "",
    dispatch_by_date: "",
  });

  const [lineItems, setLineItems] = useState<LineItem[]>([emptyLine()]);

  useEffect(() => {
    async function load() {
      try {
        const resp = await api.get(`/api/operations/dispatch-advice/${daId}`);
        if (resp.ok) {
          const da = await resp.json();
          if (da.status !== "draft") {
            setNotDraft(true);
            setLoading(false);
            return;
          }
          setForm({
            da_type: da.da_type || "",
            dispatch_from_id: da.dispatch_from_id || "",
            invoice_type: da.invoice_type || "",
            dispatch_to_customer_code: da.dispatch_to_customer_code || "",
            dispatch_to_name: da.dispatch_to_name || "",
            dispatch_to_address: da.dispatch_to_address || "",
            dispatch_to_city: da.dispatch_to_city || "",
            dispatch_to_country: da.dispatch_to_country || "",
            dispatch_to_pincode: da.dispatch_to_pincode || "",
            invoice_to_customer_code: da.invoice_to_customer_code || "",
            invoice_to_name: da.invoice_to_name || "",
            invoice_to_address: da.invoice_to_address || "",
            invoice_to_city: da.invoice_to_city || "",
            terms_of_payment: da.terms_of_payment || "",
            terms_of_delivery: da.terms_of_delivery || "",
            buyers_reference: da.buyers_reference || "",
            po_date: da.po_date || "",
            dispatch_through: da.dispatch_through || "",
            destination: da.destination || "",
            lr_basis: da.lr_basis || "",
            delivery_basis: da.delivery_basis || "",
            remarks: da.remarks || "",
            due_on: da.due_on || "",
            dispatch_by_date: da.dispatch_by_date || "",
          });
          if (da.line_items && da.line_items.length > 0) {
            setLineItems(
              da.line_items.map((li: Record<string, unknown>) => ({
                key: lineKeyCounter++,
                id: li.id as string,
                product_id: (li.product_id as string) || "",
                description_of_goods: (li.description_of_goods as string) || "",
                packing: (li.packing as string) || "",
                quantity: li.quantity != null ? String(li.quantity) : "",
                rate: li.rate != null ? String(li.rate) : "",
                basic_value: li.basic_value != null ? String(li.basic_value) : "",
                amount_charged_to_customer: li.amount_charged_to_customer != null ? String(li.amount_charged_to_customer) : "",
              }))
            );
          }
        } else {
          setError("Failed to load dispatch advice");
        }
      } catch {
        setError("Connection error");
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [daId]);

  function updateForm(field: string, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  function updateLine(key: number, field: string, value: string) {
    setLineItems((prev) =>
      prev.map((li) => (li.key === key ? { ...li, [field]: value } : li))
    );
  }

  function addLine() {
    setLineItems((prev) => [...prev, emptyLine()]);
  }

  function removeLine(key: number) {
    setLineItems((prev) => (prev.length > 1 ? prev.filter((li) => li.key !== key) : prev));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError("");

    const payload = {
      da_type: form.da_type || null,
      dispatch_from_id: form.dispatch_from_id || null,
      invoice_type: form.invoice_type || null,
      dispatch_to_customer_code: form.dispatch_to_customer_code || null,
      dispatch_to_name: form.dispatch_to_name || null,
      dispatch_to_address: form.dispatch_to_address || null,
      dispatch_to_city: form.dispatch_to_city || null,
      dispatch_to_country: form.dispatch_to_country || null,
      dispatch_to_pincode: form.dispatch_to_pincode || null,
      invoice_to_customer_code: form.invoice_to_customer_code || null,
      invoice_to_name: form.invoice_to_name || null,
      invoice_to_address: form.invoice_to_address || null,
      invoice_to_city: form.invoice_to_city || null,
      terms_of_payment: form.terms_of_payment || null,
      terms_of_delivery: form.terms_of_delivery || null,
      buyers_reference: form.buyers_reference || null,
      po_date: form.po_date || null,
      dispatch_through: form.dispatch_through || null,
      destination: form.destination || null,
      lr_basis: form.lr_basis || null,
      delivery_basis: form.delivery_basis || null,
      remarks: form.remarks || null,
      due_on: form.due_on || null,
      dispatch_by_date: form.dispatch_by_date || null,
      line_items: lineItems
        .filter((li) => li.description_of_goods || li.quantity || li.product_id)
        .map((li) => ({
          product_id: li.product_id || null,
          description_of_goods: li.description_of_goods || null,
          packing: li.packing || null,
          quantity: li.quantity ? Number(li.quantity) : null,
          rate: li.rate ? Number(li.rate) : null,
          basic_value: li.basic_value ? Number(li.basic_value) : null,
          amount_charged_to_customer: li.amount_charged_to_customer
            ? Number(li.amount_charged_to_customer)
            : null,
        })),
    };

    try {
      const resp = await api.put(`/api/operations/dispatch-advice/${daId}`, payload);
      if (resp.ok) {
        showToast("Dispatch advice updated successfully", "success");
        router.push(`/operations/dispatch-advice/${daId}`);
      } else {
        const errData = await resp.json().catch(() => null);
        setError(errData?.detail || "Failed to update dispatch advice");
        showToast(errData?.detail || "Failed to update", "error");
      }
    } catch {
      setError("Connection error");
      showToast("Connection error", "error");
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  if (notDraft) {
    return (
      <EmptyState
        icon={Package}
        title="Only draft DAs can be edited"
        description="This dispatch advice is no longer in draft status."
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
        title="Edit Dispatch Advice"
        subtitle="Modify this draft dispatch advice."
        breadcrumbs={[
          { label: "Operations", href: "/operations" },
          { label: "Dispatch Advice", href: "/operations/dispatch-advice" },
          { label: "Edit" },
        ]}
      />

      {error && (
        <div
          className="flex items-center gap-2 p-3 rounded-lg border text-sm"
          style={{ background: "var(--error-bg)", borderColor: "var(--error)", color: "var(--error)" }}
        >
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-6">
        <Card>
          <CardHeader><CardTitle>Header</CardTitle></CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <label className={labelCls} style={labelStyle}>DA Type</label>
                <select value={form.da_type} onChange={(e) => updateForm("da_type", e.target.value)} className={inputCls} style={inputStyle}>
                  <option value="">Select type</option>
                  <option value="domestic">Domestic</option>
                  <option value="export">Export</option>
                  <option value="sample">Sample</option>
                </select>
              </div>
              <div>
                <label className={labelCls} style={labelStyle}>Dispatch From (Org Node ID)</label>
                <input type="text" value={form.dispatch_from_id} onChange={(e) => updateForm("dispatch_from_id", e.target.value)} className={inputCls} style={inputStyle} />
              </div>
              <div>
                <label className={labelCls} style={labelStyle}>Invoice Type</label>
                <select value={form.invoice_type} onChange={(e) => updateForm("invoice_type", e.target.value)} className={inputCls} style={inputStyle}>
                  <option value="">Select type</option>
                  <option value="tax_invoice">Tax Invoice</option>
                  <option value="proforma">Proforma</option>
                  <option value="commercial">Commercial Invoice</option>
                </select>
              </div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Dispatch To</CardTitle></CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div><label className={labelCls} style={labelStyle}>Customer Code</label><input type="text" value={form.dispatch_to_customer_code} onChange={(e) => updateForm("dispatch_to_customer_code", e.target.value)} className={inputCls} style={inputStyle} /></div>
              <div><label className={labelCls} style={labelStyle}>Name</label><input type="text" value={form.dispatch_to_name} onChange={(e) => updateForm("dispatch_to_name", e.target.value)} className={inputCls} style={inputStyle} /></div>
              <div className="md:col-span-2"><label className={labelCls} style={labelStyle}>Address</label><input type="text" value={form.dispatch_to_address} onChange={(e) => updateForm("dispatch_to_address", e.target.value)} className={inputCls} style={inputStyle} /></div>
              <div><label className={labelCls} style={labelStyle}>City</label><input type="text" value={form.dispatch_to_city} onChange={(e) => updateForm("dispatch_to_city", e.target.value)} className={inputCls} style={inputStyle} /></div>
              <div><label className={labelCls} style={labelStyle}>Country</label><input type="text" value={form.dispatch_to_country} onChange={(e) => updateForm("dispatch_to_country", e.target.value)} className={inputCls} style={inputStyle} /></div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Invoice To</CardTitle></CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div><label className={labelCls} style={labelStyle}>Customer Code</label><input type="text" value={form.invoice_to_customer_code} onChange={(e) => updateForm("invoice_to_customer_code", e.target.value)} className={inputCls} style={inputStyle} /></div>
              <div><label className={labelCls} style={labelStyle}>Name</label><input type="text" value={form.invoice_to_name} onChange={(e) => updateForm("invoice_to_name", e.target.value)} className={inputCls} style={inputStyle} /></div>
              <div className="md:col-span-2"><label className={labelCls} style={labelStyle}>Address</label><input type="text" value={form.invoice_to_address} onChange={(e) => updateForm("invoice_to_address", e.target.value)} className={inputCls} style={inputStyle} /></div>
              <div><label className={labelCls} style={labelStyle}>City</label><input type="text" value={form.invoice_to_city} onChange={(e) => updateForm("invoice_to_city", e.target.value)} className={inputCls} style={inputStyle} /></div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Commercial</CardTitle></CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div><label className={labelCls} style={labelStyle}>Terms of Payment</label><input type="text" value={form.terms_of_payment} onChange={(e) => updateForm("terms_of_payment", e.target.value)} className={inputCls} style={inputStyle} /></div>
              <div><label className={labelCls} style={labelStyle}>Terms of Delivery</label><input type="text" value={form.terms_of_delivery} onChange={(e) => updateForm("terms_of_delivery", e.target.value)} className={inputCls} style={inputStyle} /></div>
              <div><label className={labelCls} style={labelStyle}>Buyer&apos;s Reference</label><input type="text" value={form.buyers_reference} onChange={(e) => updateForm("buyers_reference", e.target.value)} className={inputCls} style={inputStyle} /></div>
              <div><label className={labelCls} style={labelStyle}>PO Date</label><input type="date" value={form.po_date} onChange={(e) => updateForm("po_date", e.target.value)} className={inputCls} style={inputStyle} /></div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Transport</CardTitle></CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div><label className={labelCls} style={labelStyle}>Dispatch Through</label><input type="text" value={form.dispatch_through} onChange={(e) => updateForm("dispatch_through", e.target.value)} className={inputCls} style={inputStyle} /></div>
              <div><label className={labelCls} style={labelStyle}>Destination</label><input type="text" value={form.destination} onChange={(e) => updateForm("destination", e.target.value)} className={inputCls} style={inputStyle} /></div>
              <div><label className={labelCls} style={labelStyle}>LR Basis</label><input type="text" value={form.lr_basis} onChange={(e) => updateForm("lr_basis", e.target.value)} className={inputCls} style={inputStyle} /></div>
              <div><label className={labelCls} style={labelStyle}>Delivery Basis</label><input type="text" value={form.delivery_basis} onChange={(e) => updateForm("delivery_basis", e.target.value)} className={inputCls} style={inputStyle} /></div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0">
            <CardTitle>Line Items</CardTitle>
            <button type="button" onClick={addLine} className="inline-flex items-center gap-1.5 text-white text-sm font-medium px-3 py-1.5 rounded-lg transition-colors duration-150" style={{ background: "var(--accent)" }}>
              <Plus size={14} /> Add Line
            </button>
          </CardHeader>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b" style={{ borderColor: "var(--border-primary)" }}>
                    <th className="px-3 py-2 text-left text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>#</th>
                    <th className="px-3 py-2 text-left text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>Product ID</th>
                    <th className="px-3 py-2 text-left text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>Description</th>
                    <th className="px-3 py-2 text-left text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>Packing</th>
                    <th className="px-3 py-2 text-left text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>Qty</th>
                    <th className="px-3 py-2 text-left text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>Rate</th>
                    <th className="px-3 py-2 text-left text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>Basic Value</th>
                    <th className="px-3 py-2 text-left text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>Amount Charged</th>
                    <th className="px-3 py-2"></th>
                  </tr>
                </thead>
                <tbody>
                  {lineItems.map((li, idx) => (
                    <tr key={li.key} className="border-b" style={{ borderColor: "var(--border-subtle)" }}>
                      <td className="px-3 py-2" style={{ color: "var(--text-muted)" }}>{idx + 1}</td>
                      <td className="px-3 py-2"><input type="text" value={li.product_id} onChange={(e) => updateLine(li.key, "product_id", e.target.value)} className={`w-28 ${lineInputCls}`} style={inputStyle} /></td>
                      <td className="px-3 py-2"><input type="text" value={li.description_of_goods} onChange={(e) => updateLine(li.key, "description_of_goods", e.target.value)} className={`w-48 ${lineInputCls}`} style={inputStyle} /></td>
                      <td className="px-3 py-2"><input type="text" value={li.packing} onChange={(e) => updateLine(li.key, "packing", e.target.value)} className={`w-24 ${lineInputCls}`} style={inputStyle} /></td>
                      <td className="px-3 py-2"><input type="number" value={li.quantity} onChange={(e) => updateLine(li.key, "quantity", e.target.value)} className={`w-20 ${lineInputCls}`} style={inputStyle} /></td>
                      <td className="px-3 py-2"><input type="number" value={li.rate} onChange={(e) => updateLine(li.key, "rate", e.target.value)} className={`w-24 ${lineInputCls}`} style={inputStyle} /></td>
                      <td className="px-3 py-2"><input type="number" value={li.basic_value} onChange={(e) => updateLine(li.key, "basic_value", e.target.value)} className={`w-28 ${lineInputCls}`} style={inputStyle} /></td>
                      <td className="px-3 py-2"><input type="number" value={li.amount_charged_to_customer} onChange={(e) => updateLine(li.key, "amount_charged_to_customer", e.target.value)} className={`w-28 ${lineInputCls}`} style={inputStyle} /></td>
                      <td className="px-3 py-2">
                        <button type="button" onClick={() => removeLine(li.key)} className="p-1 transition-colors duration-150" style={{ color: "var(--error)" }}>
                          <Trash2 size={14} />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Other</CardTitle></CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div><label className={labelCls} style={labelStyle}>Due On</label><input type="date" value={form.due_on} onChange={(e) => updateForm("due_on", e.target.value)} className={inputCls} style={inputStyle} /></div>
              <div><label className={labelCls} style={labelStyle}>Dispatch By Date</label><input type="date" value={form.dispatch_by_date} onChange={(e) => updateForm("dispatch_by_date", e.target.value)} className={inputCls} style={inputStyle} /></div>
              <div className="md:col-span-3"><label className={labelCls} style={labelStyle}>Remarks</label><textarea value={form.remarks} onChange={(e) => updateForm("remarks", e.target.value)} rows={3} className={inputCls} style={inputStyle} /></div>
            </div>
          </CardContent>
        </Card>

        <div className="flex gap-3">
          <button type="submit" disabled={saving} className="inline-flex items-center gap-2 text-white text-sm font-medium px-4 py-2 rounded-lg disabled:opacity-50 transition-colors duration-150" style={{ background: "var(--accent)" }}>
            <Save size={16} />
            {saving ? "Saving..." : "Save Changes"}
          </button>
          <button type="button" onClick={() => router.push(`/operations/dispatch-advice/${daId}`)} className="inline-flex items-center gap-2 border text-sm px-4 py-2 rounded-lg transition-colors duration-150" style={{ background: "var(--bg-card)", borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}>
            <X size={16} /> Cancel
          </button>
        </div>
      </form>
    </div>
  );
}
