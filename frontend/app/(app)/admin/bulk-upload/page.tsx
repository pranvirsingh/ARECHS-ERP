"use client";

import { useState } from "react";
import { api } from "@/lib/api";

interface ValidationRow {
  row: number;
  status: "valid" | "error" | "warning";
  message: string | null;
  data: Record<string, string>;
}

interface PreviewResult {
  total_rows: number;
  valid_rows: number;
  error_rows: number;
  rows: ValidationRow[];
}

const ENTITY_OPTIONS = [
  { value: "", label: "Select entity type..." },
  { value: "regions", label: "Regions" },
  { value: "territories", label: "Territories" },
  { value: "areas", label: "Areas" },
  { value: "designations", label: "Designations" },
  { value: "departments", label: "Departments" },
  { value: "divisions", label: "Divisions" },
  { value: "industries", label: "Industries" },
  { value: "locations", label: "Locations" },
  { value: "grades", label: "Grades" },
  { value: "employees", label: "Employees" },
  { value: "contacts", label: "Contacts" },
  { value: "products", label: "Products" },
];

type Step = "select" | "upload" | "preview" | "result";

export default function BulkUploadPage() {
  const [step, setStep] = useState<Step>("select");
  const [entityType, setEntityType] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<PreviewResult | null>(null);
  const [uploading, setUploading] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState("");
  const [resultMessage, setResultMessage] = useState("");

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0] || null;
    setFile(f);
    setPreview(null);
    setError("");
  };

  const handleUploadPreview = async () => {
    if (!file || !entityType) return;
    setUploading(true);
    setError("");

    try {
      const formData = new FormData();
      formData.append("file", file);
      formData.append("entity_type", entityType);

      const token = localStorage.getItem("access_token");
      const resp = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL || ""}/api/admin/bulk-upload/preview`,
        {
          method: "POST",
          headers: token ? { Authorization: `Bearer ${token}` } : {},
          body: formData,
        }
      );

      if (resp.ok) {
        setPreview(await resp.json());
        setStep("preview");
      } else {
        const err = await resp.json().catch(() => null);
        setError(err?.detail || "Upload failed");
      }
    } catch {
      setError("Connection error");
    } finally {
      setUploading(false);
    }
  };

  const handleConfirm = async () => {
    if (!file || !entityType) return;
    setConfirming(true);
    setError("");

    try {
      const formData = new FormData();
      formData.append("file", file);
      formData.append("entity_type", entityType);

      const token = localStorage.getItem("access_token");
      const resp = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL || ""}/api/admin/bulk-upload/confirm`,
        {
          method: "POST",
          headers: token ? { Authorization: `Bearer ${token}` } : {},
          body: formData,
        }
      );

      if (resp.ok) {
        const data = await resp.json();
        setResultMessage(`Successfully imported ${data.imported} records. ${data.skipped} skipped.`);
        setStep("result");
      } else {
        const err = await resp.json().catch(() => null);
        setError(err?.detail || "Import failed");
      }
    } catch {
      setError("Connection error");
    } finally {
      setConfirming(false);
    }
  };

  return (
    <div>
      <h1 className="text-2xl font-bold text-gray-900 mb-4">Bulk Upload</h1>

      <div className="flex gap-2 mb-6">
        {(["select", "upload", "preview", "result"] as Step[]).map((s, i) => (
          <div key={s} className="flex items-center gap-2">
            <div className={`w-8 h-8 rounded-full flex items-center justify-center text-sm font-medium ${
              step === s ? "bg-teal-600 text-white" :
              (["select", "upload", "preview", "result"].indexOf(step) > i) ? "bg-teal-100 text-teal-700" :
              "bg-gray-100 text-gray-400"
            }`}>
              {i + 1}
            </div>
            <span className={`text-sm ${step === s ? "text-gray-900 font-medium" : "text-gray-400"}`}>
              {s === "select" ? "Select Entity" : s === "upload" ? "Upload CSV" : s === "preview" ? "Preview" : "Done"}
            </span>
            {i < 3 && <div className="w-8 h-px bg-gray-300" />}
          </div>
        ))}
      </div>

      {error && <p className="text-red-600 mb-4">{error}</p>}

      {step === "select" && (
        <div className="bg-white rounded-lg shadow-sm border border-gray-100 p-6">
          <label className="block text-sm font-medium text-gray-700 mb-2">Entity Type</label>
          <select
            value={entityType}
            onChange={(e) => setEntityType(e.target.value)}
            className="w-full max-w-sm px-3 py-2 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
          >
            {ENTITY_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>{o.label}</option>
            ))}
          </select>
          <button
            onClick={() => entityType && setStep("upload")}
            disabled={!entityType}
            className="mt-4 px-4 py-2 bg-teal-600 text-white text-sm font-medium rounded-lg hover:bg-teal-700 disabled:opacity-50"
          >
            Next
          </button>
        </div>
      )}

      {step === "upload" && (
        <div className="bg-white rounded-lg shadow-sm border border-gray-100 p-6">
          <p className="text-sm text-gray-600 mb-4">Upload a CSV file for <strong>{entityType}</strong></p>
          <input
            type="file"
            accept=".csv"
            onChange={handleFileChange}
            className="block w-full text-sm text-gray-500 file:mr-4 file:py-2 file:px-4 file:rounded file:border-0 file:text-sm file:font-medium file:bg-teal-50 file:text-teal-700 hover:file:bg-teal-100"
          />
          <div className="flex gap-3 mt-4">
            <button
              onClick={handleUploadPreview}
              disabled={!file || uploading}
              className="px-4 py-2 bg-teal-600 text-white text-sm font-medium rounded-lg hover:bg-teal-700 disabled:opacity-50"
            >
              {uploading ? "Validating..." : "Upload & Preview"}
            </button>
            <button onClick={() => setStep("select")} className="px-4 py-2 border border-gray-300 text-gray-700 text-sm rounded-lg hover:bg-gray-50">
              Back
            </button>
          </div>
        </div>
      )}

      {step === "preview" && preview && (
        <div>
          <div className="grid grid-cols-3 gap-4 mb-4">
            <div className="bg-white rounded-lg shadow-sm border border-gray-100 p-4 text-center">
              <p className="text-2xl font-bold text-gray-900">{preview.total_rows}</p>
              <p className="text-sm text-gray-500">Total Rows</p>
            </div>
            <div className="bg-white rounded-lg shadow-sm border border-green-100 p-4 text-center">
              <p className="text-2xl font-bold text-green-700">{preview.valid_rows}</p>
              <p className="text-sm text-gray-500">Valid</p>
            </div>
            <div className="bg-white rounded-lg shadow-sm border border-red-100 p-4 text-center">
              <p className="text-2xl font-bold text-red-700">{preview.error_rows}</p>
              <p className="text-sm text-gray-500">Errors</p>
            </div>
          </div>

          <div className="bg-white rounded-lg shadow-sm border border-gray-100 overflow-hidden mb-4 max-h-96 overflow-y-auto">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 border-b border-gray-200 sticky top-0">
                <tr>
                  <th className="text-left px-4 py-3 font-medium text-gray-600">Row</th>
                  <th className="text-left px-4 py-3 font-medium text-gray-600">Status</th>
                  <th className="text-left px-4 py-3 font-medium text-gray-600">Message</th>
                  <th className="text-left px-4 py-3 font-medium text-gray-600">Data</th>
                </tr>
              </thead>
              <tbody>
                {preview.rows.map((r) => (
                  <tr key={r.row} className={`border-t ${r.status === "error" ? "bg-red-50" : r.status === "warning" ? "bg-yellow-50" : ""}`}>
                    <td className="px-4 py-2 text-gray-600">{r.row}</td>
                    <td className="px-4 py-2">
                      <span className={`text-xs font-medium ${r.status === "valid" ? "text-green-600" : r.status === "error" ? "text-red-600" : "text-yellow-600"}`}>
                        {r.status}
                      </span>
                    </td>
                    <td className="px-4 py-2 text-gray-600 text-xs">{r.message || "-"}</td>
                    <td className="px-4 py-2 text-gray-400 text-xs font-mono truncate max-w-64">{JSON.stringify(r.data)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex gap-3">
            <button
              onClick={handleConfirm}
              disabled={confirming || preview.valid_rows === 0}
              className="px-4 py-2 bg-teal-600 text-white text-sm font-medium rounded-lg hover:bg-teal-700 disabled:opacity-50"
            >
              {confirming ? "Importing..." : `Confirm Import (${preview.valid_rows} rows)`}
            </button>
            <button onClick={() => setStep("upload")} className="px-4 py-2 border border-gray-300 text-gray-700 text-sm rounded-lg hover:bg-gray-50">
              Back
            </button>
          </div>
        </div>
      )}

      {step === "result" && (
        <div className="bg-white rounded-lg shadow-sm border border-green-100 p-6 text-center">
          <p className="text-lg font-medium text-green-700">{resultMessage}</p>
          <div className="flex gap-3 justify-center mt-4">
            <a href={`/admin/masters/${entityType}`} className="px-4 py-2 bg-teal-600 text-white text-sm font-medium rounded-lg hover:bg-teal-700">
              View Data
            </a>
            <button
              onClick={() => { setStep("select"); setFile(null); setPreview(null); setEntityType(""); }}
              className="px-4 py-2 border border-gray-300 text-gray-700 text-sm rounded-lg hover:bg-gray-50"
            >
              Upload More
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
