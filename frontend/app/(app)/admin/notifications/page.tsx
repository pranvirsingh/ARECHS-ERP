"use client";

import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Modal } from "@/components/ui/modal";
import { showToast } from "@/components/ui/toast";
import { Bell, Plus, Send, Loader2 } from "lucide-react";

interface NotificationEntry {
  id: string;
  title: string;
  body: string | null;
  module: string | null;
  target: string;
  created_by: string;
  created_at: string;
  read_count: number;
  total_count: number;
}

export default function NotificationsPage() {
  const [notifications, setNotifications] = useState<NotificationEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [showBroadcast, setShowBroadcast] = useState(false);
  const [sending, setSending] = useState(false);

  const [broadcastForm, setBroadcastForm] = useState({
    title: "",
    body: "",
    module: "",
    target: "all",
  });

  useEffect(() => {
    api
      .get("/api/admin/notifications")
      .then(async (resp) => {
        if (resp.ok) setNotifications(unwrapList<NotificationEntry>(await resp.json()));
      })
      .finally(() => setLoading(false));
  }, []);

  const sendBroadcast = async () => {
    if (!broadcastForm.title.trim()) {
      showToast("Title is required", "warning");
      return;
    }
    setSending(true);
    try {
      const resp = await api.post("/api/admin/notifications/broadcast", {
        title: broadcastForm.title,
        body: broadcastForm.body || null,
        module: broadcastForm.module || null,
        target: broadcastForm.target,
      });
      if (resp.ok) {
        showToast("Notification sent", "success");
        setShowBroadcast(false);
        setBroadcastForm({ title: "", body: "", module: "", target: "all" });
        // Reload
        const r = await api.get("/api/admin/notifications");
        if (r.ok) setNotifications(await r.json());
      } else {
        showToast("Failed to send notification", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setSending(false);
    }
  };

  const columns: Column[] = [
    {
      key: "title",
      label: "Title",
      sortable: true,
      render: (row: NotificationEntry) => (
        <div>
          <span className="font-medium" style={{ color: "var(--text-primary)" }}>
            {row.title}
          </span>
          {row.body && (
            <p className="text-xs mt-0.5 truncate max-w-xs" style={{ color: "var(--text-muted)" }}>
              {row.body}
            </p>
          )}
        </div>
      ),
    },
    {
      key: "module",
      label: "Module",
      render: (row: NotificationEntry) =>
        row.module ? <Badge variant="info">{row.module}</Badge> : <span style={{ color: "var(--text-faint)" }}>General</span>,
    },
    {
      key: "target",
      label: "Target",
      render: (row: NotificationEntry) => (
        <Badge variant="outline">{row.target}</Badge>
      ),
    },
    {
      key: "read_count",
      label: "Read",
      render: (row: NotificationEntry) => (
        <span className="text-xs" style={{ color: "var(--text-secondary)" }}>
          {row.read_count}/{row.total_count}
        </span>
      ),
    },
    {
      key: "created_by",
      label: "Sent By",
    },
    {
      key: "created_at",
      label: "Date",
      render: (row: NotificationEntry) => (
        <span className="text-xs" style={{ color: "var(--text-muted)" }}>
          {new Date(row.created_at).toLocaleString()}
        </span>
      ),
    },
  ];

  const inputStyle: React.CSSProperties = {
    background: "var(--bg-input)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  return (
    <div>
      <PageHeader
        title="Notifications"
        subtitle="Manage and broadcast system notifications"
        breadcrumbs={[
          { label: "Admin", href: "/admin" },
          { label: "Notifications" },
        ]}
        actions={
          <button
            onClick={() => setShowBroadcast(true)}
            className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors duration-150"
            style={{ background: "var(--accent)", color: "#ffffff" }}
          >
            <Plus size={16} />
            Broadcast
          </button>
        }
      />

      <DataTable
        columns={columns}
        data={notifications}
        loading={loading}
        emptyMessage="No notifications sent"
        emptyIcon={Bell}
      />

      <Modal
        open={showBroadcast}
        onClose={() => setShowBroadcast(false)}
        title="Send Broadcast Notification"
        size="md"
      >
        <div className="space-y-4">
          <div>
            <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
              Title
            </label>
            <input
              type="text"
              value={broadcastForm.title}
              onChange={(e) => setBroadcastForm({ ...broadcastForm, title: e.target.value })}
              className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
              style={inputStyle}
              placeholder="Notification title"
            />
          </div>
          <div>
            <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
              Body (optional)
            </label>
            <textarea
              value={broadcastForm.body}
              onChange={(e) => setBroadcastForm({ ...broadcastForm, body: e.target.value })}
              rows={3}
              className="w-full rounded-lg border px-3 py-2 text-sm outline-none resize-none"
              style={inputStyle}
              placeholder="Notification body"
            />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
                Module (optional)
              </label>
              <input
                type="text"
                value={broadcastForm.module}
                onChange={(e) => setBroadcastForm({ ...broadcastForm, module: e.target.value })}
                className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                style={inputStyle}
                placeholder="e.g. admin"
              />
            </div>
            <div>
              <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
                Target
              </label>
              <select
                value={broadcastForm.target}
                onChange={(e) => setBroadcastForm({ ...broadcastForm, target: e.target.value })}
                className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                style={inputStyle}
              >
                <option value="all">All Users</option>
                <option value="admins">Admins Only</option>
              </select>
            </div>
          </div>
        </div>
        <div className="flex justify-end gap-2 mt-4">
          <button
            onClick={() => setShowBroadcast(false)}
            className="rounded-lg border px-3 py-1.5 text-sm"
            style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
          >
            Cancel
          </button>
          <button
            onClick={sendBroadcast}
            disabled={sending}
            className="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium disabled:opacity-50"
            style={{ background: "var(--accent)", color: "#ffffff" }}
          >
            {sending ? <Loader2 size={14} className="animate-spin" /> : <Send size={14} />}
            {sending ? "Sending..." : "Send"}
          </button>
        </div>
      </Modal>
    </div>
  );
}
