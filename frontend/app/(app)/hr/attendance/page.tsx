"use client";

import { humanize } from "@/lib/utils";
import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";
import { useAuth } from "@/components/auth/AuthProvider";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { ScopeToggle } from "@/components/ui/scope-toggle";
import { showToast } from "@/components/ui/toast";
import { Clock, RefreshCw } from "lucide-react";

interface AttendanceRecord {
  id: string;
  employee_name: string;
  employee_code: string;
  date: string;
  check_in: string | null;
  check_out: string | null;
  status: string;
  source: string;
  hours_worked: number | null;
}

const STATUS_VARIANT: Record<string, "success" | "warning" | "error" | "default" | "info"> = {
  present: "success",
  absent: "error",
  half_day: "warning",
  on_leave: "info",
  holiday: "default",
  weekly_off: "default",
};

export default function AttendancePage() {
  const { user } = useAuth();
  const [records, setRecords] = useState<AttendanceRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [scope, setScope] = useState("team");
  const [date, setDate] = useState(() => new Date().toISOString().split("T")[0]);

  const fetchAttendance = () => {
    setLoading(true);
    api
      .get(`/api/hr/attendance?date=${date}&scope=${scope}`)
      .then(async (resp) => {
        if (resp.ok) setRecords(unwrapList<AttendanceRecord>(await resp.json()));
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    fetchAttendance();
  }, [date, scope]);

  const handleSync = async () => {
    setSyncing(true);
    try {
      const resp = await api.post("/api/hr/attendance/sync", { date });
      if (resp.ok) {
        showToast("Attendance synced", "success");
        fetchAttendance();
      } else {
        showToast("Sync failed", "error");
      }
    } catch {
      showToast("Sync connection error", "error");
    } finally {
      setSyncing(false);
    }
  };

  const columns: Column[] = [
    { key: "employee_code", label: "Code", sortable: true, className: "font-mono text-xs" },
    { key: "employee_name", label: "Employee", sortable: true },
    { key: "check_in", label: "Check In" },
    { key: "check_out", label: "Check Out" },
    {
      key: "hours_worked",
      label: "Hours",
      render: (row: AttendanceRecord) =>
        row.hours_worked != null ? row.hours_worked.toFixed(1) : null,
    },
    {
      key: "status",
      label: "Status",
      render: (row: AttendanceRecord) => (
        <Badge variant={STATUS_VARIANT[row.status] || "default"}>
          {humanize(row.status)}
        </Badge>
      ),
    },
    { key: "source", label: "Source", className: "text-xs" },
  ];

  return (
    <div>
      <PageHeader
        title="Attendance"
        breadcrumbs={[
          { label: "HR", href: "/hr" },
          { label: "Attendance" },
        ]}
        actions={
          <button
            onClick={handleSync}
            disabled={syncing}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors duration-150 disabled:opacity-50"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <RefreshCw size={16} className={syncing ? "animate-spin" : ""} />
            {syncing ? "Syncing..." : "Sync from Device"}
          </button>
        }
      />

      <div
        className="mb-4 rounded-lg border px-4 py-3"
        style={{
          background: "var(--warning-bg)",
          borderColor: "var(--warning)",
        }}
      >
        <p className="text-sm font-medium" style={{ color: "var(--warning)" }}>
          Attendance: Biometric device integration pending
        </p>
      </div>

      <div className="flex items-center gap-3 mb-4">
        <ScopeToggle value={scope} onChange={setScope} showAll={user?.is_superadmin} />
        <input
          type="date"
          value={date}
          onChange={(e) => setDate(e.target.value)}
          className="px-3 py-2 rounded-lg border text-sm outline-none"
          style={{
            background: "var(--bg-card)",
            borderColor: "var(--border-primary)",
            color: "var(--text-primary)",
          }}
        />
      </div>

      <DataTable
        columns={columns}
        data={records}
        loading={loading}
        emptyMessage="No attendance records for this date"
        emptyIcon={Clock}
      />
    </div>
  );
}
