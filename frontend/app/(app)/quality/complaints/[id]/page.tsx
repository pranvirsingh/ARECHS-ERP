"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { showToast } from "@/components/ui/toast";
import { XCircle, Send } from "lucide-react";

interface Comment {
  id: string;
  author_name: string;
  body: string;
  created_at: string;
}

interface Complaint {
  id: string;
  complaint_number: string;
  customer_name: string;
  product_name: string;
  batch_number: string | null;
  complaint_type: string | null;
  department: string | null;
  severity: string | null;
  complaint_description: string;
  root_cause: string | null;
  corrective_action: string | null;
  preventive_action: string | null;
  is_closed: boolean;
  closed_at: string | null;
  closed_by: string | null;
  comments?: Comment[];
  created_at: string;
}

const SEVERITY_MAP: Record<string, "default" | "success" | "warning" | "error" | "info"> = {
  low: "success", medium: "warning", high: "error", critical: "error",
};

export default function ComplaintDetailPage() {
  const params = useParams();
  const id = params.id as string;
  const [complaint, setComplaint] = useState<Complaint | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [closing, setClosing] = useState(false);
  const [commentText, setCommentText] = useState("");
  const [submittingComment, setSubmittingComment] = useState(false);

  function loadComplaint() {
    api.get(`/api/quality/complaints/${id}`)
      .then(async (resp) => { if (resp.ok) setComplaint(await resp.json()); else setError("Failed to load complaint"); })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }

  useEffect(() => { loadComplaint(); }, [id]);

  async function handleClose() {
    setClosing(true);
    try {
      const resp = await api.post(`/api/quality/complaints/${id}/close`, {});
      if (resp.ok) { setComplaint(await resp.json()); showToast("Complaint closed", "success"); }
      else { const err = await resp.json().catch(() => null); setError(err?.detail || "Failed to close complaint"); }
    } catch { setError("Connection error"); }
    finally { setClosing(false); }
  }

  async function handleAddComment(e: React.FormEvent) {
    e.preventDefault();
    if (!commentText.trim()) return;
    setSubmittingComment(true);
    try {
      const resp = await api.post(`/api/quality/complaints/${id}/comments`, { body: commentText });
      if (resp.ok) { setCommentText(""); loadComplaint(); showToast("Comment added", "success"); }
      else { const err = await resp.json().catch(() => null); setError(err?.detail || "Failed to add comment"); }
    } catch { setError("Connection error"); }
    finally { setSubmittingComment(false); }
  }

  if (loading) return <div><PageHeader title="Loading..." breadcrumbs={[{ label: "Quality", href: "/quality" }, { label: "Complaints", href: "/quality/complaints" }, { label: "..." }]} /></div>;
  if (error && !complaint) return <div><PageHeader title="Error" breadcrumbs={[{ label: "Quality", href: "/quality" }, { label: "Complaints", href: "/quality/complaints" }]} /><p style={{ color: "var(--error)" }}>{error}</p></div>;
  if (!complaint) return null;

  const detailFields: [string, string | React.ReactNode][] = [
    ["Customer", complaint.customer_name],
    ["Product", complaint.product_name],
    ["Batch", complaint.batch_number || "N/A"],
    ["Type", complaint.complaint_type || "N/A"],
    ["Department", complaint.department || "N/A"],
    ["Severity", complaint.severity ? <Badge key="sev" variant={SEVERITY_MAP[complaint.severity] || "default"}>{complaint.severity}</Badge> : "N/A"],
    ["Status", <Badge key="st" variant={complaint.is_closed ? "default" : "warning"}>{complaint.is_closed ? "Closed" : "Open"}</Badge>],
    ...(complaint.closed_at ? [["Closed At", new Date(complaint.closed_at).toLocaleDateString()] as [string, string]] : []),
    ["Filed On", new Date(complaint.created_at).toLocaleDateString()],
  ];

  return (
    <div>
      <PageHeader
        title={`Complaint: ${complaint.complaint_number}`}
        breadcrumbs={[{ label: "Quality", href: "/quality" }, { label: "Complaints", href: "/quality/complaints" }, { label: complaint.complaint_number }]}
        actions={
          !complaint.is_closed ? (
            <button onClick={handleClose} disabled={closing}
              className="inline-flex items-center gap-1 px-3 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
              style={{ background: "var(--error)", color: "#ffffff" }}>
              <XCircle size={16} /> {closing ? "Closing..." : "Close Complaint"}
            </button>
          ) : undefined
        }
      />

      {error && <p className="mb-4 text-sm" style={{ color: "var(--error)" }}>{error}</p>}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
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
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Description & Actions</CardTitle></CardHeader>
          <CardContent className="space-y-4">
            <div>
              <h3 className="text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Description</h3>
              <p className="text-sm" style={{ color: "var(--text-primary)" }}>{complaint.complaint_description}</p>
            </div>
            {complaint.root_cause && (
              <div>
                <h3 className="text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Root Cause</h3>
                <p className="text-sm" style={{ color: "var(--text-primary)" }}>{complaint.root_cause}</p>
              </div>
            )}
            {complaint.corrective_action && (
              <div>
                <h3 className="text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Corrective Action</h3>
                <p className="text-sm" style={{ color: "var(--text-primary)" }}>{complaint.corrective_action}</p>
              </div>
            )}
            {complaint.preventive_action && (
              <div>
                <h3 className="text-xs font-medium mb-1" style={{ color: "var(--text-muted)" }}>Preventive Action</h3>
                <p className="text-sm" style={{ color: "var(--text-primary)" }}>{complaint.preventive_action}</p>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader><CardTitle>Comments</CardTitle></CardHeader>
        <CardContent>
          <div className="space-y-4 mb-4">
            {(complaint.comments || []).length === 0 ? (
              <p className="text-sm py-4 text-center" style={{ color: "var(--text-muted)" }}>No comments yet</p>
            ) : (
              (complaint.comments || []).map((c) => (
                <div key={c.id} className="p-3 rounded-lg" style={{ background: "var(--bg-elevated)" }}>
                  <div className="flex items-center gap-2 mb-1">
                    <span className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>{c.author_name}</span>
                    <span className="text-xs" style={{ color: "var(--text-muted)" }}>{new Date(c.created_at).toLocaleString()}</span>
                  </div>
                  <p className="text-sm" style={{ color: "var(--text-secondary)" }}>{c.body}</p>
                </div>
              ))
            )}
          </div>

          {!complaint.is_closed && (
            <form onSubmit={handleAddComment} className="flex gap-2">
              <input
                type="text"
                value={commentText}
                onChange={(e) => setCommentText(e.target.value)}
                placeholder="Add a comment..."
                className="flex-1 px-3 py-2 rounded-lg text-sm outline-none"
                style={{ background: "var(--bg-primary)", border: "1px solid var(--border-primary)", color: "var(--text-primary)" }}
              />
              <button type="submit" disabled={submittingComment || !commentText.trim()}
                className="inline-flex items-center gap-1 px-3 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
                style={{ background: "var(--accent)", color: "#ffffff" }}>
                <Send size={14} /> Send
              </button>
            </form>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
