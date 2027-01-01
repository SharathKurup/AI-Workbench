import { useEffect, useRef, useState } from "react";
import { ENDPOINTS } from "@/config";
import { formatDuration, formatStats, formatTokens } from "@/format";
import type { BackendStatus } from "@/types";

const POLL_OPEN_MS = 1500;
const POLL_CLOSED_MS = 10000;

interface StatusPanelProps {
  isBackendAvailable: boolean;
  isWorking: boolean;
  onBackendAvailable: (available: boolean) => void;
}

function describe(status: BackendStatus | null, isBackendAvailable: boolean, isWorking: boolean) {
  if (!isBackendAvailable) {
    return { label: "⚠️ Backend Unavailable", hint: "Start the backend server to continue.", isError: true };
  }
  if (!status) return { label: "Checking the model...", hint: "", isError: false };
  const { provider } = status;
  if (!provider.available) {
    return { label: `⚠️ ${provider.name} Unavailable`, hint: provider.problem ?? "", isError: true };
  }
  if (isWorking || status.current) {
    return { label: `${status.model} · Working`, hint: "The model is working on a request.", isError: false };
  }
  if (provider.loaded === null) {
    return {
      label: `${status.model} · Connected`,
      hint: `Your messages are sent to ${provider.name}.`,
      isError: false,
    };
  }
  if (provider.loaded) {
    return { label: `${status.model} · Ready`, hint: "The model is in memory and ready.", isError: false };
  }
  return {
    label: `${status.model} · Idle`,
    hint: "The model loads with your next message, so that reply takes longer to start.",
    isError: false,
  };
}

/** Status pill in the top bar. Clicking it shows what the model is doing. */
export default function StatusPanel({ isBackendAvailable, isWorking, onBackendAvailable }: StatusPanelProps) {
  const [status, setStatus] = useState<BackendStatus | null>(null);
  const [isOpen, setIsOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const controller = new AbortController();
    const poll = async () => {
      try {
        const res = await fetch(ENDPOINTS.status, { signal: controller.signal });
        if (!res.ok) throw new Error(`HTTP error: ${res.status}`);
        setStatus(await res.json());
        onBackendAvailable(true);
      } catch {
        if (!controller.signal.aborted) onBackendAvailable(false);
      }
    };
    poll();
    const timer = setInterval(poll, isOpen ? POLL_OPEN_MS : POLL_CLOSED_MS);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
    // isWorking is listed so the panel refreshes as soon as a reply starts or ends.
  }, [isOpen, isWorking, onBackendAvailable]);

  useEffect(() => {
    if (!isOpen) return;
    const onPointerDown = (e: PointerEvent) => {
      if (!containerRef.current?.contains(e.target as Node)) setIsOpen(false);
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setIsOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [isOpen]);

  const { label, hint, isError } = describe(status, isBackendAvailable, isWorking);
  const current = status?.current;
  const recent = status?.recent ?? [];

  return (
    <div className="ollama-status" ref={containerRef}>
      <button
        className={`status-pill ollama-status-pill ${isError ? "border-red-500" : ""}`}
        onClick={() => setIsOpen((open) => !open)}
        aria-expanded={isOpen}
        title="Show model status"
      >
        <span className={`status-dot ${isError ? "bg-red-500 shadow-red-500" : ""}`}></span>
        {label}
      </button>

      {isOpen && (
        <div className="ollama-status-panel" role="dialog" aria-label="Model status">
          <h3>{label}</h3>
          {hint && <p>{hint}</p>}

          {isBackendAvailable && current && (
            <section>
              <h4>Now</h4>
              <div className="ollama-status-question">{current.question}</div>
              {current.steps.map((step, idx) => (
                <div className="ollama-status-row" key={idx}>
                  <span>{idx < current.steps.length - 1 ? "✓" : "●"} {step.label}</span>
                  <span>{formatDuration(step.seconds)}</span>
                </div>
              ))}
              {current.tokens > 0 && (
                <div className="ollama-status-row">
                  <span>Written so far</span>
                  <span>{formatTokens(current.tokens)}</span>
                </div>
              )}
            </section>
          )}

          {isBackendAvailable && (
            <section>
              <h4>Recent requests</h4>
              {recent.length === 0 && <p>Nothing yet since the backend started.</p>}
              {recent.map((request, idx) => (
                <div className="ollama-status-request" key={recent.length - idx}>
                  <div className="ollama-status-question">{request.question}</div>
                  <div className="ollama-status-meta">
                    {request.failed && "Failed · "}
                    {formatStats(request)}
                  </div>
                </div>
              ))}
            </section>
          )}
        </div>
      )}
    </div>
  );
}
