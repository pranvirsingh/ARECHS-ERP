"use client";

import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/loading";
import { showToast } from "@/components/ui/toast";
import { Mail, Phone, Trash2, RefreshCw } from "lucide-react";

interface EmailAccount {
  id: string; email: string; provider: string; is_active: boolean; needs_reauth: boolean;
  last_error: string | null; daily_send_limit: number; emails_sent_today: number;
  last_synced_at: string | null; warmup_enabled: boolean; warmup_reputation: number | null;
  warmup_sent_today: number; warmup_received_today: number;
}

interface WhatsAppSession { id: string; phone_number: string; status: string; last_connected_at: string | null; }

export default function AccountsPage() {
  const [accounts, setAccounts] = useState<EmailAccount[]>([]);
  const [whatsapp, setWhatsapp] = useState<WhatsAppSession[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([api.get("/api/outreach/accounts"), api.get("/api/outreach/whatsapp/sessions")])
      .then(async ([aResp, wResp]) => {
        if (aResp.ok) setAccounts(unwrapList<EmailAccount>(await aResp.json()));
        if (wResp.ok) setWhatsapp(unwrapList<WhatsAppSession>(await wResp.json()));
      }).catch(() => {}).finally(() => setLoading(false));
  }, []);

  async function connectGmail() {
    try { const resp = await api.get("/api/outreach/gmail/auth-url"); if (resp.ok) { const { url } = await resp.json(); window.location.href = url; } } catch { showToast("Failed to start Gmail OAuth", "error"); }
  }

  async function disconnectAccount(accountId: string) {
    const resp = await api.delete(`/api/outreach/accounts/${accountId}`);
    if (resp.ok) { setAccounts((prev) => prev.filter((a) => a.id !== accountId)); showToast("Account disconnected", "success"); }
  }

  if (loading) return <div><Skeleton className="h-8 w-48 mb-6" /><div className="grid grid-cols-1 md:grid-cols-2 gap-4">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-40" />)}</div></div>;

  function repColor(score: number | null) {
    if (score == null) return "var(--text-muted)";
    if (score >= 80) return "var(--success)";
    if (score >= 50) return "var(--warning)";
    return "var(--error)";
  }

  return (
    <div>
      <PageHeader
        title="Connected Accounts"
        breadcrumbs={[{ label: "Outreach", href: "/outreach" }, { label: "Accounts" }]}
        actions={
          <button onClick={connectGmail} className="inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium text-white" style={{ background: "var(--accent)" }}>
            <Mail size={16} /> Connect Gmail
          </button>
        }
      />

      {/* Email Accounts */}
      <h2 className="text-base font-semibold mb-3" style={{ color: "var(--text-primary)" }}>Email Accounts</h2>
      {accounts.length === 0 ? (
        <EmptyState icon={Mail} title="No email accounts connected" description="Connect a Gmail account to start sending campaigns" />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-8">
          {accounts.map((acc) => (
            <Card key={acc.id}>
              <CardContent className="p-6">
                <div className="flex justify-between items-start">
                  <div>
                    <p className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>{acc.email}</p>
                    <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>{acc.provider}</p>
                  </div>
                  {acc.needs_reauth ? <Badge variant="error">Needs Reauth</Badge> : acc.is_active ? <Badge variant="success">Active</Badge> : <Badge variant="default">Inactive</Badge>}
                </div>

                <div className="mt-4 space-y-2 text-sm">
                  <div className="flex justify-between"><span style={{ color: "var(--text-muted)" }}>Today's sends</span><span style={{ color: "var(--text-primary)" }}>{acc.emails_sent_today} / {acc.daily_send_limit}</span></div>
                  <div className="w-full h-2 rounded-full overflow-hidden" style={{ background: "var(--bg-elevated)" }}>
                    <div className="h-full rounded-full" style={{ width: `${Math.min((acc.emails_sent_today / acc.daily_send_limit) * 100, 100)}%`, background: "var(--accent)" }} />
                  </div>

                  {/* Warmup Fields */}
                  <div className="pt-2 border-t" style={{ borderColor: "var(--border-primary)" }}>
                    <div className="flex justify-between"><span style={{ color: "var(--text-muted)" }}>Warmup</span><Badge variant={acc.warmup_enabled ? "success" : "default"}>{acc.warmup_enabled ? "Enabled" : "Disabled"}</Badge></div>
                    {acc.warmup_enabled && (
                      <>
                        <div className="flex justify-between mt-1"><span style={{ color: "var(--text-muted)" }}>Reputation</span><span className="font-medium" style={{ color: repColor(acc.warmup_reputation) }}>{acc.warmup_reputation != null ? `${acc.warmup_reputation}%` : "N/A"}</span></div>
                        <div className="flex justify-between mt-1"><span style={{ color: "var(--text-muted)" }}>Warmup today</span><span style={{ color: "var(--text-secondary)" }}>{acc.warmup_sent_today} sent / {acc.warmup_received_today} received</span></div>
                      </>
                    )}
                  </div>

                  {acc.last_synced_at && <p className="text-xs" style={{ color: "var(--text-muted)" }}>Last synced: {new Date(acc.last_synced_at).toLocaleString()}</p>}
                  {acc.last_error && <p className="text-xs" style={{ color: "var(--error)" }}>Error: {acc.last_error}</p>}
                </div>

                <div className="mt-4 pt-3 border-t" style={{ borderColor: "var(--border-primary)" }}>
                  <button onClick={() => disconnectAccount(acc.id)} className="inline-flex items-center gap-1 text-xs" style={{ color: "var(--error)" }}><Trash2 size={12} /> Disconnect</button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {/* WhatsApp */}
      <h2 className="text-base font-semibold mb-3" style={{ color: "var(--text-primary)" }}>WhatsApp Sessions</h2>
      {whatsapp.length === 0 ? (
        <EmptyState icon={Phone} title="No WhatsApp sessions" description="WhatsApp bridge integration coming soon" />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {whatsapp.map((ws) => (
            <Card key={ws.id}>
              <CardContent className="p-6">
                <div className="flex justify-between items-center">
                  <div>
                    <p className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>{ws.phone_number}</p>
                    <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>{ws.last_connected_at ? `Connected: ${new Date(ws.last_connected_at).toLocaleString()}` : "Never connected"}</p>
                  </div>
                  <Badge variant={ws.status === "connected" ? "success" : "default"}>{ws.status}</Badge>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
