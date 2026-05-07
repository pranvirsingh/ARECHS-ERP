import { Database } from "lucide-react";

export function TallyBadge({ linked = false }: { linked?: boolean }) {
  if (!linked) return null;
  return (
    <span
      className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium"
      style={{
        background: "var(--success-bg)",
        color: "var(--success)",
      }}
      title="Matched to a Tally voucher"
    >
      <Database size={10} />
      Tally
    </span>
  );
}
