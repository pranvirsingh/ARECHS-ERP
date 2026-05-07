"use client";

import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";

interface Notice {
  id: string;
  title: string;
  body: string;
  category: string;
  is_pinned: boolean;
  posted_by: string;
  expires_at: string | null;
  created_at: string;
}

const CATEGORY_COLORS: Record<string, string> = {
  general: "bg-blue-100 text-blue-700",
  urgent: "bg-red-100 text-red-700",
  hr: "bg-purple-100 text-purple-700",
  finance: "bg-green-100 text-green-700",
  it: "bg-orange-100 text-orange-700",
  safety: "bg-yellow-100 text-yellow-700",
};

export default function NoticeBoardPage() {
  const [notices, setNotices] = useState<Notice[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .get("/api/admin/notices")
      .then(async (resp) => {
        if (resp.ok) setNotices(unwrapList<Notice>(await resp.json()));
        else setError("Failed to load notices");
      })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, []);

  const pinned = notices.filter((n) => n.is_pinned);
  const regular = notices.filter((n) => !n.is_pinned);

  return (
    <div>
      <div className="flex justify-between items-center mb-4">
        <h1 className="text-2xl font-bold text-gray-900">Notice Board</h1>
        <a
          href="/admin/notices/new"
          className="px-4 py-2 bg-teal-600 text-white text-sm font-medium rounded-lg hover:bg-teal-700 transition-colors"
        >
          Post Notice
        </a>
      </div>

      {loading && <p className="text-gray-500">Loading notices...</p>}
      {error && <p className="text-red-600">{error}</p>}

      {!loading && !error && (
        <>
          {pinned.length > 0 && (
            <div className="mb-6">
              <h2 className="text-sm font-medium text-gray-500 uppercase tracking-wide mb-3">Pinned</h2>
              <div className="space-y-3">
                {pinned.map((n) => (
                  <div key={n.id} className="bg-yellow-50 border border-yellow-200 rounded-lg p-4">
                    <div className="flex items-start justify-between">
                      <div>
                        <div className="flex items-center gap-2 mb-1">
                          <span className="text-xs font-medium text-yellow-700">PINNED</span>
                          <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium ${CATEGORY_COLORS[n.category] || "bg-gray-100 text-gray-700"}`}>
                            {n.category}
                          </span>
                        </div>
                        <h3 className="font-medium text-gray-900">{n.title}</h3>
                        <p className="text-sm text-gray-600 mt-1 whitespace-pre-line">{n.body}</p>
                      </div>
                    </div>
                    <div className="flex gap-4 mt-3 text-xs text-gray-400">
                      <span>Posted by {n.posted_by}</span>
                      <span>{new Date(n.created_at).toLocaleDateString()}</span>
                      {n.expires_at && <span>Expires {new Date(n.expires_at).toLocaleDateString()}</span>}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="space-y-3">
            {regular.length === 0 && pinned.length === 0 && (
              <p className="text-gray-400 text-center py-8">No notices posted</p>
            )}
            {regular.map((n) => (
              <div key={n.id} className="bg-white rounded-lg shadow-sm border border-gray-100 p-4">
                <div className="flex items-start justify-between">
                  <div>
                    <div className="flex items-center gap-2 mb-1">
                      <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium ${CATEGORY_COLORS[n.category] || "bg-gray-100 text-gray-700"}`}>
                        {n.category}
                      </span>
                    </div>
                    <h3 className="font-medium text-gray-900">{n.title}</h3>
                    <p className="text-sm text-gray-600 mt-1 whitespace-pre-line">{n.body}</p>
                  </div>
                </div>
                <div className="flex gap-4 mt-3 text-xs text-gray-400">
                  <span>Posted by {n.posted_by}</span>
                  <span>{new Date(n.created_at).toLocaleDateString()}</span>
                  {n.expires_at && <span>Expires {new Date(n.expires_at).toLocaleDateString()}</span>}
                </div>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
