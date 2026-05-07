"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Card } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";

interface Stats {
  total: number;
  contacted: number;
  uncontacted: number;
  by_status: { status: string; count: number }[];
  by_score_bucket: { bucket: string; count: number }[];
  by_vertical: { vertical: string; count: number }[];
  by_country: { country: string; count: number }[];
}

export default function RAsDashboardPage() {
  const [stats, setStats] = useState<Stats | null>(null);
  useEffect(() => {
    api.get("/api/market/ras/stats").then(async (r) => {
      if (r.ok) setStats(await r.json());
    });
  }, []);

  if (!stats) return <div className="p-6">Loading...</div>;

  const StatCard = ({ label, value }: { label: string; value: number }) => (
    <Card><div className="p-4">
      <div className="text-xs uppercase" style={{ color: "var(--text-muted)" }}>{label}</div>
      <div className="text-3xl font-bold mt-1" style={{ color: "var(--text-primary)" }}>
        {value.toLocaleString()}
      </div>
    </div></Card>
  );

  return (
    <div className="p-6 space-y-6">
      <PageHeader title="RA Dashboard" subtitle={`${stats.total.toLocaleString()} reps in the universe`} />

      <div className="grid grid-cols-4 gap-4">
        <StatCard label="Total RAs" value={stats.total} />
        <StatCard label="Contacted" value={stats.contacted} />
        <StatCard label="Uncontacted" value={stats.uncontacted} />
        <StatCard label="High score (60+)" value={stats.by_score_bucket.find(b => b.bucket === "60+")?.count ?? 0} />
      </div>

      <div className="grid grid-cols-3 gap-4">
        <Card><div className="p-4">
          <h3 className="font-semibold mb-3">By status</h3>
          {stats.by_status.map(s => (
            <div key={s.status} className="flex justify-between text-sm py-1 border-b">
              <span>{s.status}</span><span className="font-mono">{s.count}</span>
            </div>
          ))}
        </div></Card>

        <Card><div className="p-4">
          <h3 className="font-semibold mb-3">By score</h3>
          {stats.by_score_bucket.map(b => (
            <div key={b.bucket} className="flex justify-between text-sm py-1 border-b">
              <span>{b.bucket}</span><span className="font-mono">{b.count}</span>
            </div>
          ))}
        </div></Card>

        <Card><div className="p-4">
          <h3 className="font-semibold mb-3">By BU</h3>
          {stats.by_vertical.map(v => (
            <div key={v.vertical} className="flex justify-between text-sm py-1 border-b">
              <span className="uppercase">{v.vertical}</span><span className="font-mono">{v.count}</span>
            </div>
          ))}
        </div></Card>
      </div>

      <Card><div className="p-4">
        <h3 className="font-semibold mb-3">Top 15 countries</h3>
        <div className="grid grid-cols-3 gap-2">
          {stats.by_country.map(c => (
            <div key={c.country} className="flex justify-between text-sm py-1 border-b">
              <span>{c.country}</span><span className="font-mono">{c.count}</span>
            </div>
          ))}
        </div>
      </div></Card>
    </div>
  );
}
