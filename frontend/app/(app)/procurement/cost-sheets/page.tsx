"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { showToast } from "@/components/ui/toast";
import { Calculator, Search, AlertTriangle, TrendingUp, X } from "lucide-react";
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from "recharts";

interface RmItem {
  raw_material_name: string;
  quantity: number;
  unit: string;
  unit_price: number;
  line_cost: number;
  price_available: boolean;
}

interface CostResult {
  product_name: string;
  recipe_code: string;
  batch_size: number;
  rm_items: RmItem[];
  missing_prices: string[];
  total_rm_cost_batch: number;
  rm_cost_per_kg: number;
  power_and_fuel: number;
  labor: number;
  packing_cost: number;
  other_overhead: number;
  finished_good_cost: number;
  minimum_selling_price: number;
  list_price: number;
  recommended_selling_price: number;
  error?: string;
}

interface PricePoint { date: string; price: number; old_price: number | null; }
interface CostSheet {
  id: string; product_name: string; finished_good_cost: number;
  minimum_selling_price: number; list_price: number;
  recommended_selling_price: number; is_current: boolean; effective_date: string;
}

/** Format as INR */
const inr = (v: number) => "\u20B9" + v.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export default function CostSheetsPage() {
  const { user } = useAuth();
  const [searchQuery, setSearchQuery] = useState("");
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [searchTimeout, setSearchTimeoutState] = useState<NodeJS.Timeout | null>(null);
  const [calculating, setCalculating] = useState(false);
  const [result, setResult] = useState<CostResult | null>(null);
  const [savedSheets, setSavedSheets] = useState<CostSheet[]>([]);
  const [loadingSheets, setLoadingSheets] = useState(true);
  const [priceChart, setPriceChart] = useState<{ material: string; history: PricePoint[] } | null>(null);

  useEffect(() => { loadSavedSheets(); }, []);

  async function loadSavedSheets() {
    setLoadingSheets(true);
    try {
      const resp = await api.get("/api/procurement/cost-sheets");
      if (resp.ok) { const data = await resp.json(); setSavedSheets(Array.isArray(data) ? data : []); }
    } catch { /**/ } finally { setLoadingSheets(false); }
  }

  async function searchProducts(q: string) {
    try {
      const resp = await api.get(`/api/procurement/cost-sheets/products/search?q=${encodeURIComponent(q)}`);
      if (resp.ok) { const data = await resp.json(); setSuggestions(data.map((d: { name: string }) => d.name)); }
    } catch { /**/ }
  }

  function handleSearch(value: string) {
    setSearchQuery(value);
    if (searchTimeout) clearTimeout(searchTimeout);
    if (value.length >= 2) {
      setSearchTimeoutState(setTimeout(() => searchProducts(value), 300));
    } else { setSuggestions([]); }
  }

  async function calculateCost(productId: string) {
    setCalculating(true); setResult(null); setSuggestions([]); setPriceChart(null);
    try {
      const resp = await api.get(`/api/procurement/cost-sheets/${encodeURIComponent(productId)}/calculate`);
      if (resp.ok) {
        const data = await resp.json();
        if (data.error) showToast(data.error, "error"); else setResult(data);
      } else showToast("Failed to calculate", "error");
    } catch { showToast("Connection error", "error"); }
    finally { setCalculating(false); }
  }

  async function showPriceHistory(rmName: string) {
    try {
      const resp = await api.get(`/api/rm-price-history/${encodeURIComponent(rmName)}`);
      if (resp.ok) {
        const data = await resp.json();
        if (data.history && data.history.length > 0) {
          setPriceChart({
            material: data.material,
            history: data.history.map((h: PricePoint) => ({
              ...h,
              date: h.date ? new Date(h.date).toLocaleDateString("en-IN", { day: "2-digit", month: "short" }) : "",
            })),
          });
        } else {
          showToast(`No price history for ${rmName}`, "info");
        }
      }
    } catch { /**/ }
  }

  const inputStyle: React.CSSProperties = {
    background: "var(--bg-input)", borderColor: "var(--border-primary)", color: "var(--text-primary)",
  };

  return (
    <div>
      <PageHeader
        title="Product Costing"
        subtitle="Auto-calculate product costs from recipes and raw material market prices"
        breadcrumbs={[{ label: "Procurement", href: "/procurement" }, { label: "Cost Sheets" }]}
      />

      {/* Search */}
      <Card className="mb-4">
        <CardContent className="p-4">
          <div className="flex gap-3 items-end">
            <div className="flex-1 relative">
              <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
                Product / Recipe Code
              </label>
              <div className="relative">
                <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: "var(--text-faint)" }} />
                <input value={searchQuery} onChange={(e) => handleSearch(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && searchQuery && calculateCost(searchQuery)}
                  placeholder="Type product name, FP code, or recipe code..."
                  className="w-full rounded-lg border pl-10 pr-3 py-2.5 text-sm outline-none"
                  style={inputStyle} autoComplete="off" />
              </div>
              {suggestions.length > 0 && (
                <div className="absolute z-10 left-0 right-0 mt-1 rounded-lg border max-h-48 overflow-y-auto"
                  style={{ background: "var(--bg-card)", borderColor: "var(--border-primary)", boxShadow: "0 4px 12px rgba(0,0,0,0.15)" }}>
                  {suggestions.map((name) => (
                    <button key={name} type="button" onClick={() => { setSearchQuery(name); calculateCost(name); }}
                      className="w-full text-left px-3 py-2 text-sm transition-colors" style={{ color: "var(--text-primary)" }}
                      onMouseEnter={(e) => (e.currentTarget.style.background = "var(--bg-elevated)")}
                      onMouseLeave={(e) => (e.currentTarget.style.background = "")}>
                      {name}
                    </button>
                  ))}
                </div>
              )}
            </div>
            <button onClick={() => searchQuery && calculateCost(searchQuery)} disabled={calculating || !searchQuery}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg text-sm font-medium disabled:opacity-50"
              style={{ background: "var(--accent)", color: "#fff" }}>
              <Calculator size={16} /> {calculating ? "Calculating..." : "Calculate Cost"}
            </button>
          </div>
        </CardContent>
      </Card>

      {/* Calculation Result */}
      {result && (
        <div className="space-y-4 mb-6">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-lg flex items-center gap-2">
                {result.product_name}
                <Badge variant="info">{result.recipe_code}</Badge>
                <span className="text-xs font-normal" style={{ color: "var(--text-muted)" }}>Batch: {result.batch_size.toLocaleString()} KG</span>
              </CardTitle>
            </CardHeader>
          </Card>

          {/* RM Breakdown */}
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm">Raw Material Breakdown</CardTitle>
            </CardHeader>
            <CardContent className="p-0">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b" style={{ borderColor: "var(--border-primary)" }}>
                    <th className="text-left py-2 px-4 text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>Raw Material</th>
                    <th className="text-right py-2 px-4 text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>Qty (KG)</th>
                    <th className="text-right py-2 px-4 text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>Rate/KG (INR)</th>
                    <th className="text-right py-2 px-4 text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>Cost (INR)</th>
                    <th className="py-2 px-4 text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>Trend</th>
                  </tr>
                </thead>
                <tbody>
                  {result.rm_items.map((item, i) => (
                    <tr key={i} className="border-b" style={{ borderColor: "var(--border-primary)" }}>
                      <td className="py-2 px-4" style={{ color: item.price_available ? "var(--text-primary)" : "var(--error)" }}>
                        {item.raw_material_name}
                        {!item.price_available && <AlertTriangle size={12} className="inline ml-1" />}
                      </td>
                      <td className="py-2 px-4 text-right">{item.quantity.toLocaleString("en-IN", { maximumFractionDigits: 2 })}</td>
                      <td className="py-2 px-4 text-right">{item.price_available ? inr(item.unit_price) : "--"}</td>
                      <td className="py-2 px-4 text-right font-medium">{item.price_available ? inr(item.line_cost) : "--"}</td>
                      <td className="py-2 px-4">
                        <button onClick={() => showPriceHistory(item.raw_material_name)}
                          className="p-1 rounded transition-colors" style={{ color: "var(--accent)" }} title="View price history">
                          <TrendingUp size={14} />
                        </button>
                      </td>
                    </tr>
                  ))}
                  <tr style={{ background: "var(--bg-elevated)" }}>
                    <td className="py-2 px-4 font-bold" colSpan={3}>Total RM Cost (Batch)</td>
                    <td className="py-2 px-4 text-right font-bold">{inr(result.total_rm_cost_batch)}</td>
                    <td />
                  </tr>
                </tbody>
              </table>
            </CardContent>
          </Card>

          {/* Price History Chart */}
          {priceChart && (
            <Card>
              <CardHeader className="pb-2 flex flex-row items-center justify-between">
                <CardTitle className="text-sm flex items-center gap-2">
                  <TrendingUp size={16} style={{ color: "var(--accent)" }} />
                  Price History: {priceChart.material}
                </CardTitle>
                <button onClick={() => setPriceChart(null)} className="p-1" style={{ color: "var(--text-muted)" }}><X size={14} /></button>
              </CardHeader>
              <CardContent>
                <div style={{ height: 250 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={priceChart.history}>
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--border-primary)" />
                      <XAxis dataKey="date" tick={{ fontSize: 11, fill: "var(--text-muted)" }} />
                      <YAxis tick={{ fontSize: 11, fill: "var(--text-muted)" }} tickFormatter={(v) => `\u20B9${v}`} />
                      <Tooltip
                        contentStyle={{ background: "var(--bg-card)", border: "1px solid var(--border-primary)", borderRadius: 8, fontSize: 12 }}
                        formatter={(value: number) => [inr(value), "Price"]}
                      />
                      <Line type="monotone" dataKey="price" stroke="var(--accent)" strokeWidth={2} dot={{ r: 3 }} activeDot={{ r: 5 }} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
                <div className="flex gap-4 mt-2 text-xs" style={{ color: "var(--text-muted)" }}>
                  <span>Min: {inr(Math.min(...priceChart.history.map(h => h.price).filter(Boolean)))}</span>
                  <span>Max: {inr(Math.max(...priceChart.history.map(h => h.price).filter(Boolean)))}</span>
                  <span>Current: {inr(priceChart.history[priceChart.history.length - 1]?.price || 0)}</span>
                  <span>Data points: {priceChart.history.length}</span>
                </div>
              </CardContent>
            </Card>
          )}

          {/* Cost per KG Summary */}
          <Card>
            <CardHeader className="pb-2"><CardTitle className="text-sm">Cost per KG (INR)</CardTitle></CardHeader>
            <CardContent>
              <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
                {[
                  { label: "RM Cost / KG", value: result.rm_cost_per_kg },
                  { label: "Power & Fuel", value: result.power_and_fuel },
                  { label: "Labor", value: result.labor },
                  { label: "Packing", value: result.packing_cost },
                  { label: "Other Overhead", value: result.other_overhead },
                ].map(({ label, value }) => (
                  <div key={label} className="p-3 rounded-lg" style={{ background: "var(--bg-elevated)" }}>
                    <p className="text-[10px] uppercase" style={{ color: "var(--text-faint)" }}>{label}</p>
                    <p className="text-lg font-bold" style={{ color: "var(--text-primary)" }}>{inr(value)}</p>
                  </div>
                ))}
              </div>

              <div className="mt-4 grid grid-cols-2 md:grid-cols-4 gap-3">
                {[
                  { label: "Finished Good Cost", value: result.finished_good_cost, accent: true },
                  { label: "Min Selling Price (+10%)", value: result.minimum_selling_price },
                  { label: "List Price (+25%)", value: result.list_price },
                  { label: "Recommended SP (+20%)", value: result.recommended_selling_price },
                ].map(({ label, value, accent }) => (
                  <div key={label} className="p-3 rounded-lg border-2" style={{
                    borderColor: accent ? "var(--accent)" : "var(--border-primary)",
                    background: accent ? "var(--accent-muted)" : "var(--bg-card)",
                  }}>
                    <p className="text-[10px] uppercase" style={{ color: accent ? "var(--accent)" : "var(--text-faint)" }}>{label}</p>
                    <p className="text-xl font-bold" style={{ color: accent ? "var(--accent)" : "var(--text-primary)" }}>{inr(value)}</p>
                    <p className="text-[10px]" style={{ color: "var(--text-faint)" }}>per KG</p>
                  </div>
                ))}
              </div>

              {result.missing_prices.length > 0 && (
                <div className="mt-3 p-3 rounded-lg" style={{ background: "var(--error-bg)", color: "var(--error)" }}>
                  <p className="text-xs font-medium flex items-center gap-1"><AlertTriangle size={12} /> Missing RM prices for:</p>
                  <p className="text-xs mt-1">{result.missing_prices.join(", ")}</p>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {/* Saved Cost Sheets */}
      <Card>
        <CardHeader className="pb-2"><CardTitle className="text-sm">Saved Cost Sheets</CardTitle></CardHeader>
        <CardContent className="p-0">
          {loadingSheets ? (
            <div className="py-8 text-center text-sm" style={{ color: "var(--text-muted)" }}>Loading...</div>
          ) : savedSheets.length === 0 ? (
            <div className="py-8 text-center text-sm" style={{ color: "var(--text-muted)" }}>
              <Calculator size={24} className="mx-auto mb-2" style={{ color: "var(--text-faint)" }} />
              Search for a product above to auto-calculate its cost sheet
            </div>
          ) : (
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b" style={{ borderColor: "var(--border-primary)" }}>
                  <th className="text-left py-2 px-4 text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>Product</th>
                  <th className="text-right py-2 px-4 text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>FG Cost (INR)</th>
                  <th className="text-right py-2 px-4 text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>MSP (INR)</th>
                  <th className="text-right py-2 px-4 text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>List Price (INR)</th>
                  <th className="text-right py-2 px-4 text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>RSP (INR)</th>
                  <th className="text-left py-2 px-4 text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>Date</th>
                  <th className="py-2 px-4 text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>Status</th>
                </tr>
              </thead>
              <tbody>
                {savedSheets.map((s) => (
                  <tr key={s.id} className="border-b cursor-pointer transition-colors" style={{ borderColor: "var(--border-primary)" }}
                    onClick={() => { setSearchQuery(s.product_name); calculateCost(s.product_name); }}
                    onMouseEnter={(e) => (e.currentTarget.style.background = "var(--bg-elevated)")}
                    onMouseLeave={(e) => (e.currentTarget.style.background = "")}>
                    <td className="py-2 px-4 font-medium" style={{ color: "var(--accent)" }}>{s.product_name}</td>
                    <td className="py-2 px-4 text-right font-bold">{s.finished_good_cost != null ? inr(s.finished_good_cost) : "--"}</td>
                    <td className="py-2 px-4 text-right">{s.minimum_selling_price != null ? inr(s.minimum_selling_price) : "--"}</td>
                    <td className="py-2 px-4 text-right">{s.list_price != null ? inr(s.list_price) : "--"}</td>
                    <td className="py-2 px-4 text-right">{s.recommended_selling_price != null ? inr(s.recommended_selling_price) : "--"}</td>
                    <td className="py-2 px-4 text-xs" style={{ color: "var(--text-muted)" }}>{s.effective_date ? new Date(s.effective_date).toLocaleDateString() : "--"}</td>
                    <td className="py-2 px-4"><Badge variant={s.is_current ? "success" : "default"}>{s.is_current ? "Current" : "Old"}</Badge></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
