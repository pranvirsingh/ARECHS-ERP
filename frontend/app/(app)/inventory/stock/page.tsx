"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { humanize } from "@/lib/utils";
import { Package, Search } from "lucide-react";

interface StockItem {
  id: string;
  item_name: string;
  item_code: string | null;
  category: string | null;
  uom: string | null;
  opening_balance: number;
  closing_balance: number;
  min_level: number | null;
  max_level: number | null;
  reorder_level: number | null;
  tally_guid: string | null;
  last_synced_from_tally: string | null;
  is_active: boolean;
}

export default function StockItemListPage() {
  const [items, setItems] = useState<StockItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams({ page: String(page), page_size: "25" });
    if (search) params.set("search", search);
    api.get(`/api/inventory/stock-items?${params.toString()}`)
      .then(async (resp) => { if (resp.ok) { const d = await resp.json(); setItems(d.items); setTotal(d.total); } else setError("Failed to load stock items"); })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, [page, search]);

  const columns: Column[] = [
    { key: "item_name", label: "Item Name", sortable: true },
    { key: "item_code", label: "Code", render: (row) => row.item_code || "\u2014" },
    { key: "category", label: "Category", render: (row) => row.category ? <Badge variant="outline">{humanize(row.category)}</Badge> : "\u2014" },
    { key: "uom", label: "UOM", render: (row) => row.uom || "\u2014" },
    {
      key: "closing_balance", label: "Closing Balance", className: "text-right",
      render: (row) => {
        const belowMin = row.min_level != null && row.closing_balance < row.min_level;
        return <span className="font-mono" style={{ color: belowMin ? "var(--error)" : "var(--text-primary)", fontWeight: belowMin ? 700 : 400 }}>{Number(row.closing_balance).toLocaleString()}</span>;
      },
    },
    { key: "min_level", label: "Min", className: "text-right", render: (row) => <span style={{ color: "var(--text-muted)" }}>{row.min_level ?? "\u2014"}</span> },
    { key: "max_level", label: "Max", className: "text-right", render: (row) => <span style={{ color: "var(--text-muted)" }}>{row.max_level ?? "\u2014"}</span> },
    {
      key: "tally_guid", label: "Tally Sync",
      render: (row) => row.tally_guid ? (
        <span className="inline-flex items-center gap-1">
          <span className="w-2 h-2 rounded-full" style={{ background: "var(--success)" }} />
          <span className="text-xs" style={{ color: "var(--text-muted)" }}>
            {row.last_synced_from_tally ? new Date(row.last_synced_from_tally).toLocaleDateString() : "Linked"}
          </span>
        </span>
      ) : <span className="text-xs" style={{ color: "var(--text-faint)" }}>Not synced</span>,
    },
  ];

  return (
    <div>
      <PageHeader title="Stock Items" breadcrumbs={[{ label: "Inventory", href: "/inventory" }, { label: "Stock Items" }]} />
      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <div className="flex gap-3 mb-4">
        <div className="relative flex-1 max-w-md">
          <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: "var(--text-muted)" }} />
          <input type="text" placeholder="Search items..." value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            className="w-full pl-9 pr-3 py-2 rounded-lg text-sm outline-none"
            style={{ background: "var(--bg-card)", border: "1px solid var(--border-primary)", color: "var(--text-primary)" }} />
        </div>
      </div>

      <DataTable columns={columns} data={items} loading={loading} emptyMessage="No stock items found" emptyIcon={Package}
        pagination={{ page, pageSize: 25, total, onPageChange: setPage }} />
    </div>
  );
}
