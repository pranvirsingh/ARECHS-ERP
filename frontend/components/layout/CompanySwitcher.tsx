"use client";

import { useEffect, useRef, useState } from "react";
import Image from "next/image";
import { ChevronDown, Check, Building2 } from "lucide-react";
import { useAuth } from "@/components/auth/AuthProvider";
import { api } from "@/lib/api";
import { setTokens, getRefreshToken } from "@/lib/auth";
import type { Company } from "@/lib/types";

const LOGO_BY_CODE: Record<string, string> = {
  RMCPL: "/logos/rmcpl.png",
  SCPL: "/logos/scpl.png",
  CETL: "/logos/cetl.png",
};

function logoFor(code: string | null | undefined): string | null {
  if (!code) return null;
  return LOGO_BY_CODE[code.toUpperCase()] ?? null;
}

/**
 * Logo chip: wraps the PNG in a small white rounded square so colorful
 * brand logos sit cleanly on both light and dark themes without clashing
 * with the page background.
 */
function LogoChip({ code, size = 20 }: { code: string | null; size?: number }) {
  const src = logoFor(code);
  if (!src) {
    return (
      <div
        className="flex items-center justify-center rounded"
        style={{
          width: size + 6,
          height: size + 6,
          background: "var(--bg-elevated)",
          color: "var(--text-muted)",
        }}
      >
        <Building2 size={Math.round(size * 0.7)} />
      </div>
    );
  }
  return (
    <div
      className="flex items-center justify-center rounded"
      style={{
        width: size + 6,
        height: size + 6,
        background: "#ffffff",
        boxShadow: "0 0 0 1px rgba(255,255,255,0.12)",
        padding: 2,
      }}
    >
      <Image
        src={src}
        alt={code ?? "company"}
        width={size}
        height={size}
        style={{ objectFit: "contain" }}
        unoptimized
      />
    </div>
  );
}

export function CompanySwitcher() {
  const { user, refreshUser } = useAuth();
  const [open, setOpen] = useState(false);
  const [switching, setSwitching] = useState<string | null>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  if (!user || !user.companies || user.companies.length === 0) return null;

  const current: Company | undefined =
    user.companies.find((c) => c.id === user.company_id) ?? user.companies[0];

  async function handleSwitch(companyId: string) {
    if (companyId === user?.company_id) {
      setOpen(false);
      return;
    }
    setSwitching(companyId);
    try {
      const resp = await api.post("/api/auth/switch-company", { company_id: companyId });
      if (resp.ok) {
        const data = await resp.json();
        const refresh = data.refresh_token || getRefreshToken() || "";
        setTokens(data.access_token, refresh);
        await refreshUser();
        // Force a refresh of current-page data by reloading once.
        window.location.reload();
      }
    } finally {
      setSwitching(null);
      setOpen(false);
    }
  }

  return (
    <div className="relative" ref={menuRef}>
      <button
        onClick={() => setOpen((v) => !v)}
        className="flex items-center gap-2 px-2 py-1 rounded-md border transition-colors"
        style={{
          background: "var(--bg-card)",
          borderColor: "var(--border-primary)",
          color: "var(--text-primary)",
        }}
        title="Switch company"
      >
        <LogoChip code={current?.code ?? null} size={18} />
        <span className="text-xs font-medium hidden sm:inline">
          {current?.code || current?.name}
        </span>
        <ChevronDown size={12} style={{ color: "var(--text-faint)" }} />
      </button>

      {open && (
        <div
          className="absolute left-0 mt-2 w-60 rounded-lg border py-1 z-50"
          style={{
            background: "var(--bg-card)",
            borderColor: "var(--border-primary)",
            boxShadow: "0 8px 24px rgba(0,0,0,0.24)",
          }}
        >
          <div
            className="px-3 py-2 border-b text-[10px] uppercase tracking-wide"
            style={{ borderColor: "var(--border-primary)", color: "var(--text-faint)" }}
          >
            Company
          </div>
          {user.companies.map((c) => {
            const isCurrent = c.id === current?.id;
            const isSwitching = switching === c.id;
            return (
              <button
                key={c.id}
                onClick={() => handleSwitch(c.id)}
                disabled={isSwitching}
                className="w-full flex items-center gap-3 px-3 py-2 text-left transition-colors"
                style={{
                  color: "var(--text-primary)",
                  background: isCurrent ? "var(--bg-elevated)" : "transparent",
                  opacity: isSwitching ? 0.6 : 1,
                }}
                onMouseEnter={(e) => {
                  if (!isCurrent)
                    (e.currentTarget as HTMLButtonElement).style.background =
                      "var(--bg-elevated)";
                }}
                onMouseLeave={(e) => {
                  if (!isCurrent)
                    (e.currentTarget as HTMLButtonElement).style.background = "transparent";
                }}
              >
                <LogoChip code={c.code} size={20} />
                <div className="flex-1 min-w-0">
                  <div className="text-xs font-medium truncate">
                    {c.code || c.name}
                  </div>
                  <div
                    className="text-[10px] truncate"
                    style={{ color: "var(--text-muted)" }}
                  >
                    {c.name}
                  </div>
                </div>
                {isCurrent && (
                  <Check size={14} style={{ color: "var(--accent)" }} />
                )}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
