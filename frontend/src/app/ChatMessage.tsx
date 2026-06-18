"use client";

import { useState } from "react";
import ReactMarkdown from "react-markdown";
import { FiCheck, FiCopy, FiCpu, FiThumbsDown, FiThumbsUp, FiUser } from "react-icons/fi";
import remarkGfm from "remark-gfm";

interface ChatMessageProps {
  message: string;
  isAI: boolean;
  timestamp?: Date;
  isLoading?: boolean;
  showDateSeparator?: boolean;
  showAvatar?: boolean;
  isConsecutive?: boolean;
}

function MessageAvatar({
  isAI,
  showAvatar,
}: {
  isAI: boolean;
  showAvatar: boolean;
}) {
  if (!showAvatar) return <div className="w-8" />;

  if (isAI) {
    return (
      <div className="relative shrink-0">
        <div className="flex h-8 w-8 items-center justify-center rounded-full bg-gradient-to-br from-cyan-400 to-teal-500 text-slate-950 shadow-lg shadow-cyan-500/20 ring-2 ring-cyan-300/10">
          <FiCpu size={14} />
        </div>
        <div className="absolute -bottom-0.5 -right-0.5 h-2.5 w-2.5 rounded-full border-2 border-slate-950 bg-emerald-400" />
      </div>
    );
  }

  return (
    <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-slate-600 to-slate-700 text-slate-50 shadow-lg shadow-slate-950/30">
      <FiUser size={12} />
    </div>
  );
}

export default function ChatMessage({
  message,
  isAI,
  timestamp,
  isLoading,
  showDateSeparator,
  showAvatar = true,
  isConsecutive = false,
}: ChatMessageProps) {
  const [copied, setCopied] = useState(false);
  const [liked, setLiked] = useState<boolean | null>(null);
  const [imageError, setImageError] = useState(false);

  const formatTime = (date?: Date) => {
    if (!date) return "";
    return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  };

  const formatDate = (date?: Date) => {
    if (!date) return "";
    const today = new Date();
    const yesterday = new Date(today);
    yesterday.setDate(yesterday.getDate() - 1);

    if (date.toDateString() === today.toDateString()) return "Today";
    if (date.toDateString() === yesterday.toDateString()) return "Yesterday";
    return date.toLocaleDateString([], { month: "short", day: "numeric" });
  };

  const handleCopy = async () => {
    await navigator.clipboard.writeText(message);
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
  };

  if (isLoading) {
    return (
      <div className="flex gap-3 animate-fadeIn">
        <MessageAvatar isAI={isAI} showAvatar={showAvatar} />
        <div className="glass-panel max-w-[74%] rounded-[24px] px-4 py-3">
          <div className="flex items-center gap-2">
            <span className="h-2 w-2 animate-bounce rounded-full bg-cyan-300" style={{ animationDelay: "0ms" }} />
            <span className="h-2 w-2 animate-bounce rounded-full bg-cyan-300" style={{ animationDelay: "140ms" }} />
            <span className="h-2 w-2 animate-bounce rounded-full bg-cyan-300" style={{ animationDelay: "280ms" }} />
            <span className="ml-1 text-xs text-slate-400">AI is typing</span>
          </div>
        </div>
      </div>
    );
  }

  const bubbleClasses = isAI
    ? "bg-slate-900/75 text-slate-100 border border-slate-700/80 shadow-[0_10px_40px_rgba(2,6,23,0.22)]"
    : "bg-gradient-to-br from-cyan-400 to-teal-500 text-slate-950 shadow-lg shadow-cyan-500/15";

  const roundedClasses = isConsecutive
    ? isAI
      ? "rounded-[22px] rounded-tl-lg"
      : "rounded-[22px] rounded-tr-lg"
    : "rounded-[22px]";

  return (
    <>
      {showDateSeparator && timestamp && (
        <div className="flex justify-center py-4">
          <span className="rounded-full border border-slate-700/70 bg-slate-900/70 px-3 py-1 text-xs text-slate-400">
            {formatDate(timestamp)}
          </span>
        </div>
      )}

      <div className={`flex gap-3 ${isAI ? "justify-start" : "justify-end"}`}>
        {isAI && <MessageAvatar isAI={isAI} showAvatar={showAvatar} />}

        <div className={`max-w-[min(42rem,85%)] ${!isAI ? "order-1" : ""}`}>
          {showAvatar && (
            <div className={`mb-1 px-1 text-xs text-slate-500 ${isAI ? "text-left" : "text-right"}`}>
              <span className="font-medium text-slate-400">{isAI ? "AI Assistant" : "You"}</span>
              {timestamp && <span className="ml-2 text-slate-500">{formatTime(timestamp)}</span>}
            </div>
          )}

          <div className="group relative">
            <div className={`px-4 py-3 transition duration-200 ${roundedClasses} ${bubbleClasses}`}>
              <div
                className={`prose prose-sm max-w-none ${
                  isAI ? "prose-invert text-slate-100" : "prose-slate text-slate-950"
                } [&>p]:my-0 [&>p]:leading-7 [&>ul]:my-2 [&>ul]:pl-5 [&>ol]:my-2 [&>ol]:pl-5 [&>li]:my-0 [&>pre]:my-2 [&>pre]:overflow-x-auto [&>pre]:rounded-2xl [&>pre]:bg-slate-950/80 [&>pre]:p-3 [&>code]:rounded-lg [&>code]:px-1.5 [&>code]:py-0.5 [&>code]:text-[0.85em] [&>code]:font-medium`}
              >
                <ReactMarkdown
                  remarkPlugins={[remarkGfm]}
                  components={{
                    p: ({ children }) => <p className="my-0 leading-7">{children}</p>,
                    img: ({ src, alt }) => {
                      if (imageError) return <span className="text-xs text-rose-300">Image could not load.</span>;

                      return (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img
                          src={src}
                          alt={alt || "Image"}
                          className="my-2 max-w-full rounded-2xl border border-slate-700/70"
                          onError={() => setImageError(true)}
                        />
                      );
                    },
                  }}
                >
                  {message.trim()}
                </ReactMarkdown>
              </div>
            </div>

            {isAI && showAvatar && (
              <div className="absolute -bottom-5 right-0 flex gap-1 rounded-full border border-slate-700/70 bg-slate-950/95 p-1 opacity-0 shadow-lg shadow-slate-950/40 transition group-hover:opacity-100">
                <button
                  type="button"
                  onClick={handleCopy}
                  className="rounded-full p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-slate-100"
                  title="Copy message"
                >
                  {copied ? <FiCheck size={12} className="text-emerald-300" /> : <FiCopy size={12} />}
                </button>
                <button
                  type="button"
                  onClick={() => setLiked(true)}
                  className={`rounded-full p-1.5 transition hover:bg-slate-800 ${
                    liked === true ? "text-cyan-300" : "text-slate-400"
                  }`}
                  title="Like"
                >
                  <FiThumbsUp size={12} />
                </button>
                <button
                  type="button"
                  onClick={() => setLiked(false)}
                  className={`rounded-full p-1.5 transition hover:bg-slate-800 ${
                    liked === false ? "text-rose-300" : "text-slate-400"
                  }`}
                  title="Dislike"
                >
                  <FiThumbsDown size={12} />
                </button>
              </div>
            )}
          </div>
        </div>

        {!isAI && <MessageAvatar isAI={isAI} showAvatar={showAvatar} />}
      </div>
    </>
  );
}
