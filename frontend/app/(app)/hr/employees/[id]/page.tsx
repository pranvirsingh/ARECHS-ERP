"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { DataTable, Column } from "@/components/ui/data-table";
import { showToast } from "@/components/ui/toast";
import { humanize } from "@/lib/utils";
import {
  User,
  FileText,
  IndianRupee,
  CalendarDays,
  Save,
} from "lucide-react";

interface Employee {
  id: string;
  employee_code: string;
  full_name: string;
  designation: string | null;
  department: string | null;
  email: string | null;
  phone: string | null;
  employment_status: string;
  date_of_joining: string | null;
  date_of_birth: string | null;
  gender: string | null;
  address: string | null;
  pan_number: string | null;
  aadhar_number: string | null;
  bank_account_number: string | null;
  bank_ifsc: string | null;
  emergency_contact_name: string | null;
  emergency_contact_phone: string | null;
}

interface Document {
  id: string;
  name: string;
  type: string;
  uploaded_at: string;
}

interface SalaryComponent {
  component: string;
  amount: number;
  type: "earning" | "deduction";
}

interface LeaveBalance {
  leave_type: string;
  total: number;
  used: number;
  balance: number;
}

const STATUS_VARIANT: Record<string, "success" | "warning" | "error" | "default" | "info"> = {
  active: "success",
  probation: "warning",
  notice_period: "info",
  terminated: "error",
  resigned: "default",
};

type Tab = "overview" | "documents" | "salary" | "leave";

export default function EmployeeDetailPage() {
  const params = useParams();
  const router = useRouter();
  const employeeId = params.id as string;
  const isNew = employeeId === "new";

  const [form, setForm] = useState<Partial<Employee>>({});
  const [loading, setLoading] = useState(!isNew);
  const [saving, setSaving] = useState(false);
  const [activeTab, setActiveTab] = useState<Tab>("overview");
  const [documents, setDocuments] = useState<Document[]>([]);
  const [salary, setSalary] = useState<SalaryComponent[]>([]);
  const [leaveBalance, setLeaveBalance] = useState<LeaveBalance[]>([]);

  useEffect(() => {
    if (isNew) return;
    api
      .get(`/api/hr/employees/${employeeId}`)
      .then(async (resp) => {
        if (resp.ok) setForm(await resp.json());
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [employeeId, isNew]);

  useEffect(() => {
    if (isNew || activeTab === "overview") return;
    if (activeTab === "documents") {
      api.get(`/api/hr/employees/${employeeId}/documents`).then(async (r) => {
        if (r.ok) setDocuments(await r.json());
      });
    } else if (activeTab === "salary") {
      api.get(`/api/hr/employees/${employeeId}/salary`).then(async (r) => {
        if (r.ok) setSalary(await r.json());
      });
    } else if (activeTab === "leave") {
      api.get(`/api/hr/employees/${employeeId}/leave-balance`).then(async (r) => {
        if (r.ok) setLeaveBalance(await r.json());
      });
    }
  }, [activeTab, employeeId, isNew]);

  const handleChange = (field: string, value: string) => {
    setForm((prev) => ({ ...prev, [field]: value }));
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      const resp = isNew
        ? await api.post("/api/hr/employees", form)
        : await api.put(`/api/hr/employees/${employeeId}`, form);
      if (resp.ok) {
        const data = await resp.json();
        showToast(isNew ? "Employee created" : "Employee updated", "success");
        if (isNew) router.push(`/hr/employees/${data.id}`);
      } else {
        const err = await resp.json().catch(() => null);
        showToast(err?.detail || "Failed to save employee", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setSaving(false);
    }
  };

  const formatCurrency = (val: number) =>
    new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency: "INR",
      maximumFractionDigits: 0,
    }).format(val);

  const tabs: { key: Tab; label: string; icon: typeof User }[] = [
    { key: "overview", label: "Overview", icon: User },
    { key: "documents", label: "Documents", icon: FileText },
    { key: "salary", label: "Salary", icon: IndianRupee },
    { key: "leave", label: "Leave Balance", icon: CalendarDays },
  ];

  const fields: { label: string; field: string; type?: string }[] = [
    { label: "Employee Code", field: "employee_code" },
    { label: "Full Name", field: "full_name" },
    { label: "Designation", field: "designation" },
    { label: "Department", field: "department" },
    { label: "Email", field: "email", type: "email" },
    { label: "Phone", field: "phone", type: "tel" },
    { label: "Date of Joining", field: "date_of_joining", type: "date" },
    { label: "Date of Birth", field: "date_of_birth", type: "date" },
    { label: "Gender", field: "gender" },
    { label: "Address", field: "address" },
    { label: "PAN Number", field: "pan_number" },
    { label: "Aadhar Number", field: "aadhar_number" },
    { label: "Bank Account Number", field: "bank_account_number" },
    { label: "Bank IFSC", field: "bank_ifsc" },
    { label: "Emergency Contact Name", field: "emergency_contact_name" },
    { label: "Emergency Contact Phone", field: "emergency_contact_phone", type: "tel" },
  ];

  if (loading) {
    return (
      <div className="flex items-center justify-center py-20">
        <p style={{ color: "var(--text-muted)" }}>Loading employee...</p>
      </div>
    );
  }

  const docColumns: Column[] = [
    { key: "name", label: "Name", sortable: true },
    { key: "type", label: "Type" },
    {
      key: "uploaded_at",
      label: "Uploaded",
      render: (row: Document) => new Date(row.uploaded_at).toLocaleDateString(),
    },
  ];

  const salaryColumns: Column[] = [
    { key: "component", label: "Component", sortable: true },
    {
      key: "type",
      label: "Type",
      render: (row: SalaryComponent) => (
        <Badge variant={row.type === "earning" ? "success" : "error"}>
          {humanize(row.type)}
        </Badge>
      ),
    },
    {
      key: "amount",
      label: "Amount",
      className: "text-right",
      render: (row: SalaryComponent) => formatCurrency(row.amount),
    },
  ];

  const leaveColumns: Column[] = [
    { key: "leave_type", label: "Leave Type", sortable: true },
    { key: "total", label: "Total" },
    { key: "used", label: "Used" },
    {
      key: "balance",
      label: "Balance",
      render: (row: LeaveBalance) => (
        <span className="font-medium" style={{ color: row.balance > 0 ? "var(--success)" : "var(--error)" }}>
          {row.balance}
        </span>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title={isNew ? "New Employee" : form.full_name || "Employee Detail"}
        breadcrumbs={[
          { label: "HR", href: "/hr" },
          { label: "Employees", href: "/hr/employees" },
          { label: isNew ? "New" : form.full_name || "Detail" },
        ]}
        actions={
          !isNew && form.employment_status ? (
            <Badge variant={STATUS_VARIANT[form.employment_status] || "default"}>
              {humanize(form.employment_status)}
            </Badge>
          ) : undefined
        }
      />

      {!isNew && (
        <div
          className="flex gap-1 mb-4 border-b"
          style={{ borderColor: "var(--border-primary)" }}
        >
          {tabs.map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.key;
            return (
              <button
                key={tab.key}
                onClick={() => setActiveTab(tab.key)}
                className="flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors duration-150"
                style={{
                  borderColor: active ? "var(--accent)" : "transparent",
                  color: active ? "var(--accent)" : "var(--text-muted)",
                }}
              >
                <Icon size={14} />
                {tab.label}
              </button>
            );
          })}
        </div>
      )}

      {(activeTab === "overview" || isNew) && (
        <Card>
          <CardContent className="p-6">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {fields.map(({ label, field, type }) => (
                <div key={field}>
                  <label
                    className="block text-xs font-medium mb-1"
                    style={{ color: "var(--text-muted)" }}
                  >
                    {label}
                  </label>
                  <input
                    type={type || "text"}
                    value={(form as Record<string, string | null>)[field] || ""}
                    onChange={(e) => handleChange(field, e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border text-sm outline-none transition-colors duration-150"
                    style={{
                      background: "var(--bg-primary)",
                      borderColor: "var(--border-primary)",
                      color: "var(--text-primary)",
                    }}
                  />
                </div>
              ))}
              <div>
                <label
                  className="block text-xs font-medium mb-1"
                  style={{ color: "var(--text-muted)" }}
                >
                  Status
                </label>
                <select
                  value={form.employment_status || "active"}
                  onChange={(e) => handleChange("employment_status", e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border text-sm outline-none"
                  style={{
                    background: "var(--bg-primary)",
                    borderColor: "var(--border-primary)",
                    color: "var(--text-primary)",
                  }}
                >
                  <option value="active">Active</option>
                  <option value="probation">Probation</option>
                  <option value="notice_period">Notice Period</option>
                  <option value="terminated">Terminated</option>
                  <option value="resigned">Resigned</option>
                </select>
              </div>
            </div>
            <div className="flex gap-3 mt-6">
              <button
                onClick={handleSave}
                disabled={saving}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors duration-150 disabled:opacity-50"
                style={{ background: "var(--accent)", color: "#fff" }}
              >
                <Save size={16} />
                {saving ? "Saving..." : isNew ? "Create Employee" : "Save Changes"}
              </button>
              <button
                onClick={() => router.push("/hr/employees")}
                className="px-4 py-2 rounded-lg border text-sm font-medium transition-colors duration-150"
                style={{
                  borderColor: "var(--border-primary)",
                  color: "var(--text-secondary)",
                }}
              >
                Cancel
              </button>
            </div>
          </CardContent>
        </Card>
      )}

      {activeTab === "documents" && !isNew && (
        <DataTable
          columns={docColumns}
          data={documents}
          emptyMessage="No documents uploaded"
          emptyIcon={FileText}
        />
      )}

      {activeTab === "salary" && !isNew && (
        <DataTable
          columns={salaryColumns}
          data={salary}
          emptyMessage="No salary structure defined"
          emptyIcon={IndianRupee}
        />
      )}

      {activeTab === "leave" && !isNew && (
        <DataTable
          columns={leaveColumns}
          data={leaveBalance}
          emptyMessage="No leave balance data"
          emptyIcon={CalendarDays}
        />
      )}
    </div>
  );
}
