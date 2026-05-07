"use client";

import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Modal } from "@/components/ui/modal";
import { showToast } from "@/components/ui/toast";
import { FolderOpen, Plus, Loader2, Edit, Trash2 } from "lucide-react";

interface DocCategory {
  id: string;
  name: string;
  description: string | null;
  parent_id: string | null;
  parent_name: string | null;
  document_count: number;
  is_active: boolean;
  created_at: string;
}

export default function DocumentCategoriesPage() {
  const [categories, setCategories] = useState<DocCategory[]>([]);
  const [loading, setLoading] = useState(true);
  const [showModal, setShowModal] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editId, setEditId] = useState<string | null>(null);

  const [form, setForm] = useState({
    name: "",
    description: "",
    parent_id: "",
  });

  const loadCategories = () => {
    setLoading(true);
    api
      .get("/api/documents/categories")
      .then(async (resp) => {
        if (resp.ok) setCategories(unwrapList<DocCategory>(await resp.json()));
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadCategories();
  }, []);

  const openCreate = () => {
    setEditId(null);
    setForm({ name: "", description: "", parent_id: "" });
    setShowModal(true);
  };

  const openEdit = (cat: DocCategory) => {
    setEditId(cat.id);
    setForm({
      name: cat.name,
      description: cat.description || "",
      parent_id: cat.parent_id || "",
    });
    setShowModal(true);
  };

  const handleSave = async () => {
    if (!form.name.trim()) {
      showToast("Name is required", "warning");
      return;
    }
    setSaving(true);
    try {
      const payload = {
        name: form.name,
        description: form.description || null,
        parent_id: form.parent_id || null,
      };
      const resp = editId
        ? await api.put(`/api/documents/categories/${editId}`, payload)
        : await api.post("/api/documents/categories", payload);

      if (resp.ok) {
        showToast(editId ? "Category updated" : "Category created", "success");
        setShowModal(false);
        loadCategories();
      } else {
        showToast("Failed to save category", "error");
      }
    } catch {
      showToast("Connection error", "error");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id: string) => {
    const resp = await api.delete(`/api/documents/categories/${id}`);
    if (resp.ok) {
      showToast("Category deleted", "success");
      loadCategories();
    } else {
      showToast("Failed to delete category", "error");
    }
  };

  const columns: Column[] = [
    {
      key: "name",
      label: "Category",
      sortable: true,
      render: (row: DocCategory) => (
        <div className="flex items-center gap-2">
          <FolderOpen size={14} style={{ color: "var(--accent)" }} />
          <span className="font-medium" style={{ color: "var(--text-primary)" }}>
            {row.name}
          </span>
        </div>
      ),
    },
    {
      key: "description",
      label: "Description",
      render: (row: DocCategory) => (
        <span style={{ color: "var(--text-muted)" }}>
          {row.description || "-"}
        </span>
      ),
    },
    {
      key: "parent_name",
      label: "Parent",
      render: (row: DocCategory) =>
        row.parent_name ? <Badge variant="outline">{row.parent_name}</Badge> : null,
    },
    {
      key: "document_count",
      label: "Documents",
      sortable: true,
      render: (row: DocCategory) => (
        <span style={{ color: "var(--text-secondary)" }}>{row.document_count}</span>
      ),
    },
    {
      key: "is_active",
      label: "Status",
      render: (row: DocCategory) => (
        <Badge variant={row.is_active ? "success" : "default"}>
          {row.is_active ? "Active" : "Inactive"}
        </Badge>
      ),
    },
    {
      key: "actions",
      label: "",
      render: (row: DocCategory) => (
        <div className="flex items-center gap-2">
          <button
            onClick={(e) => { e.stopPropagation(); openEdit(row); }}
            className="p-1 rounded transition-colors duration-150"
            style={{ color: "var(--text-muted)" }}
          >
            <Edit size={14} />
          </button>
          <button
            onClick={(e) => { e.stopPropagation(); handleDelete(row.id); }}
            className="p-1 rounded transition-colors duration-150"
            style={{ color: "var(--text-muted)" }}
            onMouseEnter={(e) => (e.currentTarget.style.color = "var(--error)")}
            onMouseLeave={(e) => (e.currentTarget.style.color = "var(--text-muted)")}
          >
            <Trash2 size={14} />
          </button>
        </div>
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
        title="Document Categories"
        subtitle="Organize documents into categories"
        breadcrumbs={[
          { label: "Documents", href: "/documents" },
          { label: "Categories" },
        ]}
        actions={
          <button
            onClick={openCreate}
            className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium"
            style={{ background: "var(--accent)", color: "#ffffff" }}
          >
            <Plus size={16} />
            Add Category
          </button>
        }
      />

      <DataTable
        columns={columns}
        data={categories}
        loading={loading}
        emptyMessage="No categories defined"
        emptyIcon={FolderOpen}
      />

      <Modal
        open={showModal}
        onClose={() => setShowModal(false)}
        title={editId ? "Edit Category" : "Create Category"}
      >
        <div className="space-y-4">
          <div>
            <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
              Name
            </label>
            <input
              type="text"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
              style={inputStyle}
            />
          </div>
          <div>
            <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
              Description
            </label>
            <input
              type="text"
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
              style={inputStyle}
            />
          </div>
          <div>
            <label className="block text-xs font-medium uppercase tracking-wider mb-1.5" style={{ color: "var(--text-muted)" }}>
              Parent Category
            </label>
            <select
              value={form.parent_id}
              onChange={(e) => setForm({ ...form, parent_id: e.target.value })}
              className="w-full rounded-lg border px-3 py-2 text-sm outline-none"
              style={inputStyle}
            >
              <option value="">None (root)</option>
              {categories
                .filter((c) => c.id !== editId)
                .map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
            </select>
          </div>
        </div>
        <div className="flex justify-end gap-2 mt-4">
          <button
            onClick={() => setShowModal(false)}
            className="rounded-lg border px-3 py-1.5 text-sm"
            style={{ borderColor: "var(--border-primary)", color: "var(--text-secondary)" }}
          >
            Cancel
          </button>
          <button
            onClick={handleSave}
            disabled={saving}
            className="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium disabled:opacity-50"
            style={{ background: "var(--accent)", color: "#ffffff" }}
          >
            {saving && <Loader2 size={14} className="animate-spin" />}
            {saving ? "Saving..." : editId ? "Update" : "Create"}
          </button>
        </div>
      </Modal>
    </div>
  );
}
