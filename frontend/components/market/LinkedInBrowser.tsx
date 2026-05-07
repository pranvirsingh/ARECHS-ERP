"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowLeft, Loader2, AlertTriangle, RefreshCw } from "lucide-react";
import { api } from "@/lib/api";

interface LinkedInBrowserProps {
  repId: string;
  repName: string;
  linkedinUrl: string;
  onBack: () => void;
}

const POLL_INTERVAL_MS = 500;
const STATUS_POLL_INTERVAL_MS = 2000;

type SessionStatus =
  | "not_started"
  | "starting"
  | "needs_login"
  | "logged_in"
  | "navigating"
  | "error";

export default function LinkedInBrowser({
  repId,
  repName,
  linkedinUrl,
  onBack,
}: LinkedInBrowserProps) {
  const [status, setStatus] = useState<SessionStatus>("not_started");
  const [errorMessage, setErrorMessage] = useState("");
  const [screenshotUrl, setScreenshotUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [currentUrl, setCurrentUrl] = useState("");

  const containerRef = useRef<HTMLDivElement>(null);
  const pollingRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const statusPollingRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const prevScreenshotUrlRef = useRef<string | null>(null);

  // Navigate to the LinkedIn profile on mount
  useEffect(() => {
    let mounted = true;

    async function navigateToProfile() {
      setLoading(true);
      try {
        const resp = await api.post("/api/market/linkedin/navigate", {
          linkedin_url: linkedinUrl,
          rep_id: repId,
        });
        if (!resp.ok) {
          const data = await resp.json().catch(() => ({ detail: `HTTP ${resp.status}` }));
          throw new Error(data.detail || `Navigate failed: ${resp.status}`);
        }
        const data = await resp.json();
        if (mounted) {
          setStatus(data.status);
          setCurrentUrl(data.current_url || "");
          setErrorMessage(data.error_message || "");
        }
      } catch (err: any) {
        if (mounted) {
          setStatus("error");
          setErrorMessage(err.message);
        }
      } finally {
        if (mounted) setLoading(false);
      }
    }

    navigateToProfile();
    return () => {
      mounted = false;
    };
  }, [linkedinUrl, repId]);

  // Poll screenshots
  useEffect(() => {
    if (status === "error" || status === "not_started") return;

    function pollScreenshot() {
      // Abort previous in-flight request
      if (abortRef.current) {
        abortRef.current.abort();
      }
      const controller = new AbortController();
      abortRef.current = controller;

      // Use raw fetch with auth token from api wrapper
      // We need the blob response, so we call the endpoint directly
      api
        .get("/api/market/linkedin/screenshot")
        .then((resp) => {
          if (controller.signal.aborted) return null;
          if (resp.status === 204) return null;
          if (!resp.ok) throw new Error(`Screenshot: ${resp.status}`);
          return resp.blob();
        })
        .then((blob) => {
          if (controller.signal.aborted) return;
          if (blob) {
            // Revoke previous URL to prevent memory leak
            if (prevScreenshotUrlRef.current) {
              URL.revokeObjectURL(prevScreenshotUrlRef.current);
            }
            const url = URL.createObjectURL(blob);
            prevScreenshotUrlRef.current = url;
            setScreenshotUrl(url);
          }
        })
        .catch((err) => {
          if (err.name !== "AbortError") {
            console.error("Screenshot poll error:", err);
          }
        });
    }

    // Initial fetch
    pollScreenshot();
    pollingRef.current = setInterval(pollScreenshot, POLL_INTERVAL_MS);

    return () => {
      if (pollingRef.current) clearInterval(pollingRef.current);
      if (abortRef.current) abortRef.current.abort();
    };
  }, [status]);

  // Poll session status periodically to detect login state changes
  useEffect(() => {
    if (status !== "needs_login") return;

    const interval = setInterval(async () => {
      try {
        const resp = await api.get("/api/market/linkedin/status");
        if (resp.ok) {
          const data = await resp.json();
          setStatus(data.status);
          setCurrentUrl(data.current_url || "");
        }
      } catch {
        // ignore polling errors
      }
    }, STATUS_POLL_INTERVAL_MS);

    statusPollingRef.current = interval;

    return () => clearInterval(interval);
  }, [status]);

  // Forward mouse clicks
  const handleClick = useCallback(
    async (e: React.MouseEvent<HTMLImageElement>) => {
      const rect = e.currentTarget.getBoundingClientRect();
      const imgWidth = e.currentTarget.naturalWidth;
      const imgHeight = e.currentTarget.naturalHeight;
      const displayWidth = rect.width;
      const displayHeight = rect.height;

      // Scale click coordinates from display size to actual page size (1280x800)
      const x = (e.clientX - rect.left) * (imgWidth / displayWidth);
      const y = (e.clientY - rect.top) * (imgHeight / displayHeight);

      try {
        await api.post("/api/market/linkedin/click", { x, y });
      } catch (err) {
        console.error("Click forward error:", err);
      }
    },
    []
  );

  // Forward keyboard input
  const handleKeyDown = useCallback(
    async (e: React.KeyboardEvent) => {
      e.preventDefault();

      const specialKeys = [
        "Enter",
        "Tab",
        "Backspace",
        "Escape",
        "Delete",
        "ArrowUp",
        "ArrowDown",
        "ArrowLeft",
        "ArrowRight",
        "Home",
        "End",
        "PageUp",
        "PageDown",
      ];

      if (specialKeys.includes(e.key)) {
        try {
          await api.post("/api/market/linkedin/key", { key: e.key });
        } catch (err) {
          console.error("Key forward error:", err);
        }
      } else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey) {
        // Regular character
        try {
          await api.post("/api/market/linkedin/type", { text: e.key });
        } catch (err) {
          console.error("Type forward error:", err);
        }
      }
    },
    []
  );

  // Forward scroll events
  const handleWheel = useCallback(
    (e: React.WheelEvent) => {
      // Do not preventDefault here -- it causes a passive listener error.
      // Instead just fire the request.
      api
        .post("/api/market/linkedin/scroll", { delta_y: e.deltaY })
        .catch((err) => {
          console.error("Scroll forward error:", err);
        });
    },
    []
  );

  // Close session on unmount
  useEffect(() => {
    return () => {
      api.post("/api/market/linkedin/close", {}).catch(() => {});

      // Clean up screenshot blob URL
      if (prevScreenshotUrlRef.current) {
        URL.revokeObjectURL(prevScreenshotUrlRef.current);
      }
    };
  }, []);

  // Retry navigation
  const handleRetry = useCallback(async () => {
    setLoading(true);
    setStatus("not_started");
    setErrorMessage("");
    setScreenshotUrl(null);
    try {
      const resp = await api.post("/api/market/linkedin/navigate", {
        linkedin_url: linkedinUrl,
        rep_id: repId,
      });
      if (!resp.ok) {
        const data = await resp.json().catch(() => ({ detail: `HTTP ${resp.status}` }));
        throw new Error(data.detail || `Navigate failed: ${resp.status}`);
      }
      const data = await resp.json();
      setStatus(data.status);
      setCurrentUrl(data.current_url || "");
      setErrorMessage(data.error_message || "");
    } catch (err: any) {
      setStatus("error");
      setErrorMessage(err.message);
    } finally {
      setLoading(false);
    }
  }, [linkedinUrl, repId]);

  return (
    <div
      className="flex flex-col h-full rounded-lg overflow-hidden"
      style={{ background: "#111827" }}
    >
      {/* Header bar */}
      <div
        className="flex items-center gap-3 px-4 py-2 border-b"
        style={{
          borderColor: "#1f2937",
          background: "#0f1623",
        }}
      >
        <button
          onClick={onBack}
          className="inline-flex items-center gap-1 text-xs font-medium transition-colors"
          style={{ color: "#9ca3af" }}
          onMouseEnter={(e) => (e.currentTarget.style.color = "#ffffff")}
          onMouseLeave={(e) => (e.currentTarget.style.color = "#9ca3af")}
        >
          <ArrowLeft size={14} />
          Back to Rep Detail
        </button>

        <div className="flex-1 text-center">
          {status === "needs_login" && (
            <span
              className="text-xs font-medium"
              style={{ color: "#f59e0b" }}
            >
              LinkedIn login required -- enter credentials below
            </span>
          )}
          {status === "logged_in" && (
            <span
              className="text-xs font-medium"
              style={{ color: "#10b981" }}
            >
              Connected -- {repName}
            </span>
          )}
          {status === "navigating" && (
            <span
              className="text-xs font-medium"
              style={{ color: "#6b7280" }}
            >
              Loading...
            </span>
          )}
          {status === "error" && (
            <span
              className="text-xs font-medium"
              style={{ color: "#ef4444" }}
            >
              Error: {errorMessage}
            </span>
          )}
        </div>

        {status === "error" && (
          <button
            onClick={handleRetry}
            className="inline-flex items-center gap-1 text-xs font-medium transition-colors"
            style={{ color: "#9ca3af" }}
            onMouseEnter={(e) => (e.currentTarget.style.color = "#ffffff")}
            onMouseLeave={(e) => (e.currentTarget.style.color = "#9ca3af")}
          >
            <RefreshCw size={12} />
            Retry
          </button>
        )}

        {currentUrl && (
          <span
            className="text-xs truncate max-w-[300px]"
            style={{ color: "#6b7280" }}
            title={currentUrl}
          >
            {currentUrl}
          </span>
        )}
      </div>

      {/* Browser viewport */}
      <div
        ref={containerRef}
        className="flex-1 relative overflow-hidden focus:outline-none"
        tabIndex={0}
        onKeyDown={handleKeyDown}
        onWheel={handleWheel}
        style={{ cursor: screenshotUrl ? "pointer" : "default" }}
      >
        {loading && !screenshotUrl && (
          <div
            className="absolute inset-0 flex items-center justify-center"
            style={{ background: "#111827" }}
          >
            <Loader2
              className="animate-spin"
              size={32}
              style={{ color: "#6b7280" }}
            />
            <span
              className="ml-3 text-sm"
              style={{ color: "#9ca3af" }}
            >
              Initializing LinkedIn browser...
            </span>
          </div>
        )}

        {status === "error" && !screenshotUrl && (
          <div
            className="absolute inset-0 flex flex-col items-center justify-center gap-4"
            style={{ background: "#111827" }}
          >
            <AlertTriangle size={48} style={{ color: "#f59e0b" }} />
            <p
              className="text-sm text-center max-w-md"
              style={{ color: "#9ca3af" }}
            >
              {errorMessage ||
                "Failed to connect to LinkedIn browser. The Playwright service may not be running."}
            </p>
            <button
              onClick={handleRetry}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg border transition-colors"
              style={{
                borderColor: "#374151",
                background: "#1f2937",
                color: "#d1d5db",
              }}
            >
              <RefreshCw size={12} />
              Retry
            </button>
          </div>
        )}

        {screenshotUrl && (
          <img
            src={screenshotUrl}
            alt="LinkedIn browser view"
            className="w-full h-full object-contain"
            onClick={handleClick}
            draggable={false}
            style={{ imageRendering: "auto", cursor: "pointer" }}
          />
        )}
      </div>
    </div>
  );
}
