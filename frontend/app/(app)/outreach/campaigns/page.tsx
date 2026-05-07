"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Megaphone, Plus } from "lucide-react";

interface Campaign {
  id: string;
  name: string;
  status: string;
  total_sent: number;
  total_opened: number;
  total_replied: number;
  created_at: string;
}

const STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "info"> = {
  draft: "default", sending: "info", paused: "warning", completed: "success",
};

export default function CampaignsListPage() {
  const router = useRouter();
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState("");
  const [page, setPage] = useState(1);
  const pageSize = 25;

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams();
    if (statusFilter) params.set("status", statusFilter);
    api.get(`/api/outreach/campaigns?${params.toString()}`).then(async (resp) => { if (resp.ok) setCampaigns(unwrapList<Campaign>(await resp.json())); }).catch(() => {}).finally(() => setLoading(false));
  }, [statusFilter]);

  const columns: Column[] = [
    { key: "name", label: "Name", sortable: true, render: (row: Campaign) => <Link href={`/outreach/campaigns/${row.id}`} className="font-medium" style={{ color: "var(--accent)" }}>{row.name}</Link> },
    { key: "status", label: "Status", sortable: true, render: (row: Campaign) => <Badge variant={STATUS_VARIANT[row.status] || "default"}>{row.status}</Badge> },
    { key: "total_sent", label: "Sent", sortable: true },
    { key: "total_opened", label: "Opened", sortable: true },
    { key: "total_replied", label: "Replied", sortable: true },
    { key: "created_at", label: "Created", sortable: true, render: (row: Campaign) => new Date(row.created_at).toLocaleDateString() },
  ];

  const tabs = ["", "draft", "sending", "paused", "completed"];
  const paged = campaigns.slice((page - 1) * pageSize, page * pageSize);

  return (
    <div>
      <PageHeader title="Campaigns" breadcrumbs={[{ label: "Outreach", href: "/outreach" }, { label: "Campaigns" }]} actions={
        <Link href="/outreach/campaigns/new" className="inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium text-white" style={{ background: "var(--accent)" }}><Plus size={16} /> New Campaign</Link>
      } />
      <div className="flex gap-2 mb-4">
        {tabs.map((s) => (
          <button key={s} onClick={() => { setStatusFilter(s); setPage(1); }} className="px-3 py-1.5 text-sm rounded-lg border transition-colors duration-150" style={{ background: statusFilter === s ? "var(--accent)" : "var(--bg-card)", color: statusFilter === s ? "#ffffff" : "var(--text-secondary)", borderColor: statusFilter === s ? "var(--accent)" : "var(--border-primary)" }}>
            {s === "" ? "All" : s.charAt(0).toUpperCase() + s.slice(1)}
          </button>
        ))}
      </div>
      <DataTable columns={columns} data={paged} loading={loading} emptyMessage="No campaigns found" emptyIcon={Megaphone} onRowClick={(row) => router.push(`/outreach/campaigns/${row.id}`)} pagination={{ page, pageSize, total: campaigns.length, onPageChange: setPage }} />
    </div>
  );
}
