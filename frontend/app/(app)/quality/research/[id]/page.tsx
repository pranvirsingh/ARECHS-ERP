"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { showToast } from "@/components/ui/toast";
import {
  CheckCircle,
  PauseCircle,
  PlayCircle,
  XCircle,
  FlaskConical,
  Send,
} from "lucide-react";

interface RdComment {
  id: string;
  comment_type: string;
  content: string;
  created_by: string | null;
  created_at: string;
}

interface RdProject {
  id: string;
  project_name: string;
  product: string | null;
  priority_level: string;
  status: string;
  duration_days: number | null;
  start_date: string | null;
  completion_date: string | null;
  actual_completion_date: string | null;
  consultant: string | null;
  close_reason: string | null;
  comments: RdComment[];
  created_at: string;
}

const STATUS_MAP: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  active: "info",
  completed: "success",
  on_hold: "warning",
  cancelled: "error",
};

const PRIORITY_MAP: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  low: "default",
  medium: "info",
  high: "warning",
  critical: "error",
};

export default function RdProjectDetailPage() {
  const params = useParams();
  const router = useRouter();
  const id = params.id as string;
  const [project, setProject] = useState<RdProject | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionLoading, setActionLoading] = useState(false);

  // Comment form
  const [commentText, setCommentText] = useState("");
  const [commentSaving, setCommentSaving] = useState(false);

  // Close project form
  const [showCloseForm, setShowCloseForm] = useState(false);
  const [closeReason, setCloseReason] = useState("");

  function loadProject() {
    setLoading(true);
    api.get(`/api/quality/research/projects/${id}`)
      .then(async (resp) => {
        if (resp.ok) {
          setProject(await resp.json());
        } else {
          setError("Failed to load project");
        }
      })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }

  useEffect(() => { loadProject(); }, [id]);

  async function handleStatusChange(newStatus: string) {
    setActionLoading(true);
    setError("");
    try {
      const resp = await api.put(`/api/quality/research/projects/${id}`, { status: newStatus });
      if (resp.ok) {
        setProject(await resp.json());
        showToast(`Project status updated to ${newStatus.replace(/_/g, " ")}`, "success");
      } else {
        const err = await resp.json().catch(() => null);
        setError(err?.detail || "Failed to update status");
      }
    } catch {
      setError("Connection error");
    } finally {
      setActionLoading(false);
    }
  }

  async function handleCloseProject() {
    setActionLoading(true);
    setError("");
    try {
      const closeParams = new URLSearchParams();
      if (closeReason) closeParams.set("close_reason", closeReason);
      const resp = await api.post(`/api/quality/research/projects/${id}/close?${closeParams.toString()}`, {});
      if (resp.ok) {
        setProject(await resp.json());
        setShowCloseForm(false);
        setCloseReason("");
        showToast("Project closed successfully", "success");
      } else {
        const err = await resp.json().catch(() => null);
        setError(err?.detail || "Failed to close project");
      }
    } catch {
      setError("Connection error");
    } finally {
      setActionLoading(false);
    }
  }

  async function handleAddComment() {
    if (!commentText.trim()) return;
    setCommentSaving(true);
    setError("");
    try {
      const resp = await api.post(`/api/quality/research/projects/${id}/comments`, {
        comment_type: "comment",
        content: commentText,
      });
      if (resp.ok) {
        setCommentText("");
        showToast("Comment added", "success");
        loadProject();
      } else {
        const err = await resp.json().catch(() => null);
        setError(err?.detail || "Failed to add comment");
      }
    } catch {
      setError("Connection error");
    } finally {
      setCommentSaving(false);
    }
  }

  if (loading) {
    return (
      <div>
        <PageHeader
          title="Loading..."
          breadcrumbs={[
            { label: "Quality", href: "/quality" },
            { label: "R&D Projects", href: "/quality/research" },
            { label: "..." },
          ]}
        />
      </div>
    );
  }

  if (error && !project) {
    return (
      <div>
        <PageHeader
          title="Error"
          breadcrumbs={[
            { label: "Quality", href: "/quality" },
            { label: "R&D Projects", href: "/quality/research" },
          ]}
        />
        <p style={{ color: "var(--error)" }}>{error}</p>
      </div>
    );
  }

  if (!project) return null;

  const detailFields: [string, string | React.ReactNode][] = [
    ["Product", project.product || "N/A"],
    [
      "Priority",
      <Badge key="priority" variant={PRIORITY_MAP[project.priority_level] || "default"}>
        {project.priority_level}
      </Badge>,
    ],
    [
      "Status",
      <Badge key="status" variant={STATUS_MAP[project.status] || "default"}>
        {project.status?.replace(/_/g, " ")}
      </Badge>,
    ],
    ["Duration", project.duration_days != null ? `${project.duration_days} days` : "N/A"],
    ["Start Date", project.start_date ? new Date(project.start_date).toLocaleDateString() : "N/A"],
    ["Target Completion", project.completion_date ? new Date(project.completion_date).toLocaleDateString() : "N/A"],
    ...(project.actual_completion_date
      ? [["Actual Completion", new Date(project.actual_completion_date).toLocaleDateString()] as [string, string]]
      : []),
    ...(project.consultant ? [["Consultant", project.consultant] as [string, string]] : []),
  ];

  const inputStyle: React.CSSProperties = {
    background: "var(--bg-elevated)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  const inputCls = "w-full rounded-lg border px-3 py-2 text-sm outline-none transition-colors duration-150";

  return (
    <div>
      <PageHeader
        title={project.project_name}
        breadcrumbs={[
          { label: "Quality", href: "/quality" },
          { label: "R&D Projects", href: "/quality/research" },
          { label: project.project_name },
        ]}
        actions={
          <div className="flex items-center gap-2">
            {project.status === "active" && (
              <>
                <button
                  onClick={() => handleStatusChange("completed")}
                  disabled={actionLoading}
                  className="inline-flex items-center gap-1 px-3 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
                  style={{ background: "var(--success)", color: "#ffffff" }}
                >
                  <CheckCircle size={16} /> Complete
                </button>
                <button
                  onClick={() => handleStatusChange("on_hold")}
                  disabled={actionLoading}
                  className="inline-flex items-center gap-1 px-3 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
                  style={{ background: "var(--warning)", color: "#ffffff" }}
                >
                  <PauseCircle size={16} /> Put on Hold
                </button>
                <Link
                  href={`/production/batches/new?rd_project_id=${project.id}&product=${encodeURIComponent(project.product || "")}`}
                  className="inline-flex items-center gap-1 px-3 py-2 rounded-lg text-sm font-medium"
                  style={{ background: "var(--accent)", color: "#ffffff" }}
                >
                  <FlaskConical size={16} /> Create Trial Batch
                </Link>
              </>
            )}
            {project.status === "on_hold" && (
              <button
                onClick={() => handleStatusChange("active")}
                disabled={actionLoading}
                className="inline-flex items-center gap-1 px-3 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
                style={{ background: "var(--info)", color: "#ffffff" }}
              >
                <PlayCircle size={16} /> Resume
              </button>
            )}
          </div>
        }
      />

      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-6">
        <Card>
          <CardHeader><CardTitle>Details</CardTitle></CardHeader>
          <CardContent>
            <dl className="space-y-3 text-sm">
              {detailFields.map(([label, value]) => (
                <div key={label as string} className="flex justify-between items-center">
                  <dt style={{ color: "var(--text-muted)" }}>{label}</dt>
                  <dd className="font-medium" style={{ color: "var(--text-primary)" }}>{value}</dd>
                </div>
              ))}
            </dl>
            {project.close_reason && (
              <div className="mt-3 pt-3" style={{ borderTop: "1px solid var(--border-primary)" }}>
                <dt className="text-xs mb-1" style={{ color: "var(--text-muted)" }}>Close Reason</dt>
                <dd className="text-sm" style={{ color: "var(--text-secondary)" }}>{project.close_reason}</dd>
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Actions</CardTitle>
          </CardHeader>
          <CardContent>
            {project.status !== "completed" && project.status !== "cancelled" && (
              <div>
                {!showCloseForm ? (
                  <button
                    onClick={() => setShowCloseForm(true)}
                    className="inline-flex items-center gap-1 px-3 py-2 rounded-lg text-sm font-medium"
                    style={{ background: "var(--error)", color: "#ffffff" }}
                  >
                    <XCircle size={16} /> Close Project
                  </button>
                ) : (
                  <div className="space-y-3">
                    <label className="block text-sm font-medium" style={{ color: "var(--text-muted)" }}>
                      Close Reason
                    </label>
                    <textarea
                      value={closeReason}
                      onChange={(e) => setCloseReason(e.target.value)}
                      rows={3}
                      className={inputCls}
                      style={inputStyle}
                      placeholder="Enter reason for closing..."
                      onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                      onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
                    />
                    <div className="flex gap-2">
                      <button
                        onClick={handleCloseProject}
                        disabled={actionLoading}
                        className="inline-flex items-center gap-1 px-3 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
                        style={{ background: "var(--error)", color: "#ffffff" }}
                      >
                        Confirm Close
                      </button>
                      <button
                        onClick={() => { setShowCloseForm(false); setCloseReason(""); }}
                        className="px-3 py-2 rounded-lg text-sm border"
                        style={{
                          background: "var(--bg-elevated)",
                          borderColor: "var(--border-primary)",
                          color: "var(--text-secondary)",
                        }}
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}
            {(project.status === "completed" || project.status === "cancelled") && (
              <p className="text-sm" style={{ color: "var(--text-muted)" }}>
                This project is {project.status}. No further actions available.
              </p>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Comments section */}
      <Card>
        <CardHeader><CardTitle>Comments</CardTitle></CardHeader>
        <CardContent>
          {/* Add comment form */}
          <div className="mb-6">
            <div className="flex gap-3">
              <textarea
                value={commentText}
                onChange={(e) => setCommentText(e.target.value)}
                rows={2}
                className={inputCls}
                style={inputStyle}
                placeholder="Add a comment..."
                onFocus={(e) => (e.currentTarget.style.borderColor = "var(--accent)")}
                onBlur={(e) => (e.currentTarget.style.borderColor = "var(--border-primary)")}
              />
              <button
                onClick={handleAddComment}
                disabled={commentSaving || !commentText.trim()}
                className="self-end inline-flex items-center gap-1 px-3 py-2 rounded-lg text-sm font-medium text-white disabled:opacity-50 shrink-0"
                style={{ background: "var(--accent)" }}
              >
                <Send size={14} />
                {commentSaving ? "Posting..." : "Post"}
              </button>
            </div>
          </div>

          {/* Comments list */}
          {project.comments && project.comments.length > 0 ? (
            <div className="space-y-3">
              {project.comments.map((comment) => (
                <div
                  key={comment.id}
                  className="p-3 rounded-lg border"
                  style={{
                    background: "var(--bg-elevated)",
                    borderColor: "var(--border-subtle)",
                  }}
                >
                  <div className="flex justify-between items-center mb-1">
                    <Badge variant="default">{comment.comment_type}</Badge>
                    <span className="text-xs" style={{ color: "var(--text-muted)" }}>
                      {new Date(comment.created_at).toLocaleString()}
                    </span>
                  </div>
                  <p className="text-sm" style={{ color: "var(--text-primary)" }}>
                    {comment.content}
                  </p>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-sm" style={{ color: "var(--text-muted)" }}>
              No comments yet.
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
