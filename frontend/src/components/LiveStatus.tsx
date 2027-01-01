import { useEffect, useState } from "react";
import { formatDuration, formatTokens } from "@/format";
import type { LiveReply } from "@/types";

interface LiveStatusProps {
  reply: LiveReply;
  hasText: boolean;
}

/** The current step with a running timer, shown while a reply is being made. */
export default function LiveStatus({ reply, hasText }: LiveStatusProps) {
  // The timer runs here because the backend is silent while the model writes a
  // tool call, which can take minutes.
  const [now, setNow] = useState(reply.startedAt);

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(timer);
  }, []);

  const details = [formatDuration(Math.max(1, (now - reply.startedAt) / 1000))];
  if (reply.tokens > 0) details.push(formatTokens(reply.tokens));

  const line = (
    <div className="live-status">
      <span className="live-status-dot" />
      <span className="live-status-label" role="status">{reply.label}</span>
      <span className="live-status-details">{details.join(" · ")}</span>
    </div>
  );

  if (hasText) return line;
  return (
    <div className="message assistant">
      <div className="tool-indicator-box">
        {line}
        <div className="skeleton-loader"></div>
        <div className="skeleton-loader short"></div>
      </div>
    </div>
  );
}
