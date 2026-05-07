"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Modal } from "@/components/ui/modal";
import { showToast } from "@/components/ui/toast";
import { Skeleton } from "@/components/ui/loading";
import { EmptyState } from "@/components/ui/empty-state";
import { Bell, Send, Package, X } from "lucide-react";

interface DA {
  id: string;
  da_number: string;
  status: string;
  dispatch_to_name: string | null;
  dispatch_to_city: string | null;
  dispatch_through: string | null;
  destination: string | null;
  total_value: number | null;
  da_date: string;
}

const inputCls = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors duration-150";
const inputStyle: React.CSSProperties = {
  background: "var(--bg-card)",
  borderColor: "var(--border-primary)",
  color: "var(--text-primary)",
};
const labelCls = "block text-xs font-medium uppercase tracking-wider mb-1";
const labelStyle: React.CSSProperties = { color: "var(--text-muted)" };

export default function DANotifyPage() {
  const params = useParams();
  const router = useRouter();
  const daId = params.id as string;

  const [da, setDa] = useState<DA | null>(null);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [notifyForm, setNotifyForm] = useState({
    recipient_email: "",
    subject: "",
    body: "",
  });

  useEffect(() => {
    async function load() {
      try {
        const resp = await api.get(`/api/operations/dispatch-advice/${daId}`);
        if (resp.ok) {
          const data = await resp.json();
          setDa(data);
          // Pre-fill email template
          setNotifyForm({
            recipient_email: "",
            subject: `Dispatch Notification: ${data.da_number}`,
            body: `Dear ${data.dispatch_to_name || "Customer"},\n\nWe are pleased to inform you that your order (DA: ${data.da_number}) has been dispatched.\n\nDispatch Details:\n- DA Number: ${data.da_number}\n- Dispatched via: ${data.dispatch_through || "N/A"}\n- Destination: ${data.destination || data.dispatch_to_city || "N/A"}\n- Total Value: ${data.total_value != null ? Number(data.total_value).toLocaleString() : "N/A"}\n\nPlease expect delivery as per the agreed schedule. For any queries, please contact our operations team.\n\nBest regards,\nOperations Team`,
          });
        }
      } catch {
        // handled below
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [daId]);

  async function handleSend() {
    setSending(true);
    try {
      const payload = {
        recipient_email: notifyForm.recipient_email,
        subject: notifyForm.subject,
        body: notifyForm.body,
      };
      const resp = await api.post(`/api/operations/dispatch-advice/${daId}/notify`, payload);
      if (resp.ok) {
        setShowConfirm(false);
        showToast("Notification sent successfully", "success");
        router.push(`/operations/dispatch-advice/${daId}`);
      } else {
        const errData = await resp.json().catch(() => null);
        showToast(errData?.detail || "Failed to send notification", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setSending(false);
    }
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-48 w-full" />
      </div>
    );
  }

  if (!da) {
    return <EmptyState icon={Package} title="Dispatch advice not found" />;
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Notify Customer"
        subtitle={`Send dispatch notification for ${da.da_number}`}
        breadcrumbs={[
          { label: "Operations", href: "/operations" },
          { label: "Dispatch Advice", href: "/operations/dispatch-advice" },
          { label: da.da_number, href: `/operations/dispatch-advice/${daId}` },
          { label: "Notify" },
        ]}
      />

      <Card>
        <CardHeader>
          <CardTitle>Email Notification</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="space-y-4">
            <div>
              <label className={labelCls} style={labelStyle}>Recipient Email *</label>
              <input
                type="email"
                value={notifyForm.recipient_email}
                onChange={(e) => setNotifyForm((f) => ({ ...f, recipient_email: e.target.value }))}
                className={inputCls}
                style={inputStyle}
                placeholder="customer@example.com"
                required
              />
            </div>
            <div>
              <label className={labelCls} style={labelStyle}>Subject</label>
              <input
                type="text"
                value={notifyForm.subject}
                onChange={(e) => setNotifyForm((f) => ({ ...f, subject: e.target.value }))}
                className={inputCls}
                style={inputStyle}
              />
            </div>
            <div>
              <label className={labelCls} style={labelStyle}>Email Body</label>
              <textarea
                value={notifyForm.body}
                onChange={(e) => setNotifyForm((f) => ({ ...f, body: e.target.value }))}
                rows={12}
                className={inputCls}
                style={{ ...inputStyle, fontFamily: "monospace", fontSize: "13px" }}
              />
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Email Preview */}
      <Card>
        <CardHeader>
          <CardTitle>Preview</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="rounded-lg border p-4" style={{ borderColor: "var(--border-primary)", background: "var(--bg-elevated)" }}>
            <div className="text-xs mb-2" style={{ color: "var(--text-muted)" }}>
              To: <span style={{ color: "var(--text-primary)" }}>{notifyForm.recipient_email || "(no recipient)"}</span>
            </div>
            <div className="text-xs mb-3" style={{ color: "var(--text-muted)" }}>
              Subject: <span style={{ color: "var(--text-primary)" }}>{notifyForm.subject}</span>
            </div>
            <div
              className="text-sm whitespace-pre-wrap leading-relaxed"
              style={{ color: "var(--text-primary)" }}
            >
              {notifyForm.body}
            </div>
          </div>
        </CardContent>
      </Card>

      <div className="flex gap-3">
        <button
          onClick={() => {
            if (!notifyForm.recipient_email) {
              showToast("Recipient email is required", "warning");
              return;
            }
            setShowConfirm(true);
          }}
          className="inline-flex items-center gap-2 text-white text-sm font-medium px-4 py-2 rounded-lg transition-colors duration-150"
          style={{ background: "var(--accent)" }}
        >
          <Send size={14} />
          Send Notification
        </button>
        <button
          onClick={() => router.push(`/operations/dispatch-advice/${daId}`)}
          className="inline-flex items-center gap-2 border text-sm px-4 py-2 rounded-lg transition-colors duration-150"
          style={{ background: "var(--bg-card)", borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
        >
          <X size={16} /> Cancel
        </button>
      </div>

      <Modal
        open={showConfirm}
        onClose={() => setShowConfirm(false)}
        title="Confirm Send"
        footer={
          <>
            <button
              onClick={() => setShowConfirm(false)}
              className="border text-sm px-4 py-2 rounded-lg transition-colors duration-150"
              style={{ background: "var(--bg-card)", borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
            >
              Cancel
            </button>
            <button
              onClick={handleSend}
              disabled={sending}
              className="inline-flex items-center gap-2 text-white text-sm font-medium px-4 py-2 rounded-lg disabled:opacity-50 transition-colors duration-150"
              style={{ background: "var(--accent)" }}
            >
              <Send size={14} />
              {sending ? "Sending..." : "Confirm Send"}
            </button>
          </>
        }
      >
        <p className="text-sm" style={{ color: "var(--text-primary)" }}>
          Are you sure you want to send this dispatch notification to{" "}
          <strong>{notifyForm.recipient_email}</strong>?
        </p>
      </Modal>
    </div>
  );
}
