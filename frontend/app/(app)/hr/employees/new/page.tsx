"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, getList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Save } from "lucide-react";

interface Dept { id: string; name: string; }
interface Desig { id: string; name: string; }

export default function NewEmployeePage() {
  const router = useRouter();
  const [saving, setSaving] = useState(false);
  const [departments, setDepartments] = useState<Dept[]>([]);
  const [designations, setDesignations] = useState<Desig[]>([]);

  const [form, setForm] = useState({
    full_name: "",
    employee_code: "",
    email_official: "",
    mobile_official: "",
    gender: "",
    date_of_birth: "",
    date_of_joining: "",
    employee_type: "permanent",
    employee_status: "active",
    department_id: "",
    designation_id: "",
    pan: "",
    aadhar_no: "",
    bank_name: "",
    bank_account_number: "",
    bank_ifsc: "",
    address_line1: "",
    pincode: "",
  });

  useEffect(() => {
    getList<Dept>("/api/admin/masters/departments").then(setDepartments).catch(() => {});
    getList<Desig>("/api/admin/masters/designations").then(setDesignations).catch(() => {});
  }, []);

  const handleChange = (field: string, value: string) => setForm((p) => ({ ...p, [field]: value }));

  const handleSave = async () => {
    if (!form.full_name.trim()) { showToast("Employee name is required", "warning"); return; }
    setSaving(true);
    try {
      const resp = await api.post("/api/hr/employees", {
        ...form,
        department_id: form.department_id || null,
        designation_id: form.designation_id || null,
      });
      if (resp.ok) {
        showToast("Employee added", "success");
        router.push("/hr/employees");
      } else {
        const err = await resp.json().catch(() => null);
        showToast(err?.detail || "Failed to add employee", "error");
      }
    } catch { showToast("Connection error", "error"); }
    finally { setSaving(false); }
  };

  const inputStyle: React.CSSProperties = {
    background: "var(--bg-input)", borderColor: "var(--border-primary)", color: "var(--text-primary)",
  };

  return (
    <div>
      <PageHeader
        title="Add Employee"
        breadcrumbs={[{ label: "HR", href: "/hr" }, { label: "Employees", href: "/hr/employees" }, { label: "New" }]}
        actions={
          <button onClick={handleSave} disabled={saving}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
            style={{ background: "var(--accent)", color: "#fff" }}>
            <Save size={16} /> {saving ? "Saving..." : "Save Employee"}
          </button>
        }
      />
      <Card className="mb-4">
        <CardContent className="p-6">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {[
              { label: "Full Name", field: "full_name", required: true },
              { label: "Employee Code", field: "employee_code", placeholder: "e.g. RMC00110" },
              { label: "Official Email", field: "email_official", type: "email" },
              { label: "Mobile", field: "mobile_official" },
              { label: "Date of Birth", field: "date_of_birth", type: "date" },
              { label: "Date of Joining", field: "date_of_joining", type: "date" },
              { label: "PAN", field: "pan" },
              { label: "Aadhar No", field: "aadhar_no" },
            ].map(({ label, field, type, placeholder, required }) => (
              <div key={field}>
                <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
                  {label} {required && <span style={{ color: "var(--error)" }}>*</span>}
                </label>
                <input type={type || "text"} value={(form as Record<string, string>)[field]}
                  onChange={(e) => handleChange(field, e.target.value)}
                  placeholder={placeholder} required={required}
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                  style={inputStyle} />
              </div>
            ))}
            <div>
              <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>Gender</label>
              <select value={form.gender} onChange={(e) => handleChange("gender", e.target.value)}
                className="w-full rounded-lg border px-3 py-2 text-sm outline-none" style={inputStyle}>
                <option value="">Select...</option>
                <option value="Male">Male</option>
                <option value="Female">Female</option>
                <option value="Other">Other</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>Department</label>
              <select value={form.department_id} onChange={(e) => handleChange("department_id", e.target.value)}
                className="w-full rounded-lg border px-3 py-2 text-sm outline-none" style={inputStyle}>
                <option value="">Select...</option>
                {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>Designation</label>
              <select value={form.designation_id} onChange={(e) => handleChange("designation_id", e.target.value)}
                className="w-full rounded-lg border px-3 py-2 text-sm outline-none" style={inputStyle}>
                <option value="">Select...</option>
                {designations.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>Employee Type</label>
              <select value={form.employee_type} onChange={(e) => handleChange("employee_type", e.target.value)}
                className="w-full rounded-lg border px-3 py-2 text-sm outline-none" style={inputStyle}>
                <option value="permanent">Permanent</option>
                <option value="contract">Contract</option>
                <option value="trainee">Trainee</option>
                <option value="intern">Intern</option>
              </select>
            </div>
          </div>
        </CardContent>
      </Card>
      <Card>
        <CardContent className="p-6">
          <h3 className="text-sm font-medium mb-3" style={{ color: "var(--text-primary)" }}>Bank Details</h3>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {[
              { label: "Bank Name", field: "bank_name" },
              { label: "Account Number", field: "bank_account_number" },
              { label: "IFSC Code", field: "bank_ifsc" },
              { label: "Address", field: "address_line1" },
              { label: "Pincode", field: "pincode" },
            ].map(({ label, field }) => (
              <div key={field}>
                <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>{label}</label>
                <input type="text" value={(form as Record<string, string>)[field]}
                  onChange={(e) => handleChange(field, e.target.value)}
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none" style={inputStyle} />
              </div>
            ))}
          </div>
        </CardContent>
      </Card>
      <div className="flex gap-3 mt-4">
        <button onClick={handleSave} disabled={saving}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
          style={{ background: "var(--accent)", color: "#fff" }}>
          <Save size={16} /> {saving ? "Saving..." : "Save Employee"}
        </button>
        <button onClick={() => router.push("/hr/employees")}
          className="px-4 py-2 rounded-lg border text-sm font-medium"
          style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}>
          Cancel
        </button>
      </div>
    </div>
  );
}
