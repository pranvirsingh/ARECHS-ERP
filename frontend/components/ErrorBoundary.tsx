"use client";

import React, { Component, ErrorInfo, ReactNode } from "react";
import { reportClientError } from "@/lib/api";

interface Props {
  children: ReactNode;
  fallback?: ReactNode;
}

interface State {
  hasError: boolean;
  error: Error | null;
  errorId: string | null;
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, error: null, errorId: null };

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error, errorId: null };
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    const url = typeof window !== "undefined" ? window.location.href : undefined;
    const userAgent = typeof navigator !== "undefined" ? navigator.userAgent : undefined;

    reportClientError({
      error_type: error.name || "Error",
      error_message: error.message,
      stack: `${error.stack || ""}\n\nComponent stack:${errorInfo.componentStack}`,
      module: "frontend:boundary",
      url,
      user_agent: userAgent,
    });

    // Log to console as well for dev
    // eslint-disable-next-line no-console
    console.error("ErrorBoundary caught:", error, errorInfo);
  }

  reset = () => {
    this.setState({ hasError: false, error: null, errorId: null });
  };

  render() {
    if (this.state.hasError) {
      if (this.props.fallback) return this.props.fallback;

      return (
        <div
          style={{
            minHeight: "60vh",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            padding: "2rem",
          }}
        >
          <div
            style={{
              maxWidth: "500px",
              padding: "2rem",
              borderRadius: "8px",
              border: "1px solid var(--border, #e5e7eb)",
              background: "var(--surface, #ffffff)",
            }}
          >
            <h2 style={{ fontSize: "1.25rem", fontWeight: 600, marginBottom: "0.5rem" }}>
              Something went wrong
            </h2>
            <p style={{ color: "var(--text-muted, #6b7280)", marginBottom: "1rem", fontSize: "0.875rem" }}>
              An unexpected error occurred on this page. The error has been logged and reported.
            </p>
            <details style={{ marginBottom: "1rem", fontSize: "0.75rem" }}>
              <summary style={{ cursor: "pointer", color: "var(--text-muted, #6b7280)" }}>
                Error details
              </summary>
              <pre
                style={{
                  marginTop: "0.5rem",
                  padding: "0.75rem",
                  background: "var(--surface-alt, #f3f4f6)",
                  borderRadius: "4px",
                  fontSize: "0.7rem",
                  overflow: "auto",
                  maxHeight: "200px",
                }}
              >
                {this.state.error?.message}
                {"\n\n"}
                {this.state.error?.stack}
              </pre>
            </details>
            <div style={{ display: "flex", gap: "0.5rem" }}>
              <button
                onClick={this.reset}
                style={{
                  padding: "0.5rem 1rem",
                  background: "var(--accent, #0d9488)",
                  color: "white",
                  border: "none",
                  borderRadius: "4px",
                  cursor: "pointer",
                  fontSize: "0.875rem",
                }}
              >
                Try again
              </button>
              <button
                onClick={() => (window.location.href = "/dashboard")}
                style={{
                  padding: "0.5rem 1rem",
                  background: "transparent",
                  color: "var(--text, #111827)",
                  border: "1px solid var(--border, #e5e7eb)",
                  borderRadius: "4px",
                  cursor: "pointer",
                  fontSize: "0.875rem",
                }}
              >
                Go to dashboard
              </button>
            </div>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}
