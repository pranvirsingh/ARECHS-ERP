import { cn } from "@/lib/utils";
import { CheckCircle, LucideIcon } from "lucide-react";

interface TimelineStep {
  label: string;
  status: "completed" | "active" | "pending";
  icon?: LucideIcon;
}

interface StatusTimelineProps {
  steps: TimelineStep[];
  className?: string;
}

export function StatusTimeline({ steps, className }: StatusTimelineProps) {
  return (
    <div className={cn("flex items-start w-full", className)}>
      {steps.map((step, idx) => {
        const Icon = step.icon;
        const isLast = idx === steps.length - 1;

        const circleColor =
          step.status === "completed"
            ? "var(--success)"
            : step.status === "active"
              ? "var(--accent)"
              : "var(--text-faint)";

        const lineColor =
          step.status === "completed"
            ? "var(--success)"
            : "var(--border-primary)";

        const labelColor =
          step.status === "completed"
            ? "var(--text-secondary)"
            : step.status === "active"
              ? "var(--accent)"
              : "var(--text-muted)";

        return (
          <div
            key={idx}
            className="flex flex-col items-center flex-1 relative"
          >
            {/* Connector line (before circle) */}
            {idx > 0 && (
              <div
                className="absolute top-3 right-1/2 h-0.5"
                style={{
                  background:
                    steps[idx - 1].status === "completed"
                      ? "var(--success)"
                      : "var(--border-primary)",
                  left: "-50%",
                  width: "100%",
                  zIndex: 0,
                }}
              />
            )}

            {/* Circle */}
            <div
              className={cn(
                "relative z-10 flex items-center justify-center w-6 h-6 rounded-full",
                step.status === "active" && "animate-pulse"
              )}
              style={{ background: circleColor }}
            >
              {step.status === "completed" ? (
                <CheckCircle size={16} style={{ color: "var(--bg-primary)" }} />
              ) : Icon ? (
                <Icon size={14} style={{ color: "var(--bg-primary)" }} />
              ) : (
                <div
                  className="w-2 h-2 rounded-full"
                  style={{
                    background:
                      step.status === "active"
                        ? "var(--bg-primary)"
                        : "var(--bg-elevated)",
                  }}
                />
              )}
            </div>

            {/* Label */}
            <span
              className="text-xs font-medium mt-2 text-center px-1"
              style={{ color: labelColor }}
            >
              {step.label}
            </span>
          </div>
        );
      })}
    </div>
  );
}
