import { Card, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import { LucideIcon } from "lucide-react";

interface KpiCardProps {
  title: string;
  value: string | number;
  subtitle?: string;
  icon?: LucideIcon;
  trend?: { value: number; label: string };
  className?: string;
}

export function KpiCard({ title, value, subtitle, icon: Icon, trend, className }: KpiCardProps) {
  return (
    <Card className={cn("", className)}>
      <CardContent className="p-4">
        <div className="flex items-start justify-between">
          <div className="space-y-1">
            <p className="text-[11px] font-medium uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>{title}</p>
            <p className="text-2xl font-bold" style={{ color: "var(--text-primary)" }}>{value}</p>
            {subtitle && <p className="text-xs" style={{ color: "var(--text-muted)" }}>{subtitle}</p>}
            {trend && (
              <p className="text-xs font-medium" style={{ color: trend.value >= 0 ? "var(--success)" : "var(--error)" }}>
                {trend.value >= 0 ? "+" : ""}{trend.value}% {trend.label}
              </p>
            )}
          </div>
          {Icon && (
            <div className="p-2 rounded-lg" style={{ background: "var(--bg-elevated)" }}>
              <Icon size={18} style={{ color: "var(--text-muted)" }} />
            </div>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
