"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { KpiCard } from "@/components/ui/kpi-card";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import {
  Users,
  UserCheck,
  CalendarOff,
  Briefcase,
  Clock,
  TrendingUp,
  ArrowRight,
} from "lucide-react";
import Link from "next/link";

interface HrSummary {
  total_employees: number;
  present_today: number;
  pending_leave: number;
  open_positions: number;
  on_probation: number;
  upcoming_birthdays: { name: string; date: string }[];
  recent_leaves: { id: string; employee_name: string; leave_type: string; status: string; from_date: string }[];
  recent_hires: { id: string; full_name: string; designation: string; date_of_joining: string }[];
}

export default function HrDashboardPage() {
  const router = useRouter();
  const [data, setData] = useState<HrSummary | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get("/api/hr/summary")
      .then(async (resp) => {
        if (resp.ok) setData(await resp.json());
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const kpis = data
    ? [
        { title: "Total Employees", value: data.total_employees, icon: Users },
        { title: "Present Today", value: data.present_today, icon: UserCheck },
        { title: "Pending Leave", value: data.pending_leave, icon: CalendarOff },
        { title: "Open Positions", value: data.open_positions, icon: Briefcase },
      ]
    : [
        { title: "Total Employees", value: "-", icon: Users },
        { title: "Present Today", value: "-", icon: UserCheck },
        { title: "Pending Leave", value: "-", icon: CalendarOff },
        { title: "Open Positions", value: "-", icon: Briefcase },
      ];

  const quickLinks = [
    { label: "Employees", href: "/hr/employees" },
    { label: "Attendance", href: "/hr/attendance" },
    { label: "Leave Requests", href: "/hr/leave" },
    { label: "Payroll", href: "/hr/payroll" },
    { label: "Hiring", href: "/hr/hiring" },
    { label: "Interviews", href: "/hr/interviews" },
    { label: "Evaluations", href: "/hr/evaluations" },
    { label: "Travel", href: "/hr/travel" },
    { label: "Separations", href: "/hr/separations" },
    { label: "Complaints", href: "/hr/complaints" },
  ];

  return (
    <div>
      <PageHeader title="HR Dashboard" subtitle="People management overview" />

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        {kpis.map((k) => (
          <KpiCard key={k.title} title={k.title} value={k.value} icon={k.icon} />
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-6">
        <Card>
          <CardHeader>
            <CardTitle>Recent Leave Requests</CardTitle>
          </CardHeader>
          <CardContent>
            {data?.recent_leaves && data.recent_leaves.length > 0 ? (
              <div className="space-y-3">
                {data.recent_leaves.map((lr) => (
                  <div
                    key={lr.id}
                    className="flex items-center justify-between text-sm"
                  >
                    <div>
                      <span style={{ color: "var(--text-primary)" }} className="font-medium">
                        {lr.employee_name}
                      </span>
                      <span style={{ color: "var(--text-muted)" }} className="ml-2 text-xs">
                        {lr.leave_type} from {new Date(lr.from_date).toLocaleDateString()}
                      </span>
                    </div>
                    <Badge
                      variant={
                        lr.status === "approved"
                          ? "success"
                          : lr.status === "rejected"
                            ? "error"
                            : "warning"
                      }
                    >
                      {lr.status}
                    </Badge>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm" style={{ color: "var(--text-muted)" }}>
                No recent leave requests
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Recent Hires</CardTitle>
          </CardHeader>
          <CardContent>
            {data?.recent_hires && data.recent_hires.length > 0 ? (
              <div className="space-y-3">
                {data.recent_hires.map((h) => (
                  <div
                    key={h.id}
                    className="flex items-center justify-between text-sm"
                  >
                    <div>
                      <Link
                        href={`/hr/employees/${h.id}`}
                        className="font-medium hover:underline"
                        style={{ color: "var(--accent)" }}
                      >
                        {h.full_name}
                      </Link>
                      <span style={{ color: "var(--text-muted)" }} className="ml-2 text-xs">
                        {h.designation}
                      </span>
                    </div>
                    <span className="text-xs" style={{ color: "var(--text-muted)" }}>
                      {new Date(h.date_of_joining).toLocaleDateString()}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm" style={{ color: "var(--text-muted)" }}>
                No recent hires
              </p>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Quick Links</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2">
            {quickLinks.map((link) => (
              <Link
                key={link.href}
                href={link.href}
                className="flex items-center justify-between px-3 py-2.5 rounded-lg text-sm font-medium transition-colors duration-150"
                style={{
                  color: "var(--text-secondary)",
                  background: "var(--bg-elevated)",
                }}
                onMouseEnter={(e) => {
                  e.currentTarget.style.background = "var(--bg-card-hover)";
                  e.currentTarget.style.color = "var(--text-primary)";
                }}
                onMouseLeave={(e) => {
                  e.currentTarget.style.background = "var(--bg-elevated)";
                  e.currentTarget.style.color = "var(--text-secondary)";
                }}
              >
                {link.label}
                <ArrowRight size={14} />
              </Link>
            ))}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
