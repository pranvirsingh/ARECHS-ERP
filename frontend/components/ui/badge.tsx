import { cn } from "@/lib/utils";
import { HTMLAttributes } from "react";

type BadgeVariant = "default" | "success" | "warning" | "error" | "info" | "outline";

interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
}

export function Badge({ className, variant = "default", ...props }: BadgeProps) {
  const variantStyles: Record<BadgeVariant, React.CSSProperties> = {
    default: { background: "var(--bg-elevated)", color: "var(--text-secondary)" },
    success: { background: "var(--success-bg)", color: "var(--success)" },
    warning: { background: "var(--warning-bg)", color: "var(--warning)" },
    error: { background: "var(--error-bg)", color: "var(--error)" },
    info: { background: "var(--info-bg)", color: "var(--info)" },
    outline: { background: "transparent", color: "var(--text-muted)", border: "1px solid var(--border-primary)" },
  };

  return (
    <span
      className={cn("inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium", className)}
      style={variantStyles[variant]}
      {...props}
    />
  );
}
