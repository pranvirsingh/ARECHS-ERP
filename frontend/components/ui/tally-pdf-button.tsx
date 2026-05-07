"use client";

import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import { api } from "@/lib/api";
import { showToast } from "@/components/ui/toast";

type LinkStatus = {
  has_tally_link: boolean;
  master_id?: string;
  voucher_type?: string | null;
  voucher_number?: string | null;
  is_cancelled?: boolean;
};

interface TallyPdfButtonProps {
  table: "ops_invoice" | "ops_dispatch_advice" | "fin_voucher" | "proc_bill_approval" | "proc_purchase_order";
  arechsId: string;
  /** Filename hint for download (without .pdf). Defaults to a generic name. */
  filenameHint?: string;
  /** Visual variant. "compact" matches the small header-action style; "full" is a wider button. */
  variant?: "compact" | "full";
}

/**
 * "Save as PDF" button shown on entity detail pages.
 * - Probes /api/tally-sync/by-arechs/{table}/{id}/link on mount.
 * - Renders nothing when no Tally link exists.
 * - Click downloads /pdf as a Blob and saves via a hidden anchor.
 */
export function TallyPdfButton({ table, arechsId, filenameHint, variant = "compact" }: TallyPdfButtonProps) {
  const [status, setStatus] = useState<LinkStatus | null>(null);
  const [downloading, setDownloading] = useState(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const resp = await api.get(`/api/tally-sync/by-arechs/${table}/${arechsId}/link`);
        if (!resp.ok) return;
        const data = (await resp.json()) as LinkStatus;
        if (!cancelled) setStatus(data);
      } catch {
        // silent — button just won't render
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [table, arechsId]);

  if (!status?.has_tally_link) return null;

  const handleDownload = async () => {
    setDownloading(true);
    try {
      const resp = await api.get(`/api/tally-sync/by-arechs/${table}/${arechsId}/pdf`);
      if (!resp.ok) {
        const text = await resp.text().catch(() => "");
        showToast(`PDF unavailable: ${resp.status} ${text || resp.statusText}`, "error");
        return;
      }
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${filenameHint || `${table}-${arechsId.slice(0, 8)}`}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      showToast(`PDF download failed: ${(err as Error).message}`, "error");
    } finally {
      setDownloading(false);
    }
  };

  const baseClass = variant === "full"
    ? "inline-flex items-center gap-2 text-sm font-medium px-4 py-2 rounded-lg disabled:opacity-50 transition-colors duration-150 border"
    : "inline-flex items-center gap-1.5 text-xs font-medium px-3 py-1.5 rounded-md disabled:opacity-50 transition-colors duration-150 border";

  return (
    <button
      onClick={handleDownload}
      disabled={downloading}
      className={baseClass}
      style={{ background: "#fff", color: "#111827", borderColor: "#d1d5db" }}
      title={
        status.is_cancelled
          ? "Voucher is cancelled in Tally — PDF will show CANCELLED banner"
          : `Save Tally voucher${status.voucher_number ? ` ${status.voucher_number}` : ""} as PDF`
      }
    >
      <Download size={variant === "full" ? 14 : 12} />
      {downloading ? "Generating..." : "Save as PDF"}
    </button>
  );
}
