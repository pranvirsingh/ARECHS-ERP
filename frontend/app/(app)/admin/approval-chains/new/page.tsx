"use client";

import { useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { humanize } from "@/lib/utils";
import { Loader2, Plus, Trash2, GripVertical, User, Users } from "lucide-react";

interface OrgOption {
  id: string;
  name: string;
  code: string;
}

interface UserOption {
  id: string;
  full_name: string;
  title: string | null;
  email: string;
}

interface StepForm {
  step_order: number;
  approver_type: "reporting_manager" | "specific_user";
  approver_id: string;
  can_skip: boolean;
}

const ENTITY_TYPES = [
  "purchase_order",
  "indent",
  "expense_request",
  "bill_approval",
  "dispatch_advice",
  "leave_request",
  "production_batch",
  "quality_complaint",
  "travel_request",
  "hiring_request",
];

export default function NewApprovalChainPage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const editId = searchParams.get("edit");

  const [saving, setSaving] = useState(false);
  const [orgNodes, setOrgNodes] = useState<OrgOption[]>([]);
  const [users, setUsers] = useState<UserOption[]>([]);
  const [chainName, setChainName] = useState("");

  const [form, setForm] = useState({
    entity_type: "",
    company_id: "",
  });

  const [steps, setSteps] = useState<StepForm[]>([
    { step_order: 1, approver_type: "reporting_manager", approver_id: "", can_skip: false },
  ]);

  useEffect(() => {
    api.get("/api/admin/org-nodes").then(async (r) => {
      if (r.ok) {
        const nodes = await r.json();
        setOrgNodes(nodes.filter((n: OrgOption & { node_type?: string }) => n.node_type === "company" || !n.node_type));
      }
    });
    api.get("/api/admin/users").then(async (r) => {
      if (r.ok) setUsers(await r.json());
    });

    // If editing, load existing chain
    if (editId) {
      api.get("/api/admin/approval-chains").then(async (r) => {
        if (r.ok) {
          const chains = await r.json();
          const chain = chains.find((c: { id: string }) => c.id === editId);
          if (chain) {
            setForm({ entity_type: chain.entity_type, company_id: chain.company_id });
            setChainName(chain.name);
            if (chain.steps && chain.steps.length > 0) {
              setSteps(chain.steps.map((s: { step_order: number; approver_type: string; approver_id: string; can_skip: boolean }) => ({
                step_order: s.step_order,
                approver_type: s.approver_type as "reporting_manager" | "specific_user",
                approver_id: s.approver_id || "",
                can_skip: s.can_skip,
              })));
            }
          }
        }
      });
    }
  }, [editId]);

  const addStep = () => {
    setSteps((prev) => [
      ...prev,
      { step_order: prev.length + 1, approver_type: "specific_user", approver_id: "", can_skip: false },
    ]);
  };

  const removeStep = (idx: number) => {
    setSteps((prev) =>
      prev.filter((_, i) => i !== idx).map((s, i) => ({ ...s, step_order: i + 1 }))
    );
  };

  const updateStep = (idx: number, updates: Partial<StepForm>) => {
    setSteps((prev) =>
      prev.map((s, i) => (i === idx ? { ...s, ...updates } : s))
    );
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.entity_type || !form.company_id) {
      showToast("Please select entity type and company", "warning");
      return;
    }
    if (steps.some((s) => s.approver_type === "specific_user" && !s.approver_id)) {
      showToast("All steps with specific approver must have a person selected", "warning");
      return;
    }

    setSaving(true);
    try {
      const payload = {
        entity_type: form.entity_type,
        company_id: form.company_id,
        name: chainName || humanize(form.entity_type) + " Approval",
        steps: steps.map((s) => ({
          step_order: s.step_order,
          approver_type: s.approver_type,
          approver_id: s.approver_type === "specific_user" ? s.approver_id : null,
          can_skip: s.can_skip,
        })),
      };

      const resp = await api.post("/api/admin/approval-chains", payload);
      if (resp.ok) {
        showToast("Approval chain saved", "success");
        router.push("/admin/approval-chains");
      } else {
        const err = await resp.json().catch(() => null);
        showToast(err?.detail || "Failed to save chain", "error");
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

  return (
    <div>
      <PageHeader
        title={editId ? "Edit Approval Chain" : "Create Approval Chain"}
        subtitle="Define who approves what, in what order"
        breadcrumbs={[
          { label: "Admin", href: "/admin/users" },
          { label: "Delegation of Authority", href: "/admin/approval-chains" },
          { label: editId ? "Edit" : "New" },
        ]}
      />

      <form onSubmit={handleSubmit}>
        <Card className="mb-4">
          <CardContent className="p-6 space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div>
                <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
                  Workflow Name
                </label>
                <input
                  type="text"
                  value={chainName}
                  onChange={(e) => setChainName(e.target.value)}
                  placeholder="e.g. PO Approval"
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                  style={inputStyle}
                />
              </div>
              <div>
                <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
                  Entity Type
                </label>
                <select
                  value={form.entity_type}
                  onChange={(e) => setForm({ ...form, entity_type: e.target.value })}
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                  style={inputStyle}
                  required
                >
                  <option value="">Select what needs approval...</option>
                  {ENTITY_TYPES.map((t) => (
                    <option key={t} value={t}>{humanize(t)}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
                  Company
                </label>
                <select
                  value={form.company_id}
                  onChange={(e) => setForm({ ...form, company_id: e.target.value })}
                  className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                  style={inputStyle}
                  required
                >
                  <option value="">Select company...</option>
                  {orgNodes.map((o) => (
                    <option key={o.id} value={o.id}>{o.name}</option>
                  ))}
                </select>
              </div>
            </div>
          </CardContent>
        </Card>

        <div className="mb-3 flex items-center justify-between">
          <h3 className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
            Approval Steps (in order)
          </h3>
          <button
            type="button"
            onClick={addStep}
            className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-medium border transition-colors duration-150"
            style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
          >
            <Plus size={12} />
            Add Step
          </button>
        </div>

        <div className="space-y-2">
          {steps.map((step, idx) => (
            <Card key={idx}>
              <CardContent className="p-4">
                <div className="flex items-center gap-3">
                  <GripVertical size={14} style={{ color: "var(--text-faint)" }} />
                  <div
                    className="flex items-center justify-center w-7 h-7 rounded-full text-xs font-bold shrink-0"
                    style={{ background: "var(--accent-muted)", color: "var(--accent)" }}
                  >
                    {step.step_order}
                  </div>

                  {/* Approver type toggle */}
                  <div className="flex rounded-lg border overflow-hidden shrink-0" style={{ borderColor: "var(--border-primary)" }}>
                    <button
                      type="button"
                      onClick={() => updateStep(idx, { approver_type: "reporting_manager", approver_id: "" })}
                      className="px-2.5 py-1.5 text-xs font-medium flex items-center gap-1 transition-colors"
                      style={{
                        background: step.approver_type === "reporting_manager" ? "var(--accent)" : "var(--bg-card)",
                        color: step.approver_type === "reporting_manager" ? "#fff" : "var(--text-muted)",
                      }}
                      title="Auto-resolved from employee hierarchy"
                    >
                      <Users size={12} />
                      Manager
                    </button>
                    <button
                      type="button"
                      onClick={() => updateStep(idx, { approver_type: "specific_user" })}
                      className="px-2.5 py-1.5 text-xs font-medium flex items-center gap-1 transition-colors"
                      style={{
                        background: step.approver_type === "specific_user" ? "var(--accent)" : "var(--bg-card)",
                        color: step.approver_type === "specific_user" ? "#fff" : "var(--text-muted)",
                      }}
                      title="Pick a specific person"
                    >
                      <User size={12} />
                      Person
                    </button>
                  </div>

                  {/* Person picker (only for specific_user) */}
                  <div className="flex-1">
                    {step.approver_type === "reporting_manager" ? (
                      <div
                        className="rounded-lg border px-3 py-2 text-sm"
                        style={{
                          ...inputStyle,
                          color: "var(--text-muted)",
                          fontStyle: "italic",
                        }}
                      >
                        Auto-resolved from employee&apos;s reporting manager
                      </div>
                    ) : (
                      <select
                        value={step.approver_id}
                        onChange={(e) => updateStep(idx, { approver_id: e.target.value })}
                        className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                        style={inputStyle}
                        required
                      >
                        <option value="">Select person...</option>
                        {users.map((u) => (
                          <option key={u.id} value={u.id}>
                            {u.full_name}{u.title ? ` (${u.title})` : ""}
                          </option>
                        ))}
                      </select>
                    )}
                  </div>

                  {/* Can skip toggle */}
                  <div className="flex items-center gap-2 shrink-0">
                    <button
                      type="button"
                      onClick={() => updateStep(idx, { can_skip: !step.can_skip })}
                      className="w-10 h-5 rounded-full relative transition-colors duration-150"
                      style={{
                        background: !step.can_skip ? "var(--accent)" : "var(--bg-elevated)",
                      }}
                    >
                      <span
                        className="absolute top-0.5 w-4 h-4 rounded-full transition-transform duration-150"
                        style={{
                          background: "#fff",
                          left: !step.can_skip ? "22px" : "2px",
                        }}
                      />
                    </button>
                    <span className="text-xs whitespace-nowrap" style={{ color: "var(--text-muted)" }}>
                      Required
                    </span>
                  </div>

                  {steps.length > 1 && (
                    <button
                      type="button"
                      onClick={() => removeStep(idx)}
                      className="p-1 rounded transition-colors duration-150 shrink-0"
                      style={{ color: "var(--text-muted)" }}
                      onMouseEnter={(e) => (e.currentTarget.style.color = "var(--error)")}
                      onMouseLeave={(e) => (e.currentTarget.style.color = "var(--text-muted)")}
                    >
                      <Trash2 size={14} />
                    </button>
                  )}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>

        <div className="flex items-center gap-3 mt-4">
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-50"
            style={{ background: "var(--accent)", color: "#ffffff" }}
          >
            {saving && <Loader2 size={14} className="animate-spin" />}
            {saving ? "Saving..." : editId ? "Update Chain" : "Create Chain"}
          </button>
          <button
            type="button"
            onClick={() => router.push("/admin/approval-chains")}
            className="rounded-lg border px-4 py-2 text-sm font-medium"
            style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
          >
            Cancel
          </button>
        </div>
      </form>
    </div>
  );
}
