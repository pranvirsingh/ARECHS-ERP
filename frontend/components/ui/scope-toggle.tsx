"use client";

interface ScopeToggleProps {
  value: string;
  onChange: (scope: string) => void;
  showAll?: boolean;
}

export function ScopeToggle({ value, onChange, showAll = false }: ScopeToggleProps) {
  const options = [
    { value: "mine", label: "Mine" },
    { value: "team", label: "My Team" },
    ...(showAll ? [{ value: "all", label: "All" }] : []),
  ];

  return (
    <div className="inline-flex rounded-lg border" style={{ borderColor: "var(--border-primary)" }}>
      {options.map((opt) => (
        <button
          key={opt.value}
          onClick={() => onChange(opt.value)}
          className="px-3 py-1.5 text-xs font-medium transition-colors first:rounded-l-lg last:rounded-r-lg"
          style={{
            background: value === opt.value ? "var(--accent)" : "var(--bg-card)",
            color: value === opt.value ? "#fff" : "var(--text-secondary)",
          }}
        >
          {opt.label}
        </button>
      ))}
    </div>
  );
}
