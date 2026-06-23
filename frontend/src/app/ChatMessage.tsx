import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

interface ChatMessageProps {
  message: string;
  isAI: boolean;
  timestamp?: Date;
  isStreaming?: boolean;
  showAvatar?: boolean;
  isConsecutive?: boolean;
}

export default function ChatMessage({
  message,
  isAI,
  timestamp,
  isStreaming = false,
  showAvatar = true,
  isConsecutive = false,
}: ChatMessageProps) {
  // Defensive: ensure message is a string
  const safeMessage = typeof message === "string" ? message : "";
  
  const formatTime = (date?: Date) => {
    if (!date) return "";
    return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  };

  const renderStreamingContent = () => {
    if (!safeMessage) return null;
    const tokens = safeMessage.split(/(\s+)/);
    return tokens.map((token, idx) => {
      if (token.trim() === "") {
        return <span key={idx}>{token}</span>;
      }
      return (
        <span key={idx} className="streaming-token">
          {token}
        </span>
      );
    });
  };

  return (
    <div className={`message ${isAI ? "assistant" : "user"}`}>
      {showAvatar && (
        <div className="text-xs text-gray-500 mb-1 px-1">
          <span className="font-medium">{isAI ? "AI Assistant" : "You"}</span>
          {timestamp && (
            <span className="ml-2 text-gray-600">{formatTime(timestamp)}</span>
          )}
        </div>
      )}

      <div className="message-bubble">
        {isStreaming ? (
          <div className="text-sm leading-relaxed">{renderStreamingContent()}</div>
        ) : (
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
        )}
      </div>
    </div>
  );
}