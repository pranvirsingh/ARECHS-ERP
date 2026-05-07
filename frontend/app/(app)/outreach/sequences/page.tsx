"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { ListOrdered, Plus } from "lucide-react";

interface Sequence {
  id: string; name: string; status: string; total_steps: number;
  total_enrolled: number; total_completed: number; total_replied: number; created_at: string;
}

const STATUS_VARIANT: Record<string, "default" | "success" | "warning" | "info"> = {
  draft: "default", active: "success", paused: "warning", archived: "default",
};

export default function SequencesListPage() {
  const router = useRouter();
  const [sequences, setSequences] = useState<Sequence[]>([]);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const pageSize = 25;

  useEffect(() => {
    api.get("/api/outreach/sequences").then(async (resp) => { if (resp.ok) setSequences(unwrapList<Sequence>(await resp.json())); }).catch(() => {}).finally(() => setLoading(false));
  }, []);

  const columns: Column[] = [
    { key: "name", label: "Name", sortable: true, render: (row: Sequence) => <Link href={`/outreach/sequences/${row.id}`} className="font-medium" style={{ color: "var(--accent)" }}>{row.name}</Link> },
    { key: "status", label: "Status", sortable: true, render: (row: Sequence) => <Badge variant={STATUS_VARIANT[row.status] || "default"}>{row.status}</Badge> },
    { key: "total_steps", label: "Steps", sortable: true },
    { key: "total_enrolled", label: "Enrolled", sortable: true },
    { key: "total_completed", label: "Completed", sortable: true },
    { key: "total_replied", label: "Replied", sortable: true },
    { key: "created_at", label: "Created", sortable: true, render: (row: Sequence) => new Date(row.created_at).toLocaleDateString() },
  ];

  const paged = sequences.slice((page - 1) * pageSize, page * pageSize);

  return (
    <div>
      <PageHeader title="Sequences" breadcrumbs={[{ label: "Outreach", href: "/outreach" }, { label: "Sequences" }]} actions={
        <Link href="/outreach/sequences/new" className="inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium text-white" style={{ background: "var(--accent)" }}><Plus size={16} /> New Sequence</Link>
      } />
      <DataTable columns={columns} data={paged} loading={loading} emptyMessage="No sequences found" emptyIcon={ListOrdered} onRowClick={(row) => router.push(`/outreach/sequences/${row.id}`)} pagination={{ page, pageSize, total: sequences.length, onPageChange: setPage }} />
    </div>
  );
}
