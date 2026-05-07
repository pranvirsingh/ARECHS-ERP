"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Save, Plus, X } from "lucide-react";

interface VoucherLine {
  ledger_name: string;
  debit: number;
  credit: number;
}

export default function NewVoucherPage() {
  const router = useRouter();
  const [voucherType, setVoucherType] = useState("journal");
  const [narration, setNarration] = useState("");
  const [voucherDate, setVoucherDate] = useState(() => new Date().toISOString().split("T")[0]);
  const [lines, setLines] = useState<VoucherLine[]>([
    { ledger_name: "", debit: 0, credit: 0 },
    { ledger_name: "", debit: 0, credit: 0 },
  ]);
  const [saving, setSaving] = useState(false);

  const totalDebit = lines.reduce((s, l) => s + l.debit, 0);
  const totalCredit = lines.reduce((s, l) => s + l.credit, 0);
  const balanced = Math.abs(totalDebit - totalCredit) < 0.01;

  const addLine = () => setLines([...lines, { ledger_name: "", debit: 0, credit: 0 }]);
  const removeLine = (i: number) => {
    if (lines.length <= 2) return;
    setLines(lines.filter((_, idx) => idx !== i));
  };
  const updateLine = (i: number, field: string, value: string | number) => {
    const updated = [...lines];
    updated[i] = { ...updated[i], [field]: value };
    setLines(updated);
  };

  const handleSave = async () => {
    if (!narration.trim()) {
      showToast("Narration is required", "warning");
      return;
    }
    if (!balanced) {
      showToast("Debits and credits must balance", "warning");
      return;
    }
    if (lines.some((l) => !l.ledger_name.trim())) {
      showToast("All lines must have a ledger name", "warning");
      return;
    }
    setSaving(true);
    try {
      const resp = await api.post("/api/finance/vouchers", {
        voucher_type: voucherType,
        narration,
        voucher_date: voucherDate,
        lines,
      });
      if (resp.ok) {
        showToast("Voucher created", "success");
        router.push("/finance/vouchers");
      } else {
        const err = await resp.json().catch(() => null);
        showToast(err?.detail || "Failed to create voucher", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setSaving(false);
    }
  };

  const formatCurrency = (val: number) =>
    new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(val);

  const inputStyle = {
    background: "var(--bg-primary)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  return (
    <div>
      <PageHeader
        title="New Voucher"
        breadcrumbs={[
          { label: "Finance", href: "/finance" },
          { label: "Vouchers", href: "/finance/vouchers" },
          { label: "New" },
        ]}
      />

      <div className="space-y-4">
        <Card>
          <CardContent className="p-6">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>
                  Voucher Type
                </label>
                <select
                  value={voucherType}
                  onChange={(e) => setVoucherType(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                  style={inputStyle}
                >
                  <option value="journal">Journal</option>
                  <option value="payment">Payment</option>
                  <option value="receipt">Receipt</option>
                  <option value="contra">Contra</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Date</label>
                <input
                  type="date"
                  value={voucherDate}
                  onChange={(e) => setVoucherDate(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                  style={inputStyle}
                />
              </div>
              <div>
                <label className="block text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Narration</label>
                <input
                  type="text"
                  value={narration}
                  onChange={(e) => setNarration(e.target.value)}
                  placeholder="Description of this entry"
                  className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                  style={inputStyle}
                />
              </div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between w-full">
              <CardTitle>Debit / Credit Lines</CardTitle>
              <button onClick={addLine} className="text-xs font-medium flex items-center gap-1" style={{ color: "var(--accent)" }}>
                <Plus size={14} /> Add Line
              </button>
            </div>
          </CardHeader>
          <CardContent>
            <div className="space-y-3">
              {lines.map((line, i) => (
                <div key={i} className="flex gap-3 items-end">
                  <div className="flex-1">
                    <label className="block text-xs mb-1" style={{ color: "var(--text-muted)" }}>Ledger</label>
                    <input
                      type="text"
                      value={line.ledger_name}
                      onChange={(e) => updateLine(i, "ledger_name", e.target.value)}
                      placeholder="Ledger name"
                      className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                      style={inputStyle}
                    />
                  </div>
                  <div className="w-36">
                    <label className="block text-xs mb-1" style={{ color: "var(--text-muted)" }}>Debit</label>
                    <input
                      type="number"
                      min="0"
                      value={line.debit || ""}
                      onChange={(e) => updateLine(i, "debit", Number(e.target.value) || 0)}
                      className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                      style={inputStyle}
                    />
                  </div>
                  <div className="w-36">
                    <label className="block text-xs mb-1" style={{ color: "var(--text-muted)" }}>Credit</label>
                    <input
                      type="number"
                      min="0"
                      value={line.credit || ""}
                      onChange={(e) => updateLine(i, "credit", Number(e.target.value) || 0)}
                      className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                      style={inputStyle}
                    />
                  </div>
                  <button
                    onClick={() => removeLine(i)}
                    disabled={lines.length <= 2}
                    className="p-2 rounded disabled:opacity-30"
                    style={{ color: "var(--error)" }}
                  >
                    <X size={16} />
                  </button>
                </div>
              ))}
            </div>
            <div
              className="flex justify-end gap-6 mt-4 pt-3 border-t text-sm font-medium"
              style={{ borderColor: "var(--border-primary)" }}
            >
              <span style={{ color: "var(--text-primary)" }}>Debit: {formatCurrency(totalDebit)}</span>
              <span style={{ color: "var(--text-primary)" }}>Credit: {formatCurrency(totalCredit)}</span>
              <span style={{ color: balanced ? "var(--success)" : "var(--error)" }}>
                {balanced ? "Balanced" : `Difference: ${formatCurrency(Math.abs(totalDebit - totalCredit))}`}
              </span>
            </div>
          </CardContent>
        </Card>

        <div className="flex gap-3">
          <button
            onClick={handleSave}
            disabled={saving || !balanced}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Save size={16} />
            {saving ? "Creating..." : "Create Voucher"}
          </button>
          <button
            onClick={() => router.push("/finance/vouchers")}
            className="px-4 py-2 rounded-lg border text-sm font-medium"
            style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
          >
            Cancel
          </button>
        </div>
      </div>
    </div>
  );
}
