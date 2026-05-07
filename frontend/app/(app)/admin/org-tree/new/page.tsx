"use client";

import { useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Loader2 } from "lucide-react";

interface OrgNode {
  id: string;
  parent_id: string | null;
  node_type: string;
  name: string;
  code: string | null;
  is_active: boolean;
}

interface Person {
  id: string;
  full_name: string;
  title: string | null;
  org_node_id: string | null;
}

export default function AddPersonPage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const presetCompanyId = searchParams.get("company") || "";

  const [companies, setCompanies] = useState<OrgNode[]>([]);
  const [existingPeople, setExistingPeople] = useState<Person[]>([]);
  const [saving, setSaving] = useState(false);

  const [form, setForm] = useState({
    full_name: "",
    email: "",
    phone: "",
    title: "",
    password: "",
    org_node_id: presetCompanyId,
    reports_to: "",
    is_superadmin: false,
  });

  // Load companies
  useEffect(() => {
    api.get("/api/admin/org-nodes").then(async (r) => {
      if (r.ok) {
        const nodes = unwrapList<OrgNode>(await r.json());
        const cos = nodes.filter((n) => n.node_type === "company" && n.is_active);
        setCompanies(cos);
        if (!form.org_node_id && cos.length > 0) {
          setForm((f) => ({ ...f, org_node_id: cos[0].id }));
        }
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Load existing people for selected company (for the reports_to dropdown)
  useEffect(() => {
    if (!form.org_node_id) {
      setExistingPeople([]);
      return;
    }
    api
      .get(
        `/api/admin/users?org_node_id=${form.org_node_id}&include_descendants=true`
      )
      .then(async (r) => {
        if (r.ok) setExistingPeople(unwrapList<Person>(await r.json()));
      });
  }, [form.org_node_id]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.full_name || !form.email || !form.password || !form.org_node_id) {
      showToast("Name, email, password, and company are required", "error");
      return;
    }

    setSaving(true);
    try {
      const resp = await api.post("/api/admin/users", {
        full_name: form.full_name,
        email: form.email,
        password: form.password,
        phone: form.phone || null,
        title: form.title || null,
        org_node_id: form.org_node_id,
        reports_to: form.reports_to || null,
        is_superadmin: form.is_superadmin,
      });
      if (resp.ok) {
        showToast("Person added to hierarchy", "success");
        router.push("/admin/org-tree");
      } else {
        const err = await resp.json().catch(() => null);
        showToast(err?.detail || "Failed to add person", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setSaving(false);
    }
  };

  const inputStyle: React.CSSProperties = {
    background: "var(--bg-input)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  const labelClass =
    "block text-xs font-medium uppercase tracking-wider mb-1.5";
  const inputClass =
    "w-full rounded-lg px-3 py-2 text-sm border outline-none focus:ring-2 focus:ring-teal-500/50";

  return (
    <div>
      <PageHeader
        title="Add Person to Hierarchy"
        subtitle="Create a person and place them in the company reporting tree"
        breadcrumbs={[
          { label: "Admin", href: "/admin" },
          { label: "Company Hierarchy", href: "/admin/org-tree" },
          { label: "Add Person" },
        ]}
      />

      <form onSubmit={handleSubmit}>
        <Card>
          <CardContent className="p-6 space-y-5">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>
                  Full Name *
                </label>
                <input
                  type="text"
                  required
                  value={form.full_name}
                  onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                  className={inputClass}
                  style={inputStyle}
                  placeholder="Jane Doe"
                />
              </div>

              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>
                  Job Title / Role
                </label>
                <input
                  type="text"
                  value={form.title}
                  onChange={(e) => setForm({ ...form, title: e.target.value })}
                  className={inputClass}
                  style={inputStyle}
                  placeholder="Sales Manager"
                />
              </div>

              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>
                  Email *
                </label>
                <input
                  type="email"
                  required
                  value={form.email}
                  onChange={(e) => setForm({ ...form, email: e.target.value })}
                  className={inputClass}
                  style={inputStyle}
                  placeholder="jane@rmc.in"
                />
              </div>

              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>
                  Phone
                </label>
                <input
                  type="tel"
                  value={form.phone}
                  onChange={(e) => setForm({ ...form, phone: e.target.value })}
                  className={inputClass}
                  style={inputStyle}
                  placeholder="+91 98765 43210"
                />
              </div>

              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>
                  Initial Password *
                </label>
                <input
                  type="password"
                  required
                  value={form.password}
                  onChange={(e) => setForm({ ...form, password: e.target.value })}
                  className={inputClass}
                  style={inputStyle}
                  placeholder="User can change this later"
                />
              </div>

              <div>
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>
                  Company *
                </label>
                <select
                  required
                  value={form.org_node_id}
                  onChange={(e) =>
                    setForm({ ...form, org_node_id: e.target.value, reports_to: "" })
                  }
                  className={inputClass}
                  style={inputStyle}
                >
                  <option value="">Select a company</option>
                  {companies.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                      {c.code ? ` (${c.code})` : ""}
                    </option>
                  ))}
                </select>
              </div>

              <div className="md:col-span-2">
                <label className={labelClass} style={{ color: "var(--text-muted)" }}>
                  Reports To (Manager)
                </label>
                <select
                  value={form.reports_to}
                  onChange={(e) => setForm({ ...form, reports_to: e.target.value })}
                  className={inputClass}
                  style={inputStyle}
                  disabled={!form.org_node_id}
                >
                  <option value="">No manager (top of hierarchy)</option>
                  {existingPeople.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.full_name}
                      {p.title ? ` - ${p.title}` : ""}
                    </option>
                  ))}
                </select>
                <p className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
                  Select who this person reports to. Leave empty for top-level.
                </p>
              </div>

              <div className="md:col-span-2 flex items-center gap-2">
                <input
                  type="checkbox"
                  id="is_superadmin"
                  checked={form.is_superadmin}
                  onChange={(e) =>
                    setForm({ ...form, is_superadmin: e.target.checked })
                  }
                  className="rounded"
                />
                <label
                  htmlFor="is_superadmin"
                  className="text-sm"
                  style={{ color: "var(--text-secondary)" }}
                >
                  Grant superadmin privileges (bypass all permission checks)
                </label>
              </div>
            </div>

            <div
              className="flex items-center gap-2 pt-4 border-t"
              style={{ borderColor: "var(--border-subtle)" }}
            >
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition-colors duration-150 disabled:opacity-50"
                style={{ background: "var(--accent)", color: "#ffffff" }}
              >
                {saving && <Loader2 size={14} className="animate-spin" />}
                {saving ? "Adding..." : "Add Person"}
              </button>
              <button
                type="button"
                onClick={() => router.push("/admin/org-tree")}
                className="px-4 py-2 text-sm font-medium rounded-lg transition-colors duration-150"
                style={{
                  color: "var(--text-secondary)",
                  border: "1px solid var(--border-primary)",
                }}
              >
                Cancel
              </button>
            </div>
          </CardContent>
        </Card>
      </form>
    </div>
  );
}
