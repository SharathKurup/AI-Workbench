import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { describeRoute, formatStats } from "@/format";
import type { ReplyStats, RouteMapData } from "@/types";

interface ChatMessageProps {
  message: string;
  isAI: boolean;
  timestamp?: Date;
  showAvatar?: boolean;
  isConsecutive?: boolean;
  stats?: ReplyStats;
  routes?: RouteMapData[];
  onShowRoute?: (route: RouteMapData) => void;
}

export default function ChatMessage({
  message,
  isAI,
  timestamp,
  showAvatar = true,
  isConsecutive = false,
  stats,
  routes,
  onShowRoute,
}: ChatMessageProps) {
  // Defensive: ensure message is a string
  const safeMessage = typeof message === "string" ? message : "";
  
  const formatTime = (date?: Date) => {
    if (!date) return "";
    return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  };

  return (
    <div className={`message ${isAI ? "assistant" : "user"}`}>
      {showAvatar && (
        <div className="text-xs text-gray-500 mb-1 px-1">
          <span className="font-medium">{isAI ? "Nova" : "You"}</span>
          {timestamp && (
            <span className="ml-2 text-gray-600">{formatTime(timestamp)}</span>
          )}
        </div>
      )}

      <div className="message-bubble">
        <div
          className={`prose prose-sm max-w-none ${
            isAI ? "prose-invert" : "prose-white"
          } [&>h1]:text-lg [&>h1]:font-bold [&>h1]:mt-2 [&>h1]:mb-1
            [&>h2]:text-base [&>h2]:font-semibold [&>h2]:mt-2 [&>h2]:mb-1
            [&>h3]:text-sm [&>h3]:font-medium [&>h3]:mt-1.5 [&>h3]:mb-0.5
            [&>p]:my-1 [&>p]:leading-relaxed
            [&>ul]:my-1 [&>ul]:pl-4
            [&>ol]:my-1 [&>ol]:pl-4
            [&>li]:my-0
            [&>strong]:text-blue-300 [&>strong]:font-semibold
            [&>em]:text-gray-300
            [&>blockquote]:border-l-4 [&>blockquote]:border-blue-500 [&>blockquote]:pl-3 [&>blockquote]:my-1 [&>blockquote]:text-gray-300
            [&>hr]:my-2 [&>hr]:border-gray-700
            [&>a]:text-blue-400 [&>a]:hover:underline
            [&>code]:bg-black/30 [&>code]:px-1 [&>code]:py-0.5 [&>code]:rounded [&>code]:text-xs
            [&>pre]:bg-black/30 [&>pre]:p-2 [&>pre]:rounded-lg [&>pre]:my-1 [&>pre]:overflow-x-auto`}
        >
          <ReactMarkdown remarkPlugins={[remarkGfm]}>
            {safeMessage.trim() || " "}
          </ReactMarkdown>
        </div>
      </div>
      {routes && routes.length > 0 && (
        <div className="reply-routes">
          {routes.map((route, i) => (
            <button key={i} className="canvas-control-btn" onClick={() => onShowRoute?.(route)}>
              {routes.length === 1 ? "Show map" : `Show map: ${describeRoute(route)}`}
            </button>
          ))}
        </div>
      )}
      {stats && <div className="reply-stats">{formatStats(stats)}</div>}
    </div>
  );
}