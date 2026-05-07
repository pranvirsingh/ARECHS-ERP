"use client";

import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";

interface Holiday {
  id: string;
  name: string;
  date: string;
  type: string;
  is_optional: boolean;
  applies_to: string | null;
}

const TYPE_COLORS: Record<string, string> = {
  national: "bg-blue-100 text-blue-700",
  regional: "bg-purple-100 text-purple-700",
  company: "bg-teal-100 text-teal-700",
  restricted: "bg-orange-100 text-orange-700",
};

const MONTHS = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];

export default function HolidayCalendarPage() {
  const [holidays, setHolidays] = useState<Holiday[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [year, setYear] = useState(new Date().getFullYear());

  useEffect(() => {
    setLoading(true);
    api
      .get(`/api/admin/holidays?year=${year}`)
      .then(async (resp) => {
        if (resp.ok) setHolidays(unwrapList<Holiday>(await resp.json()));
        else setError("Failed to load holidays");
      })
      .catch(() => setError("Connection error"))
      .finally(() => setLoading(false));
  }, [year]);

  const groupedByMonth: Record<number, Holiday[]> = {};
  holidays.forEach((h) => {
    const month = new Date(h.date).getMonth();
    if (!groupedByMonth[month]) groupedByMonth[month] = [];
    groupedByMonth[month].push(h);
  });

  return (
    <div>
      <div className="flex justify-between items-center mb-4">
        <h1 className="text-2xl font-bold text-gray-900">Holiday Calendar</h1>
        <div className="flex gap-3 items-center">
          <select
            value={year}
            onChange={(e) => setYear(Number(e.target.value))}
            className="px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
          >
            {Array.from({ length: 5 }, (_, i) => new Date().getFullYear() - 1 + i).map((y) => (
              <option key={y} value={y}>{y}</option>
            ))}
          </select>
          <a
            href="/admin/holidays/new"
            className="px-4 py-2 bg-teal-600 text-white text-sm font-medium rounded-lg hover:bg-teal-700 transition-colors"
          >
            Add Holiday
          </a>
        </div>
      </div>

      <div className="flex gap-2 mb-4 text-xs">
        {Object.entries(TYPE_COLORS).map(([type, cls]) => (
          <span key={type} className={`inline-flex items-center px-2 py-0.5 rounded font-medium ${cls}`}>
            {type}
          </span>
        ))}
        <span className="inline-flex items-center px-2 py-0.5 rounded font-medium bg-gray-100 text-gray-500 border border-dashed border-gray-300">
          optional
        </span>
      </div>

      {loading && <p className="text-gray-500">Loading holidays...</p>}
      {error && <p className="text-red-600">{error}</p>}

      {!loading && !error && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {MONTHS.map((month, idx) => {
            const monthHolidays = groupedByMonth[idx] || [];
            return (
              <div key={month} className="bg-white rounded-lg shadow-sm border border-gray-100 p-4">
                <h3 className="font-medium text-gray-900 mb-3">{month}</h3>
                {monthHolidays.length === 0 ? (
                  <p className="text-xs text-gray-300">No holidays</p>
                ) : (
                  <div className="space-y-2">
                    {monthHolidays.map((h) => {
                      const dayOfWeek = new Date(h.date).toLocaleDateString("en-US", { weekday: "short" });
                      const dayNum = new Date(h.date).getDate();
                      return (
                        <div
                          key={h.id}
                          className={`flex items-center gap-3 text-sm ${h.is_optional ? "opacity-70" : ""}`}
                        >
                          <div className="w-10 text-center">
                            <p className="text-lg font-bold text-gray-900">{dayNum}</p>
                            <p className="text-xs text-gray-400">{dayOfWeek}</p>
                          </div>
                          <div className="flex-1">
                            <p className="text-gray-900">{h.name}</p>
                            <div className="flex gap-1 mt-0.5">
                              <span className={`inline-flex items-center px-1.5 py-0.5 rounded text-xs ${TYPE_COLORS[h.type] || "bg-gray-100 text-gray-700"}`}>
                                {h.type}
                              </span>
                              {h.is_optional && (
                                <span className="inline-flex items-center px-1.5 py-0.5 rounded text-xs bg-gray-100 text-gray-500 border border-dashed border-gray-300">
                                  optional
                                </span>
                              )}
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {!loading && !error && holidays.length === 0 && (
        <p className="text-gray-400 text-center py-8">No holidays configured for {year}</p>
      )}
    </div>
  );
}
