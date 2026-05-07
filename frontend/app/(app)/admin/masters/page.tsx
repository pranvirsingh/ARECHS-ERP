"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

interface MasterEntity {
  key: string;
  label: string;
  count: number;
  description: string;
}

const MASTER_ENTITIES: { key: string; label: string; description: string }[] = [
  { key: "regions", label: "Regions", description: "Geographic regions for territory mapping" },
  { key: "territories", label: "Territories", description: "Sales territories within regions" },
  { key: "areas", label: "Areas", description: "Sub-divisions within territories" },
  { key: "designations", label: "Designations", description: "Job titles and designations" },
  { key: "departments", label: "Departments", description: "Organizational departments" },
  { key: "divisions", label: "Divisions", description: "Business divisions" },
  { key: "industries", label: "Industries", description: "Industry classifications" },
  { key: "locations", label: "Locations", description: "Office and plant locations" },
  { key: "grades", label: "Grades", description: "Employee grade levels" },
  { key: "leave-types", label: "Leave Types", description: "Types of employee leave" },
  { key: "holidays", label: "Holidays", description: "Company holidays" },
  { key: "expense-heads", label: "Expense Heads", description: "Expense categories" },
  { key: "account-groups", label: "Account Groups", description: "Accounting group heads" },
];

export default function MastersGridPage() {
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get("/api/admin/masters/counts")
      .then(async (resp) => {
        if (resp.ok) setCounts(await resp.json());
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  return (
    <div>
      <div className="flex justify-between items-center mb-4">
        <h1 className="text-2xl font-bold text-gray-900">Master Data</h1>
        <a
          href="/admin/bulk-upload"
          className="px-4 py-2 border border-gray-300 text-gray-700 text-sm font-medium rounded-lg hover:bg-gray-50 transition-colors"
        >
          Bulk Upload
        </a>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {MASTER_ENTITIES.map((entity) => (
          <a
            key={entity.key}
            href={`/admin/masters/${entity.key}`}
            className="bg-white rounded-lg shadow-sm border border-gray-100 p-4 hover:border-teal-300 hover:shadow transition-all"
          >
            <div className="flex justify-between items-start">
              <div>
                <h3 className="font-medium text-gray-900">{entity.label}</h3>
                <p className="text-sm text-gray-500 mt-1">{entity.description}</p>
              </div>
              <span className="inline-flex items-center justify-center w-10 h-10 rounded-full bg-gray-100 text-gray-700 text-sm font-bold">
                {loading ? "-" : (counts[entity.key] ?? 0)}
              </span>
            </div>
          </a>
        ))}
      </div>
    </div>
  );
}
