"use client";

import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import {
  FileText,
  Upload,
  Search,
  Grid,
  List,
  Download,
  FolderOpen,
} from "lucide-react";
import Link from "next/link";

interface DocFile {
  id: string;
  file_name: string;
  file_type: string;
  file_size: number;
  mime_type: string;
  tags: string[];
  uploaded_by: string;
  module: string | null;
  entity_type: string | null;
  entity_id: string | null;
  created_at: string;
}

const FILE_COLORS: Record<string, string> = {
  pdf: "var(--error)",
  xlsx: "var(--success)",
  xls: "var(--success)",
  csv: "var(--success)",
  docx: "var(--info)",
  doc: "var(--info)",
  png: "var(--warning)",
  jpg: "var(--warning)",
  jpeg: "var(--warning)",
};

function formatSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export default function DocumentListPage() {
  const [files, setFiles] = useState<DocFile[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [tagFilter, setTagFilter] = useState("");
  const [view, setView] = useState<"list" | "grid">("list");

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams();
    if (search) params.set("search", search);
    if (tagFilter) params.set("tag", tagFilter);

    api
      .get(`/api/documents?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) setFiles(unwrapList<DocFile>(await resp.json()));
      })
      .finally(() => setLoading(false));
  }, [search, tagFilter]);

  const allTags = Array.from(new Set(files.flatMap((f) => f.tags)));

  const inputStyle: React.CSSProperties = {
    background: "var(--bg-input)",
    borderColor: "var(--border-primary)",
    color: "var(--text-primary)",
  };

  const columns: Column[] = [
    {
      key: "file_name",
      label: "File",
      sortable: true,
      render: (row: DocFile) => (
        <div className="flex items-center gap-2">
          <span
            className="text-[10px] font-bold uppercase px-1.5 py-0.5 rounded"
            style={{
              color: FILE_COLORS[row.file_type] || "var(--text-muted)",
              background: "var(--bg-elevated)",
            }}
          >
            {row.file_type}
          </span>
          <span className="font-medium" style={{ color: "var(--text-primary)" }}>
            {row.file_name}
          </span>
        </div>
      ),
    },
    {
      key: "file_size",
      label: "Size",
      sortable: true,
      render: (row: DocFile) => (
        <span className="text-xs" style={{ color: "var(--text-muted)" }}>
          {formatSize(row.file_size)}
        </span>
      ),
    },
    {
      key: "tags",
      label: "Tags",
      render: (row: DocFile) => (
        <div className="flex flex-wrap gap-1">
          {row.tags.map((tag) => (
            <Badge key={tag} variant="outline">{tag}</Badge>
          ))}
        </div>
      ),
    },
    {
      key: "module",
      label: "Module",
      render: (row: DocFile) =>
        row.module ? <Badge variant="info">{row.module}</Badge> : null,
    },
    {
      key: "uploaded_by",
      label: "Uploaded By",
    },
    {
      key: "created_at",
      label: "Date",
      sortable: true,
      render: (row: DocFile) => (
        <span className="text-xs" style={{ color: "var(--text-muted)" }}>
          {new Date(row.created_at).toLocaleDateString()}
        </span>
      ),
    },
    {
      key: "actions",
      label: "",
      render: (row: DocFile) => (
        <a
          href={`${process.env.NEXT_PUBLIC_API_URL || ""}/api/documents/${row.id}/download`}
          className="inline-flex items-center gap-1 text-xs font-medium transition-colors duration-150"
          style={{ color: "var(--accent)" }}
        >
          <Download size={12} />
          Download
        </a>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Documents"
        subtitle="Browse and manage uploaded files"
        breadcrumbs={[{ label: "Documents" }]}
        actions={
          <div className="flex items-center gap-2">
            <div
              className="flex rounded-lg border overflow-hidden"
              style={{ borderColor: "var(--border-primary)" }}
            >
              <button
                onClick={() => setView("list")}
                className="p-1.5 transition-colors duration-150"
                style={{
                  background: view === "list" ? "var(--accent)" : "transparent",
                  color: view === "list" ? "#ffffff" : "var(--text-muted)",
                }}
              >
                <List size={14} />
              </button>
              <button
                onClick={() => setView("grid")}
                className="p-1.5 transition-colors duration-150"
                style={{
                  background: view === "grid" ? "var(--accent)" : "transparent",
                  color: view === "grid" ? "#ffffff" : "var(--text-muted)",
                }}
              >
                <Grid size={14} />
              </button>
            </div>
            <Link
              href="/documents/upload"
              className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium"
              style={{ background: "var(--accent)", color: "#ffffff" }}
            >
              <Upload size={16} />
              Upload
            </Link>
          </div>
        }
      />

      {/* Filters */}
      <Card className="mb-4">
        <CardContent className="p-4">
          <div className="flex items-center gap-3">
            <Search size={14} style={{ color: "var(--text-muted)" }} />
            <input
              type="text"
              placeholder="Search by file name..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="flex-1 rounded-lg border px-3 py-1.5 text-sm outline-none"
              style={inputStyle}
            />
            <select
              value={tagFilter}
              onChange={(e) => setTagFilter(e.target.value)}
              className="rounded-lg border px-3 py-1.5 text-sm outline-none"
              style={inputStyle}
            >
              <option value="">All Tags</option>
              {allTags.map((tag) => (
                <option key={tag} value={tag}>{tag}</option>
              ))}
            </select>
          </div>
        </CardContent>
      </Card>

      {/* List View */}
      {view === "list" && (
        <DataTable
          columns={columns}
          data={files}
          loading={loading}
          emptyMessage="No documents found"
          emptyIcon={FileText}
        />
      )}

      {/* Grid View */}
      {view === "grid" && !loading && (
        files.length === 0 ? (
          <Card>
            <CardContent className="p-0">
              <EmptyState icon={FolderOpen} title="No documents found" />
            </CardContent>
          </Card>
        ) : (
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
            {files.map((f) => (
              <Card key={f.id} className="hover:scale-[1.02] transition-transform duration-150">
                <CardContent className="p-4">
                  <div className="flex items-center justify-center h-16 mb-3">
                    <span
                      className="text-2xl font-bold uppercase"
                      style={{ color: FILE_COLORS[f.file_type] || "var(--text-faint)" }}
                    >
                      {f.file_type}
                    </span>
                  </div>
                  <p className="text-sm font-medium truncate" style={{ color: "var(--text-primary)" }}>
                    {f.file_name}
                  </p>
                  <p className="text-xs mt-1" style={{ color: "var(--text-faint)" }}>
                    {formatSize(f.file_size)}
                  </p>
                  <div className="flex flex-wrap gap-1 mt-2">
                    {f.tags.map((tag) => (
                      <Badge key={tag} variant="outline">{tag}</Badge>
                    ))}
                  </div>
                  <div
                    className="mt-3 pt-2 border-t"
                    style={{ borderColor: "var(--border-subtle)" }}
                  >
                    <a
                      href={`${process.env.NEXT_PUBLIC_API_URL || ""}/api/documents/${f.id}/download`}
                      className="text-xs font-medium"
                      style={{ color: "var(--accent)" }}
                    >
                      Download
                    </a>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        )
      )}
    </div>
  );
}
