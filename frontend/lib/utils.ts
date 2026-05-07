import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/**
 * Convert a snake_case or code-style string to a human-readable label.
 * "pending_approval" -> "Pending Approval"
 * "raw_material"     -> "Raw Material"
 * "dispatch_advice"  -> "Dispatch Advice"
 */
export function humanize(value: string | null | undefined): string {
  if (!value) return "\u2014";
  return value
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}
