"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { api, unwrapList } from "@/lib/api";

interface MasterRecord {
  id: string;
  name: string;
  code: string | null;
  description: string | null;
  is_active: boolean;
  created_at: string;
}

export default function DynamicMasterPage() {
  const params = useParams();
  const entity = params.entity as string;
  const label = entity.replace(/-/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

  const [items, setItems] = useState<MasterRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [showInactive, setShowInactive] = useState(false);

  const [editingId, setEditingId] = useState<string | null>(null);
  const [editName, setEditName] = useState("");
  const [editCode, setEditCode] = useState("");
  const [editDesc, setEditDesc] = useState("");

  const [newName, setNewName] = useState("");
  const [newCode, setNewCode] = useState("");
  const [showAdd, setShowAdd] = useState(false);

  const fetchItems = () => {
    setLoading(true);
    const params = new URLSearchParams();
    if (search) params.set("search", search);
    if (showInactive) params.set("include_inactive", "true");

    api
      .get(`/api/admin/masters/${entity}?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) setItems(unwrapList<MasterRecord>(await resp.json()));
        else setError("Failed to load data");
      })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    fetchItems();
  }, [entity, search, showInactive]);

  const handleAdd = async () => {
    if (!newName.trim()) return;
    try {
      const resp = await api.post(`/api/admin/masters/${entity}`, {
        name: newName,
        code: newCode || null,
      });
      if (resp.ok) {
        setNewName("");
        setNewCode("");
        setShowAdd(false);
        fetchItems();
      } else {
        const err = await resp.json().catch(() => null);
        setError(err?.detail || "Failed to add");
      }
    } catch {
      setError("Connection error");
    }
  };

  const handleSaveEdit = async (id: string) => {
    try {
      const resp = await api.put(`/api/admin/masters/${entity}/${id}`, {
        name: editName,
        code: editCode || null,
        description: editDesc || null,
      });
      if (resp.ok) {
        setEditingId(null);
        fetchItems();
      }
    } catch {
      setError("Failed to update");
    }
  };

  const handleToggleActive = async (id: string, isActive: boolean) => {
    try {
      const resp = await api.patch(`/api/admin/masters/${entity}/${id}`, { is_active: !isActive });
      if (resp.ok) fetchItems();
    } catch {
      setError("Failed to update");
    }
  };

  return (
    <div>
      <div className="flex justify-between items-center mb-4">
        <div>
          <a href="/admin/masters" className="text-sm text-teal-600 hover:underline">Masters</a>
          <span className="text-gray-400 mx-2">/</span>
          <h1 className="text-2xl font-bold text-gray-900 inline">{label}</h1>
        </div>
        <button
          onClick={() => setShowAdd(!showAdd)}
          className="px-4 py-2 bg-teal-600 text-white text-sm font-medium rounded-lg hover:bg-teal-700 transition-colors"
        >
          {showAdd ? "Cancel" : `Add ${label.replace(/s$/, "")}`}
        </button>
      </div>

      {showAdd && (
        <div className="bg-teal-50 border border-teal-200 rounded-lg p-4 mb-4 flex gap-3 items-end">
          <div className="flex-1">
            <label className="block text-xs font-medium text-gray-700 mb-1">Name</label>
            <input
              type="text"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>
          <div className="w-32">
            <label className="block text-xs font-medium text-gray-700 mb-1">Code</label>
            <input
              type="text"
              value={newCode}
              onChange={(e) => setNewCode(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>
          <button
            onClick={handleAdd}
            className="px-4 py-2 bg-teal-600 text-white text-sm font-medium rounded-lg hover:bg-teal-700"
          >
            Add
          </button>
        </div>
      )}

      <div className="flex gap-3 mb-4">
        <input
          type="text"
          placeholder="Search..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="flex-1 px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
        />
        <label className="flex items-center gap-2 text-sm text-gray-600">
          <input
            type="checkbox"
            checked={showInactive}
            onChange={(e) => setShowInactive(e.target.checked)}
            className="rounded border-gray-300 text-teal-600 focus:ring-teal-500"
          />
          Show inactive
        </label>
      </div>

      {error && <p className="text-red-600 mb-4">{error}</p>}
      {loading && <p className="text-gray-500">Loading...</p>}

      {!loading && (
        <div className="bg-white rounded-lg shadow-sm border border-gray-100 overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 border-b border-gray-200">
              <tr>
                <th className="text-left px-4 py-3 font-medium text-gray-600">Name</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600">Code</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600">Description</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600">Active</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600">Actions</th>
              </tr>
            </thead>
            <tbody>
              {items.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-gray-400">No records found</td>
                </tr>
              )}
              {items.map((item) => (
                <tr key={item.id} className={`border-t border-gray-100 hover:bg-gray-50 ${!item.is_active ? "opacity-50" : ""}`}>
                  {editingId === item.id ? (
                    <>
                      <td className="px-4 py-2">
                        <input type="text" value={editName} onChange={(e) => setEditName(e.target.value)} className="w-full px-2 py-1 border rounded text-sm" />
                      </td>
                      <td className="px-4 py-2">
                        <input type="text" value={editCode} onChange={(e) => setEditCode(e.target.value)} className="w-full px-2 py-1 border rounded text-sm" />
                      </td>
                      <td className="px-4 py-2">
                        <input type="text" value={editDesc} onChange={(e) => setEditDesc(e.target.value)} className="w-full px-2 py-1 border rounded text-sm" />
                      </td>
                      <td className="px-4 py-2" />
                      <td className="px-4 py-2 flex gap-2">
                        <button onClick={() => handleSaveEdit(item.id)} className="text-xs text-teal-600 hover:underline">Save</button>
                        <button onClick={() => setEditingId(null)} className="text-xs text-gray-500 hover:underline">Cancel</button>
                      </td>
                    </>
                  ) : (
                    <>
                      <td className="px-4 py-3 font-medium text-gray-900">{item.name}</td>
                      <td className="px-4 py-3 font-mono text-xs text-gray-500">{item.code || "-"}</td>
                      <td className="px-4 py-3 text-gray-600">{item.description || "-"}</td>
                      <td className="px-4 py-3">
                        <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium ${item.is_active ? "bg-green-100 text-green-700" : "bg-gray-100 text-gray-500"}`}>
                          {item.is_active ? "Active" : "Inactive"}
                        </span>
                      </td>
                      <td className="px-4 py-3 flex gap-2">
                        <button
                          onClick={() => { setEditingId(item.id); setEditName(item.name); setEditCode(item.code || ""); setEditDesc(item.description || ""); }}
                          className="text-xs text-teal-600 hover:underline"
                        >
                          Edit
                        </button>
                        <button
                          onClick={() => handleToggleActive(item.id, item.is_active)}
                          className="text-xs text-gray-500 hover:underline"
                        >
                          {item.is_active ? "Deactivate" : "Activate"}
                        </button>
                      </td>
                    </>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
