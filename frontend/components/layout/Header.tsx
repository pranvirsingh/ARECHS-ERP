"use client";

import { useState, useRef, useEffect } from "react";
import { useAuth } from "@/components/auth/AuthProvider";
import { useTheme } from "@/lib/theme";
import { Bell, Search, LogOut, ChevronDown, Sun, Moon } from "lucide-react";
import { CompanySwitcher } from "@/components/layout/CompanySwitcher";

export function Header() {
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  return (
    <header
      className="h-12 border-b flex items-center justify-between px-6"
      style={{ background: "var(--bg-primary)", borderColor: "var(--border-primary)" }}
    >
      <div className="flex items-center gap-3">
        <CompanySwitcher />
        <div
          className="flex items-center gap-2 text-xs border rounded px-3 py-1.5"
          style={{ color: "var(--text-muted)", background: "var(--bg-card)", borderColor: "var(--border-primary)" }}
        >
          <Search size={12} />
          <span>Search...</span>
          <kbd
            className="ml-4 text-[10px] px-1 rounded"
            style={{ background: "var(--bg-elevated)", color: "var(--text-muted)" }}
          >
            Ctrl+K
          </kbd>
        </div>
      </div>
      <div className="flex items-center gap-3">
        <button
          onClick={toggleTheme}
          className="p-1.5 rounded transition-colors"
          style={{ color: "var(--text-muted)" }}
          title={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
        >
          {theme === "dark" ? <Sun size={16} /> : <Moon size={16} />}
        </button>

        <button
          className="relative transition-colors p-1.5 rounded"
          style={{ color: "var(--text-muted)" }}
        >
          <Bell size={16} />
        </button>

        <div className="relative" ref={menuRef}>
          <button
            onClick={() => setMenuOpen(!menuOpen)}
            className="flex items-center gap-2 text-sm transition-colors"
            style={{ color: "var(--text-secondary)" }}
          >
            <div className="w-6 h-6 rounded-full bg-orange-600 text-white flex items-center justify-center text-[10px] font-bold">
              {user?.full_name?.charAt(0)?.toUpperCase() || "U"}
            </div>
            <span className="hidden sm:inline text-xs">{user?.full_name}</span>
            <ChevronDown size={12} style={{ color: "var(--text-faint)" }} />
          </button>
          {menuOpen && (
            <div
              className="absolute right-0 mt-2 w-48 rounded-lg border py-1 z-50"
              style={{ background: "var(--bg-card)", borderColor: "var(--border-primary)" }}
            >
              <div className="px-4 py-2 border-b" style={{ borderColor: "var(--border-primary)" }}>
                <p className="text-xs font-medium" style={{ color: "var(--text-primary)" }}>{user?.full_name}</p>
                <p className="text-[10px]" style={{ color: "var(--text-muted)" }}>{user?.email}</p>
              </div>
              <button
                onClick={logout}
                className="w-full text-left px-4 py-2 text-xs transition-colors flex items-center gap-2"
                style={{ color: "var(--text-secondary)" }}
              >
                <LogOut size={12} />
                Sign out
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
