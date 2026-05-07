"use client";

import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/loading";
import { Inbox, X } from "lucide-react";

interface InboxMessage {
  id: string; from_email: string; from_name: string | null; to_email: string;
  subject: string; body_preview: string; classification: string;
  campaign_name: string | null; received_at: string; is_read: boolean;
}

interface ThreadMessage { id: string; from_email: string; body: string; sent_at: string; direction: "inbound" | "outbound"; }

const CLASSIFICATION_VARIANT: Record<string, "default" | "success" | "warning" | "error"> = {
  reply: "success", bounce: "error", auto_reply: "warning", out_of_office: "default",
};

export default function InboxPage() {
  const [messages, setMessages] = useState<InboxMessage[]>([]);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState("all");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [thread, setThread] = useState<ThreadMessage[]>([]);
  const [threadLoading, setThreadLoading] = useState(false);

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams();
    if (tab !== "all") params.set("classification", tab);
    api.get(`/api/outreach/inbox?${params.toString()}`).then(async (resp) => { if (resp.ok) setMessages(unwrapList<InboxMessage>(await resp.json())); }).catch(() => {}).finally(() => setLoading(false));
  }, [tab]);

  async function openThread(messageId: string) {
    setSelectedId(messageId);
    setThreadLoading(true);
    try { const resp = await api.get(`/api/outreach/inbox/${messageId}/thread`); if (resp.ok) setThread(unwrapList<ThreadMessage>(await resp.json())); } catch {} finally { setThreadLoading(false); }
  }

  const tabs = [
    { key: "all", label: "All" },
    { key: "reply", label: "Replies" },
    { key: "bounce", label: "Bounces" },
    { key: "auto_reply", label: "Auto-replies" },
  ];

  return (
    <div>
      <PageHeader title="Inbox" breadcrumbs={[{ label: "Outreach", href: "/outreach" }, { label: "Inbox" }]} />

      <div className="flex gap-2 mb-4">
        {tabs.map((t) => (
          <button key={t.key} onClick={() => { setTab(t.key); setSelectedId(null); }} className="px-3 py-1.5 text-sm rounded-lg border transition-colors duration-150" style={{ background: tab === t.key ? "var(--accent)" : "var(--bg-card)", color: tab === t.key ? "#ffffff" : "var(--text-secondary)", borderColor: tab === t.key ? "var(--accent)" : "var(--border-primary)" }}>
            {t.label}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="space-y-2">{Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-16 w-full" />)}</div>
      ) : (
        <div className="flex gap-4">
          {/* Message List */}
          <Card className={selectedId ? "w-1/2" : "w-full"}>
            <CardContent className="p-0">
              {messages.length === 0 ? (
                <EmptyState icon={Inbox} title="No messages" />
              ) : (
                <ul>
                  {messages.map((m) => (
                    <li
                      key={m.id}
                      onClick={() => openThread(m.id)}
                      className="px-4 py-3 cursor-pointer border-b transition-colors duration-150"
                      style={{
                        borderColor: "var(--border-subtle)",
                        background: selectedId === m.id ? "var(--bg-elevated)" : "transparent",
                        fontWeight: m.is_read ? 400 : 500,
                      }}
                      onMouseEnter={(e) => { if (selectedId !== m.id) e.currentTarget.style.background = "var(--bg-card-hover)"; }}
                      onMouseLeave={(e) => { if (selectedId !== m.id) e.currentTarget.style.background = "transparent"; }}
                    >
                      <div className="flex justify-between items-start">
                        <div className="min-w-0 flex-1">
                          <p className="text-sm truncate" style={{ color: "var(--text-primary)" }}>{m.from_name || m.from_email}</p>
                          <p className="text-sm truncate" style={{ color: "var(--text-secondary)" }}>{m.subject}</p>
                          <p className="text-xs truncate mt-0.5" style={{ color: "var(--text-muted)" }}>{m.body_preview}</p>
                        </div>
                        <div className="ml-3 shrink-0 text-right">
                          <Badge variant={CLASSIFICATION_VARIANT[m.classification] || "default"}>{m.classification}</Badge>
                          <p className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>{new Date(m.received_at).toLocaleString()}</p>
                        </div>
                      </div>
                      {m.campaign_name && <p className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>Campaign: {m.campaign_name}</p>}
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>

          {/* Thread View */}
          {selectedId && (
            <Card className="w-1/2">
              <CardContent className="p-6">
                <div className="flex justify-between items-center mb-4">
                  <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>Conversation Thread</h2>
                  <button onClick={() => setSelectedId(null)} style={{ color: "var(--text-muted)" }}><X size={18} /></button>
                </div>
                {threadLoading ? (
                  <div className="space-y-2">{Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-20 w-full" />)}</div>
                ) : thread.length === 0 ? (
                  <EmptyState icon={Inbox} title="No thread data" className="py-6" />
                ) : (
                  <div className="space-y-4 max-h-[600px] overflow-y-auto">
                    {thread.map((msg) => (
                      <div key={msg.id} className={`p-3 rounded-lg text-sm ${msg.direction === "outbound" ? "ml-8" : "mr-8"}`} style={{ background: msg.direction === "outbound" ? "var(--bg-elevated)" : "var(--bg-card)" }}>
                        <p className="text-xs mb-1" style={{ color: "var(--text-muted)" }}>{msg.from_email} &middot; {new Date(msg.sent_at).toLocaleString()}</p>
                        <p className="whitespace-pre-wrap" style={{ color: "var(--text-primary)" }}>{msg.body}</p>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
