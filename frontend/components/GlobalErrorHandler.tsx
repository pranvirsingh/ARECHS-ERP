"use client";

import { useEffect } from "react";
import { reportClientError } from "@/lib/api";

/**
 * Installs window.onerror and window.onunhandledrejection handlers
 * that forward all uncaught errors to the backend error_log table.
 *
 * This catches errors that React ErrorBoundary cannot catch:
 * - Errors in async code (promises)
 * - Errors in event handlers
 * - Script loading errors
 * - Errors outside the React tree
 */
export function GlobalErrorHandler() {
  useEffect(() => {
    const handleError = (event: ErrorEvent) => {
      reportClientError({
        error_type: event.error?.name || "Error",
        error_message: event.message || "Unknown error",
        stack: event.error?.stack,
        module: "frontend:window.onerror",
        endpoint: event.filename,
        url: window.location.href,
        user_agent: navigator.userAgent,
      });
    };

    const handleRejection = (event: PromiseRejectionEvent) => {
      const reason = event.reason;
      const message =
        reason instanceof Error
          ? reason.message
          : typeof reason === "string"
            ? reason
            : JSON.stringify(reason);

      reportClientError({
        error_type: reason instanceof Error ? reason.name : "UnhandledRejection",
        error_message: message,
        stack: reason instanceof Error ? reason.stack : undefined,
        module: "frontend:unhandled_rejection",
        url: window.location.href,
        user_agent: navigator.userAgent,
      });
    };

    window.addEventListener("error", handleError);
    window.addEventListener("unhandledrejection", handleRejection);

    return () => {
      window.removeEventListener("error", handleError);
      window.removeEventListener("unhandledrejection", handleRejection);
    };
  }, []);

  return null;
}
