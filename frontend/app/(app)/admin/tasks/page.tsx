"use client";

import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";

interface Task {
  id: string;
  title: string;
  description: string | null;
  assigned_to: string | null;
  priority: string;
  status: string;
  due_date: string | null;
  checklist_total: number;
  checklist_done: number;
  time_logged_minutes: number;
  created_at: string;
}

const PRIORITY_COLORS: Record<string, string> = {
  low: "bg-gray-100 text-gray-700",
  medium: "bg-blue-100 text-blue-700",
  high: "bg-orange-100 text-orange-700",
  urgent: "bg-red-100 text-red-700",
};

const STATUS_COLORS: Record<string, string> = {
  todo: "bg-gray-100 text-gray-700",
  in_progress: "bg-blue-100 text-blue-700",
  review: "bg-purple-100 text-purple-700",
  done: "bg-green-100 text-green-700",
  blocked: "bg-red-100 text-red-700",
};

const VIEWS = ["table", "kanban"] as const;
type ViewType = typeof VIEWS[number];

const STATUS_ORDER = ["todo", "in_progress", "review", "done", "blocked"];

export default function TaskListPage() {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [view, setView] = useState<ViewType>("table");
  const [statusFilter, setStatusFilter] = useState("");

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams();
    if (statusFilter) params.set("status", statusFilter);

    api
      .get(`/api/admin/tasks?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) setTasks(unwrapList<Task>(await resp.json()));
        else setError("Failed to load tasks");
      })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, [statusFilter]);

  const formatDuration = (mins: number) => {
    if (mins < 60) return `${mins}m`;
    return `${Math.floor(mins / 60)}h ${mins % 60}m`;
  };

  return (
    <div>
      <div className="flex justify-between items-center mb-4">
        <h1 className="text-2xl font-bold text-gray-900">Tasks</h1>
        <div className="flex gap-2">
          <div className="flex border border-gray-300 rounded-lg overflow-hidden">
            {VIEWS.map((v) => (
              <button
                key={v}
                onClick={() => setView(v)}
                className={`px-3 py-1.5 text-xs font-medium ${view === v ? "bg-teal-600 text-white" : "bg-white text-gray-600 hover:bg-gray-50"}`}
              >
                {v === "table" ? "Table" : "Kanban"}
              </button>
            ))}
          </div>
          <a
            href="/admin/tasks/new"
            className="px-4 py-2 bg-teal-600 text-white text-sm font-medium rounded-lg hover:bg-teal-700 transition-colors"
          >
            New Task
          </a>
        </div>
      </div>

      {loading && <p className="text-gray-500">Loading tasks...</p>}
      {error && <p className="text-red-600">{error}</p>}

      {!loading && !error && view === "table" && (
        <div className="bg-white rounded-lg shadow-sm border border-gray-100 overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 border-b border-gray-200">
              <tr>
                <th className="text-left px-4 py-3 font-medium text-gray-600">Title</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600">Assigned To</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600">Priority</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600">Status</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600">Due</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600">Checklist</th>
                <th className="text-left px-4 py-3 font-medium text-gray-600">Time</th>
              </tr>
            </thead>
            <tbody>
              {tasks.length === 0 && (
                <tr><td colSpan={7} className="px-4 py-8 text-center text-gray-400">No tasks found</td></tr>
              )}
              {tasks.map((t) => (
                <tr key={t.id} className="border-t border-gray-100 hover:bg-gray-50">
                  <td className="px-4 py-3">
                    <a href={`/admin/tasks/${t.id}`} className="text-teal-700 hover:underline font-medium">{t.title}</a>
                  </td>
                  <td className="px-4 py-3 text-gray-600">{t.assigned_to || "-"}</td>
                  <td className="px-4 py-3">
                    <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium ${PRIORITY_COLORS[t.priority] || "bg-gray-100 text-gray-700"}`}>
                      {t.priority}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium ${STATUS_COLORS[t.status] || "bg-gray-100 text-gray-700"}`}>
                      {t.status.replace(/_/g, " ")}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-gray-600 text-xs">
                    {t.due_date ? new Date(t.due_date).toLocaleDateString() : "-"}
                  </td>
                  <td className="px-4 py-3 text-gray-600 text-xs">
                    {t.checklist_total > 0 ? `${t.checklist_done}/${t.checklist_total}` : "-"}
                  </td>
                  <td className="px-4 py-3 text-gray-600 text-xs">
                    {t.time_logged_minutes > 0 ? formatDuration(t.time_logged_minutes) : "-"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {!loading && !error && view === "kanban" && (
        <div className="flex gap-4 overflow-x-auto pb-4">
          {STATUS_ORDER.map((status) => {
            const col = tasks.filter((t) => t.status === status);
            return (
              <div key={status} className="min-w-[280px] flex-shrink-0">
                <div className="flex items-center gap-2 mb-3">
                  <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium ${STATUS_COLORS[status] || "bg-gray-100 text-gray-700"}`}>
                    {status.replace(/_/g, " ")}
                  </span>
                  <span className="text-xs text-gray-400">{col.length}</span>
                </div>
                <div className="space-y-2">
                  {col.map((t) => (
                    <a key={t.id} href={`/admin/tasks/${t.id}`} className="block bg-white rounded-lg shadow-sm border border-gray-100 p-3 hover:border-teal-300 transition-colors">
                      <p className="font-medium text-gray-900 text-sm">{t.title}</p>
                      <div className="flex items-center gap-2 mt-2">
                        <span className={`inline-flex items-center px-1.5 py-0.5 rounded text-xs ${PRIORITY_COLORS[t.priority]}`}>
                          {t.priority}
                        </span>
                        {t.assigned_to && <span className="text-xs text-gray-500">{t.assigned_to}</span>}
                      </div>
                      {t.due_date && (
                        <p className="text-xs text-gray-400 mt-1">Due {new Date(t.due_date).toLocaleDateString()}</p>
                      )}
                    </a>
                  ))}
                  {col.length === 0 && <p className="text-xs text-gray-300 text-center py-4">Empty</p>}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
