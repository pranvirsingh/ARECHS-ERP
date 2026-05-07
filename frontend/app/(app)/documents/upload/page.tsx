"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { showToast } from "@/components/ui/toast";
import { Upload, FileText, Loader2, X } from "lucide-react";

const MODULE_OPTIONS = [
  { value: "", label: "None (general)" },
  { value: "hr", label: "HR" },
  { value: "finance", label: "Finance" },
  { value: "sales", label: "Sales" },
  { value: "procurement", label: "Procurement" },
  { value: "production", label: "Production" },
  { value: "quality", label: "Quality" },
  { value: "inventory", label: "Inventory" },
  { value: "operations", label: "Operations" },
];

export default function DocumentUploadPage() {
  const router = useRouter();
  const [file, setFile] = useState<File | null>(null);
  const [tags, setTags] = useState("");
  const [module, setModule] = useState("");
  const [entityType, setEntityType] = useState("");
  const [entityId, setEntityId] = useState("");
  const [description, setDescription] = useState("");
  const [uploading, setUploading] = useState(false);
  const [dragOver, setDragOver] = useState(false);

  const handleUpload = async () => {
    if (!file) {
      showToast("Please select a file", "warning");
      return;
    }
    setUploading(true);

    try {
      const formData = new FormData();
      formData.append("file", file);
      if (tags.trim()) formData.append("tags", tags.trim());
      if (module) formData.append("module", module);
      if (entityType) formData.append("entity_type", entityType);
      if (entityId) formData.append("entity_id", entityId);
      if (description) formData.append("description", description);

      const token = localStorage.getItem("arechs_access_token");
      const resp = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL || ""}/api/documents/upload`,
        {
          method: "POST",
          headers: token ? { Authorization: `Bearer ${token}` } : {},
          body: formData,
        }
      );

      if (resp.ok) {
        showToast("Document uploaded successfully", "success");
        router.push("/documents");
      } else {
        const err = await resp.json().catch(() => null);
        showToast(err?.detail || "Upload failed", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setUploading(false);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    const dropped = e.dataTransfer.files?.[0];
    if (dropped) setFile(dropped);
  };

  const inputStyle: React.CSSProperties = {
    background: "var(--bg-input)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  return (
    <div>
      <PageHeader
        title="Upload Document"
        subtitle="Upload a file to the document management system"
        breadcrumbs={[
          { label: "Documents", href: "/documents" },
          { label: "Upload" },
        ]}
      />

      <Card>
        <CardContent className="p-6 space-y-6">
          {/* Drop Zone */}
          <div
            className="border-2 border-dashed rounded-lg p-8 text-center transition-colors duration-150 cursor-pointer"
            style={{
              borderColor: dragOver ? "var(--accent)" : "var(--border-primary)",
              background: dragOver ? "var(--accent-muted)" : "transparent",
            }}
            onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
            onDragLeave={() => setDragOver(false)}
            onDrop={handleDrop}
            onClick={() => document.getElementById("file-input")?.click()}
          >
            <input
              id="file-input"
              type="file"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="hidden"
            />
            {file ? (
              <div className="flex items-center justify-center gap-3">
                <FileText size={24} style={{ color: "var(--accent)" }} />
                <div className="text-left">
                  <p className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
                    {file.name}
                  </p>
                  <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                    {(file.size / 1024).toFixed(1)} KB
                  </p>
                </div>
                <button
                  onClick={(e) => { e.stopPropagation(); setFile(null); }}
                  className="p-1"
                  style={{ color: "var(--text-muted)" }}
                >
                  <X size={14} />
                </button>
              </div>
            ) : (
              <div>
                <Upload size={32} className="mx-auto mb-2" style={{ color: "var(--text-faint)" }} />
                <p className="text-sm" style={{ color: "var(--text-muted)" }}>
                  Drag and drop a file here, or click to browse
                </p>
              </div>
            )}
          </div>

          {/* Metadata */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
                Tags (comma separated)
              </label>
              <input
                type="text"
                value={tags}
                onChange={(e) => setTags(e.target.value)}
                placeholder="e.g. invoice, 2026, rmcpl"
                className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                style={inputStyle}
              />
            </div>
            <div>
              <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
                Module
              </label>
              <select
                value={module}
                onChange={(e) => setModule(e.target.value)}
                className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                style={inputStyle}
              >
                {MODULE_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>{o.label}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
                Entity Type (optional)
              </label>
              <input
                type="text"
                value={entityType}
                onChange={(e) => setEntityType(e.target.value)}
                placeholder="e.g. sales_order, hr_employee"
                className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                style={inputStyle}
              />
            </div>
            <div>
              <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
                Entity ID (optional)
              </label>
              <input
                type="text"
                value={entityId}
                onChange={(e) => setEntityId(e.target.value)}
                placeholder="UUID of related entity"
                className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
                style={inputStyle}
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
              Description (optional)
            </label>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows={3}
              className="w-full rounded-lg border px-3 py-2 text-sm outline-none resize-none"
              style={inputStyle}
            />
          </div>
        </CardContent>
      </Card>

      <div className="flex items-center gap-3 mt-4">
        <button
          onClick={handleUpload}
          disabled={uploading || !file}
          className="inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-50"
          style={{ background: "var(--accent)", color: "#ffffff" }}
        >
          {uploading ? <Loader2 size={14} className="animate-spin" /> : <Upload size={14} />}
          {uploading ? "Uploading..." : "Upload Document"}
        </button>
        <button
          onClick={() => router.push("/documents")}
          className="rounded-lg border px-4 py-2 text-sm font-medium"
          style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
        >
          Cancel
        </button>
      </div>
    </div>
  );
}
