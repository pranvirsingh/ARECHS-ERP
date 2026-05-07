"use client";

import { useCallback, useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Modal } from "@/components/ui/modal";
import { showToast } from "@/components/ui/toast";
import {
  RefreshCw,
  Play,
  AlertTriangle,
  Download,
  FileText,
  Inbox,
} from "lucide-react";

interface TallySyncStateOut {
  org_node_id: string;
  tally_company_key: string;
  voucher_type: string;
  last_alter_id: number;
  last_sync_at: string | null;
  last_success_at: string | null;
  last_error: string | null;
  is_locked: boolean;
}

interface TallyVoucherReviewOut {
  id: string;
  org_node_id: string;
  tally_company_key: string;
  voucher_type: string;
  tally_master_id: string;
  tally_alter_id: number;
  voucher_number: string | null;
  voucher_date: string | null;
  party: string | null;
  amount: string | null;
  reference: string | null;
  reason: string;
  notes: string | null;
  resolved_at: string | null;
  resolution_action: string | null;
  created_at: string;
}

interface SyncRunResult {
  org_node_id: string;
  voucher_type: string;
  started_at: string;
  ended_at: string;
  pulled: number;
  matched: number;
  unmatched: number;
  updated: number;
  cancelled: number;
  errors: number;
  new_max_alter_id: number;
}

type ReviewStatus = "unresolved" | "resolved" | "all";
type ResolveAction = "manual_link" | "create_da" | "ignore" | "reprocess";

const COMPANIES = ["RMCPL", "SCPL", "CETL", "RMCPCPL"];

function reasonVariant(
  reason: string,
): "default" | "warning" | "error" | "info" {
  switch (reason) {
    case "no_reference":
      return "warning";
    case "ref_not_found":
      return "info";
    case "duplicate_invoice":
      return "error";
    case "conflict":
      return "error";
    default:
      return "default";
  }
}

function formatDate(value: string | null): string {
  if (!value) return "—";
  try {
    return new Date(value).toLocaleString();
  } catch {
    return value;
  }
}

export default function TallySyncPage() {
  const [statusRows, setStatusRows] = useState<TallySyncStateOut[]>([]);
  const [statusLoading, setStatusLoading] = useState(true);
  const [running, setRunning] = useState(false);

  const [reviewRows, setReviewRows] = useState<TallyVoucherReviewOut[]>([]);
  const [reviewLoading, setReviewLoading] = useState(true);
  const [reviewStatus, setReviewStatus] = useState<ReviewStatus>("unresolved");

  const [resolveOpen, setResolveOpen] = useState(false);
  const [resolveTarget, setResolveTarget] =
    useState<TallyVoucherReviewOut | null>(null);
  const [resolveAction, setResolveAction] =
    useState<ResolveAction>("ignore");
  const [resolveTargetId, setResolveTargetId] = useState("");
  const [resolveNotes, setResolveNotes] = useState("");
  const [resolveSubmitting, setResolveSubmitting] = useState(false);

  const [pdfCompany, setPdfCompany] = useState(COMPANIES[0]);
  const [pdfMasterId, setPdfMasterId] = useState("");
  const [pdfDownloading, setPdfDownloading] = useState(false);

  const loadStatus = useCallback(() => {
    setStatusLoading(true);
    api
      .get("/api/tally-sync/status")
      .then(async (resp) => {
        if (resp.ok) {
          setStatusRows(unwrapList<TallySyncStateOut>(await resp.json()));
        } else {
          showToast(`Failed to load status (${resp.status})`, "error");
        }
      })
      .catch((err) => showToast(`Status error: ${err}`, "error"))
      .finally(() => setStatusLoading(false));
  }, []);

  const loadReview = useCallback(() => {
    setReviewLoading(true);
    api
      .get(`/api/tally-sync/review?status=${reviewStatus}&limit=200`)
      .then(async (resp) => {
        if (resp.ok) {
          setReviewRows(unwrapList<TallyVoucherReviewOut>(await resp.json()));
        } else {
          showToast(`Failed to load review queue (${resp.status})`, "error");
        }
      })
      .catch((err) => showToast(`Review error: ${err}`, "error"))
      .finally(() => setReviewLoading(false));
  }, [reviewStatus]);

  useEffect(() => {
    loadStatus();
  }, [loadStatus]);

  useEffect(() => {
    loadReview();
  }, [loadReview]);

  const runSyncAll = async () => {
    setRunning(true);
    try {
      const resp = await api.post("/api/tally-sync/run", {});
      if (!resp.ok) {
        const text = await resp.text();
        showToast(`Sync failed: ${resp.status} ${text}`, "error");
        return;
      }
      const results = unwrapList<SyncRunResult>(await resp.json());
      const totals = results.reduce(
        (acc, r) => ({
          pulled: acc.pulled + (r.pulled || 0),
          matched: acc.matched + (r.matched || 0),
          unmatched: acc.unmatched + (r.unmatched || 0),
          errors: acc.errors + (r.errors || 0),
        }),
        { pulled: 0, matched: 0, unmatched: 0, errors: 0 },
      );
      showToast(
        `Sync complete · pulled ${totals.pulled} · matched ${totals.matched} · unmatched ${totals.unmatched} · errors ${totals.errors}`,
        totals.errors > 0 ? "warning" : "success",
      );
      loadStatus();
      loadReview();
    } catch (err) {
      showToast(`Sync error: ${err}`, "error");
    } finally {
      setRunning(false);
    }
  };

  const openResolve = (row: TallyVoucherReviewOut) => {
    setResolveTarget(row);
    setResolveAction("ignore");
    setResolveTargetId("");
    setResolveNotes("");
    setResolveOpen(true);
  };

  const submitResolve = async () => {
    if (!resolveTarget) return;
    setResolveSubmitting(true);
    try {
      const body: Record<string, unknown> = { action: resolveAction };
      if (resolveTargetId.trim()) body.target_id = resolveTargetId.trim();
      if (resolveNotes.trim()) body.notes = resolveNotes.trim();
      const resp = await api.post(
        `/api/tally-sync/review/${resolveTarget.id}/resolve`,
        body,
      );
      if (!resp.ok) {
        const text = await resp.text();
        showToast(`Resolve failed: ${resp.status} ${text}`, "error");
        return;
      }
      showToast("Review resolved", "success");
      setResolveOpen(false);
      setResolveTarget(null);
      loadReview();
    } catch (err) {
      showToast(`Resolve error: ${err}`, "error");
    } finally {
      setResolveSubmitting(false);
    }
  };

  const downloadPdf = async () => {
    const masterId = pdfMasterId.trim();
    if (!masterId) {
      showToast("Enter a Tally master ID", "warning");
      return;
    }
    setPdfDownloading(true);
    try {
      const resp = await api.get(
        `/api/tally-sync/invoice/${encodeURIComponent(masterId)}/pdf?company=${encodeURIComponent(pdfCompany)}`,
      );
      if (!resp.ok) {
        const text = await resp.text();
        showToast(`PDF failed: ${resp.status} ${text}`, "error");
        return;
      }
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `invoice-${masterId}.pdf`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
      showToast("PDF downloaded", "success");
    } catch (err) {
      showToast(`Download error: ${err}`, "error");
    } finally {
      setPdfDownloading(false);
    }
  };

  const statusColumns: Column[] = [
    {
      key: "tally_company_key",
      label: "Company",
      sortable: true,
      render: (row: TallySyncStateOut) => (
        <span
          className="font-medium"
          style={{ color: "var(--text-primary)" }}
        >
          {row.tally_company_key}
        </span>
      ),
    },
    { key: "voucher_type", label: "Voucher Type", sortable: true },
    {
      key: "last_alter_id",
      label: "Last AlterID",
      sortable: true,
      render: (row: TallySyncStateOut) => (
        <span className="font-mono text-xs">{row.last_alter_id}</span>
      ),
    },
    {
      key: "last_sync_at",
      label: "Last Sync",
      render: (row: TallySyncStateOut) => (
        <span className="text-xs" style={{ color: "var(--text-muted)" }}>
          {formatDate(row.last_sync_at)}
        </span>
      ),
    },
    {
      key: "last_success_at",
      label: "Last Success",
      render: (row: TallySyncStateOut) => (
        <span className="text-xs" style={{ color: "var(--text-muted)" }}>
          {formatDate(row.last_success_at)}
        </span>
      ),
    },
    {
      key: "is_locked",
      label: "State",
      render: (row: TallySyncStateOut) =>
        row.is_locked ? (
          <Badge variant="warning">Locked</Badge>
        ) : row.last_error ? (
          <Badge variant="error">Error</Badge>
        ) : (
          <Badge variant="success">Idle</Badge>
        ),
    },
    {
      key: "last_error",
      label: "Last Error",
      render: (row: TallySyncStateOut) => (
        <span
          className="text-xs"
          style={{ color: "var(--text-muted)" }}
          title={row.last_error || ""}
        >
          {row.last_error
            ? row.last_error.length > 60
              ? row.last_error.slice(0, 60) + "…"
              : row.last_error
            : "—"}
        </span>
      ),
    },
  ];

  const reviewColumns: Column[] = [
    {
      key: "tally_company_key",
      label: "Company",
      sortable: true,
    },
    {
      key: "voucher_number",
      label: "Voucher #",
      sortable: true,
      render: (row: TallyVoucherReviewOut) => (
        <span className="font-mono text-xs">
          {row.voucher_number || "—"}
        </span>
      ),
    },
    {
      key: "party",
      label: "Party",
      render: (row: TallyVoucherReviewOut) => row.party || "—",
    },
    {
      key: "amount",
      label: "Amount",
      render: (row: TallyVoucherReviewOut) => (
        <span className="font-mono text-xs">{row.amount || "—"}</span>
      ),
    },
    {
      key: "reference",
      label: "Reference",
      render: (row: TallyVoucherReviewOut) => (
        <span className="font-mono text-xs">{row.reference || "—"}</span>
      ),
    },
    {
      key: "reason",
      label: "Reason",
      render: (row: TallyVoucherReviewOut) => (
        <Badge variant={reasonVariant(row.reason)}>{row.reason}</Badge>
      ),
    },
    {
      key: "resolved_at",
      label: "Resolved",
      render: (row: TallyVoucherReviewOut) =>
        row.resolved_at ? (
          <Badge variant="success">{row.resolution_action || "yes"}</Badge>
        ) : (
          <Badge variant="default">pending</Badge>
        ),
    },
    {
      key: "actions",
      label: "Actions",
      render: (row: TallyVoucherReviewOut) =>
        row.resolved_at ? null : (
          <button
            onClick={() => openResolve(row)}
            className="inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-xs font-medium transition-colors duration-150"
            style={{
              borderColor: "var(--border-primary)",
              color: "var(--text-secondary)",
            }}
          >
            Resolve
          </button>
        ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Tally Sales Sync"
        subtitle="Pull status, dead-letter queue, and invoice PDF download"
        breadcrumbs={[
          { label: "Admin", href: "/admin" },
          { label: "Tally Sales Sync" },
        ]}
        actions={
          <div className="flex items-center gap-2">
            <button
              onClick={() => {
                loadStatus();
                loadReview();
              }}
              className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-sm font-medium transition-colors duration-150"
              style={{
                borderColor: "var(--border-primary)",
                color: "var(--text-secondary)",
              }}
            >
              <RefreshCw size={14} />
              Refresh
            </button>
            <button
              onClick={runSyncAll}
              disabled={running}
              className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors duration-150 disabled:opacity-50"
              style={{ background: "var(--accent)", color: "#ffffff" }}
            >
              <Play size={14} />
              {running ? "Running…" : "Run Sync Now"}
            </button>
          </div>
        }
      />

      {/* Sync Status */}
      <section className="mb-8">
        <div className="mb-3 flex items-center gap-2">
          <RefreshCw size={16} style={{ color: "var(--text-secondary)" }} />
          <h2
            className="text-sm font-semibold uppercase tracking-wide"
            style={{ color: "var(--text-secondary)" }}
          >
            Sync Status
          </h2>
        </div>
        <DataTable
          columns={statusColumns}
          data={statusRows}
          loading={statusLoading}
          emptyMessage="No sync state rows yet"
          emptyIcon={Inbox}
        />
      </section>

      {/* Dead Letters */}
      <section className="mb-8">
        <div className="mb-3 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <AlertTriangle size={16} style={{ color: "var(--warning)" }} />
            <h2
              className="text-sm font-semibold uppercase tracking-wide"
              style={{ color: "var(--text-secondary)" }}
            >
              Dead Letters
            </h2>
          </div>
          <select
            value={reviewStatus}
            onChange={(e) =>
              setReviewStatus(e.target.value as ReviewStatus)
            }
            className="rounded-md border px-2 py-1 text-xs"
            style={{
              background: "var(--bg-card)",
              borderColor: "var(--border-primary)",
              color: "var(--text-primary)",
            }}
          >
            <option value="unresolved">Unresolved</option>
            <option value="resolved">Resolved</option>
            <option value="all">All</option>
          </select>
        </div>
        <DataTable
          columns={reviewColumns}
          data={reviewRows}
          loading={reviewLoading}
          emptyMessage="No reviews in this filter"
          emptyIcon={Inbox}
        />
      </section>

      {/* Download PDF */}
      <section className="mb-8">
        <div className="mb-3 flex items-center gap-2">
          <FileText size={16} style={{ color: "var(--text-secondary)" }} />
          <h2
            className="text-sm font-semibold uppercase tracking-wide"
            style={{ color: "var(--text-secondary)" }}
          >
            Download Invoice PDF
          </h2>
        </div>
        <div
          className="rounded-lg border p-4"
          style={{
            background: "var(--bg-card)",
            borderColor: "var(--border-primary)",
          }}
        >
          <div className="flex flex-wrap items-end gap-3">
            <div className="flex flex-col gap-1">
              <label
                className="text-xs font-medium"
                style={{ color: "var(--text-muted)" }}
              >
                Company
              </label>
              <select
                value={pdfCompany}
                onChange={(e) => setPdfCompany(e.target.value)}
                className="rounded-md border px-2 py-2 text-sm"
                style={{
                  background: "var(--bg-elevated)",
                  borderColor: "var(--border-primary)",
                  color: "var(--text-primary)",
                  minWidth: 140,
                }}
              >
                {COMPANIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex flex-col gap-1 flex-1 min-w-[260px]">
              <label
                className="text-xs font-medium"
                style={{ color: "var(--text-muted)" }}
              >
                Tally Master ID
              </label>
              <input
                type="text"
                value={pdfMasterId}
                onChange={(e) => setPdfMasterId(e.target.value)}
                placeholder="e.g. 12345"
                className="rounded-md border px-2 py-2 text-sm font-mono"
                style={{
                  background: "var(--bg-elevated)",
                  borderColor: "var(--border-primary)",
                  color: "var(--text-primary)",
                }}
              />
            </div>
            <button
              onClick={downloadPdf}
              disabled={pdfDownloading}
              className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors duration-150 disabled:opacity-50"
              style={{ background: "var(--accent)", color: "#ffffff" }}
            >
              <Download size={14} />
              {pdfDownloading ? "Downloading…" : "Download PDF"}
            </button>
          </div>
        </div>
      </section>

      {/* Resolve Modal */}
      <Modal
        open={resolveOpen}
        onClose={() => setResolveOpen(false)}
        title="Resolve Review"
        size="md"
        footer={
          <>
            <button
              onClick={() => setResolveOpen(false)}
              className="rounded-md border px-3 py-1.5 text-sm font-medium"
              style={{
                borderColor: "#d1d5db",
                color: "#374151",
                background: "#ffffff",
              }}
            >
              Cancel
            </button>
            <button
              onClick={submitResolve}
              disabled={resolveSubmitting}
              className="rounded-md px-3 py-1.5 text-sm font-medium disabled:opacity-50"
              style={{ background: "var(--accent)", color: "#ffffff" }}
            >
              {resolveSubmitting ? "Submitting…" : "Submit"}
            </button>
          </>
        }
      >
        {resolveTarget && (
          <div className="space-y-3 text-sm" style={{ color: "#111827" }}>
            <div
              className="rounded-md p-3 text-xs"
              style={{ background: "#f3f4f6", color: "#374151" }}
            >
              <div>
                <span style={{ color: "#6b7280" }}>Voucher:</span>{" "}
                <span className="font-mono">
                  {resolveTarget.voucher_number || "—"}
                </span>
              </div>
              <div>
                <span style={{ color: "#6b7280" }}>Party:</span>{" "}
                {resolveTarget.party || "—"}
              </div>
              <div>
                <span style={{ color: "#6b7280" }}>Amount:</span>{" "}
                <span className="font-mono">
                  {resolveTarget.amount || "—"}
                </span>
              </div>
              <div>
                <span style={{ color: "#6b7280" }}>Reference:</span>{" "}
                <span className="font-mono">
                  {resolveTarget.reference || "—"}
                </span>
              </div>
              <div>
                <span style={{ color: "#6b7280" }}>Reason:</span>{" "}
                {resolveTarget.reason}
              </div>
            </div>

            <div className="flex flex-col gap-1">
              <label
                className="text-xs font-medium"
                style={{ color: "#374151" }}
              >
                Action
              </label>
              <select
                value={resolveAction}
                onChange={(e) =>
                  setResolveAction(e.target.value as ResolveAction)
                }
                className="rounded-md border px-2 py-2 text-sm"
                style={{
                  background: "#ffffff",
                  borderColor: "#d1d5db",
                  color: "#111827",
                }}
              >
                <option value="ignore">Ignore</option>
                <option value="manual_link">Manual Link</option>
                <option value="create_da">Create DA</option>
                <option value="reprocess">Reprocess</option>
              </select>
            </div>

            {(resolveAction === "manual_link" ||
              resolveAction === "create_da") && (
              <div className="flex flex-col gap-1">
                <label
                  className="text-xs font-medium"
                  style={{ color: "#374151" }}
                >
                  Target ID (UUID, optional)
                </label>
                <input
                  type="text"
                  value={resolveTargetId}
                  onChange={(e) => setResolveTargetId(e.target.value)}
                  placeholder="Existing DA / invoice UUID"
                  className="rounded-md border px-2 py-2 text-sm font-mono"
                  style={{
                    background: "#ffffff",
                    borderColor: "#d1d5db",
                    color: "#111827",
                  }}
                />
              </div>
            )}

            <div className="flex flex-col gap-1">
              <label
                className="text-xs font-medium"
                style={{ color: "#374151" }}
              >
                Notes (optional)
              </label>
              <textarea
                value={resolveNotes}
                onChange={(e) => setResolveNotes(e.target.value)}
                rows={3}
                className="rounded-md border px-2 py-2 text-sm"
                style={{
                  background: "#ffffff",
                  borderColor: "#d1d5db",
                  color: "#111827",
                }}
              />
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
