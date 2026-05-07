import { cn } from "@/lib/utils";
import { LucideIcon } from "lucide-react";

interface EmptyStateProps {
  icon?: LucideIcon;
  title: string;
  description?: string;
  action?: React.ReactNode;
  className?: string;
}

export function EmptyState({ icon: Icon, title, description, action, className }: EmptyStateProps) {
  return (
    <div className={cn("flex flex-col items-center justify-center py-16 px-4", className)}>
      {Icon && (
        <div className="mb-4">
          <Icon size={48} style={{ color: "var(--text-faint)" }} />
        </div>
      )}
      <h3
        className="text-base font-medium mb-1"
        style={{ color: "var(--text-secondary)" }}
      >
        {title}
      </h3>
      {description && (
        <p
          className="text-sm max-w-sm text-center mb-4"
          style={{ color: "var(--text-muted)" }}
        >
          {description}
        </p>
      )}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}
