"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { KpiCard } from "@/components/ui/kpi-card";
import { FlaskConical, ClipboardCheck, FileCheck, AlertTriangle, ShieldAlert, ScrollText } from "lucide-react";
import Link from "next/link";

interface DashboardStats {
  pending_batch_tests: number;
  approved_today: number;
  rejected_today: number;
  open_complaints: number;
  open_non_conformances: number;
  coas_generated_this_month: number;
}

export default function QualityDashboardPage() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get("/api/quality/dashboard")
      .then(async (resp) => { if (resp.ok) setStats(await resp.json()); else setError("Failed to load quality dashboard"); })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, []);

  const quickLinks = [
    { href: "/quality/batch-testing", label: "Batch Testing", icon: FlaskConical },
    { href: "/quality/specifications", label: "Specifications", icon: ClipboardCheck },
    { href: "/quality/parameters", label: "QC Parameters", icon: ScrollText },
    { href: "/quality/coa", label: "Certificates of Analysis", icon: FileCheck },
    { href: "/quality/complaints", label: "Complaints", icon: AlertTriangle },
    { href: "/quality/non-conformance", label: "Non-Conformance", icon: ShieldAlert },
    { href: "/quality/raw-material-specs", label: "Raw Material Specs", icon: ClipboardCheck },
  ];

  if (error && !stats) {
    return <div><PageHeader title="Quality Dashboard" /><p style={{ color: "var(--error)" }}>{error}</p></div>;
  }

  return (
    <div>
      <PageHeader title="Quality Dashboard" subtitle="Batch testing, specifications, COAs, complaints, and non-conformance tracking" />

      <div className="grid grid-cols-2 md:grid-cols-3 gap-4 mb-6">
        <KpiCard title="Pending Batch Tests" value={stats?.pending_batch_tests ?? 0} icon={FlaskConical} />
        <KpiCard title="Approved Today" value={stats?.approved_today ?? 0} icon={ClipboardCheck} />
        <KpiCard title="Rejected Today" value={stats?.rejected_today ?? 0} icon={AlertTriangle} />
        <KpiCard title="Open Complaints" value={stats?.open_complaints ?? 0} icon={AlertTriangle} />
        <KpiCard title="Open NCs" value={stats?.open_non_conformances ?? 0} icon={ShieldAlert} />
        <KpiCard title="COAs This Month" value={stats?.coas_generated_this_month ?? 0} icon={FileCheck} />
      </div>

      <div className="flex flex-wrap gap-2">
        {quickLinks.map((link) => {
          const Icon = link.icon;
          return (
            <Link key={link.href} href={link.href}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors duration-150"
              style={{ background: "var(--bg-card)", color: "var(--text-secondary)", border: "1px solid var(--border-primary)" }}>
              <Icon size={16} /> {link.label}
            </Link>
          );
        })}
      </div>
    </div>
  );
}
