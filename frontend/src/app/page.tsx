"use client";

import ChatMessage from "@/app/ChatMessage";
import React, { useEffect, useRef, useState } from "react";
import { FiActivity, FiArrowUpRight, FiClock, FiLayers, FiMic, FiPlus, FiZap } from "react-icons/fi";

interface Message {
  role: "user" | "assistant";
  content: string;
  timestamp: Date;
  isStreaming?: boolean;
}

const quickPrompts = [
  "Help me design a new AI skill.",
  "Summarize my latest chat context.",
  "Plan an agentic workflow for research.",
  "Draft a calm onboarding flow for AI Workbench.",
];

const capabilityCards = [
  {
    title: "Focused chat space",
    body: "A clean conversation surface that keeps attention on the task, not the noise.",
    accent: "from-cyan-400/25 to-transparent",
  },
  {
    title: "Skills-first workflow",
    body: "Turn repeatable AI tasks into reusable skills without losing the calm feel.",
    accent: "from-teal-400/25 to-transparent",
  },
  {
    title: "Future memory layer",
    body: "Chat history, resuming sessions, and long-running work will fit into the same frame.",
    accent: "from-sky-400/25 to-transparent",
  },
];

const roadmapItems = [
  "Chat history and resuming previous sessions",
  "Skill launcher for quick task switching",
  "Agentic workflows and multi-step orchestration",
];

export default function Home() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [audioEnabled, setAudioEnabled] = useState(true);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const [textAreaHeight, setTextAreaHeight] = useState("56px");

  const adjustTextAreaHeight = () => {
    if (!inputRef.current) return;

    inputRef.current.style.height = "auto";
    const nextHeight = Math.min(inputRef.current.scrollHeight, 144);
    inputRef.current.style.height = `${nextHeight}px`;
    setTextAreaHeight(`${nextHeight}px`);
  };

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  useEffect(() => {
    adjustTextAreaHeight();
  }, [input]);

  const handleQuickPrompt = (prompt: string) => {
    setInput(prompt);
    requestAnimationFrame(() => inputRef.current?.focus());
  };

  const handleResetConversation = () => {
    setMessages([]);
    setSessionId(null);
    setInput("");
    requestAnimationFrame(() => inputRef.current?.focus());
  };

  const handleSend = async () => {
    if (!input.trim() || isLoading) return;

    const userInput = input.trim();
    const userMsg: Message = {
      role: "user",
      content: userInput,
      timestamp: new Date(),
    };

    setMessages((prev) => [
      ...prev,
      userMsg,
      {
        role: "assistant",
        content: "",
        timestamp: new Date(),
        isStreaming: true,
      },
    ]);

    setInput("");
    setIsLoading(true);
    if (inputRef.current) inputRef.current.style.height = "56px";

    try {
      const response = await fetch("http://127.0.0.1:8000/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content: userInput, session_id: sessionId }),
      });

      if (!response.ok) throw new Error(`HTTP error: ${response.status}`);

      const newSessionId = response.headers.get("X-Session-Id");
      if (newSessionId) setSessionId(newSessionId);

      const reader = response.body?.getReader();
      if (!reader) throw new Error("Streaming response body is unavailable.");

      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() ?? "";

        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;

          try {
            const data = JSON.parse(line.slice(6));

            if (data.done) {
              if (data.audio && audioEnabled) {
                try {
                  const audioBytes = Uint8Array.from(atob(data.audio), (char) => char.charCodeAt(0));
                  const blob = new Blob([audioBytes], { type: "audio/wav" });
                  const url = URL.createObjectURL(blob);
                  const audio = new Audio(url);
                  audio.play();
                  audio.onended = () => URL.revokeObjectURL(url);
                } catch (error) {
                  console.error("Audio playback error", error);
                }
              }
              break;
            }

            setMessages((prev) => {
              const updated = [...prev];
              const latest = updated[updated.length - 1];
              updated[updated.length - 1] = {
                ...latest,
                content: `${latest.content}${data.token}`,
                isStreaming: false,
              };
              return updated;
            });
          } catch {
            // Ignore incomplete JSON chunks.
          }
        }
      }
    } catch (error) {
      console.error("Streaming error", error);
      setMessages((prev) => {
        const updated = [...prev];
        updated[updated.length - 1] = {
          ...updated[updated.length - 1],
          content: "Sorry, I hit a problem while thinking. Please try again.",
          isStreaming: false,
        };
        return updated;
      });
    } finally {
      setIsLoading(false);
      inputRef.current?.focus();
    }
  };

  const handleKeyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void handleSend();
    }
  };

  const shouldShowDateSeparator = (currentMessage: Message, index: number) => {
    if (index === 0) return true;
    const previousMessage = messages[index - 1];
    return currentMessage.timestamp.toDateString() !== previousMessage.timestamp.toDateString();
  };

  const shouldShowAvatar = (currentMessage: Message, index: number) => {
    if (index === 0) return true;
    const previousMessage = messages[index - 1];
    return previousMessage.role !== currentMessage.role;
  };

  return (
    <main className="relative min-h-screen overflow-hidden">
      <div className="calm-grid pointer-events-none absolute inset-0 opacity-50" />
      <div className="pointer-events-none absolute left-0 top-0 h-72 w-72 rounded-full bg-cyan-400/10 blur-3xl" />
      <div className="pointer-events-none absolute right-0 top-24 h-80 w-80 rounded-full bg-teal-400/10 blur-3xl" />

      <div className="relative mx-auto flex min-h-screen w-full max-w-7xl flex-col gap-6 px-4 py-4 sm:px-6 lg:px-8 lg:py-6">
        <header className="glass-panel flex flex-col gap-4 rounded-[28px] px-5 py-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-center gap-4">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-cyan-400 to-teal-500 text-slate-950 shadow-lg shadow-cyan-500/20">
              <FiZap size={20} />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-lg font-semibold tracking-tight text-slate-50 sm:text-xl">
                  AI Workbench
                </h1>
                <span className="rounded-full border border-cyan-400/20 bg-cyan-400/10 px-2.5 py-1 text-[11px] font-medium uppercase tracking-[0.24em] text-cyan-200">
                  Calm mode
                </span>
              </div>
              <p className="mt-1 max-w-2xl text-sm text-slate-300">
                A serene, personal workspace for chats, skills, and the next generation of AI tools.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleResetConversation}
              className="inline-flex items-center gap-2 rounded-full border border-slate-700/80 bg-slate-900/60 px-4 py-2 text-sm text-slate-200 transition hover:border-slate-500 hover:bg-slate-800/80"
            >
              <FiPlus size={14} />
              New session
            </button>
            <button
              type="button"
              onClick={() => setAudioEnabled((previous) => !previous)}
              className={`inline-flex items-center gap-2 rounded-full px-4 py-2 text-sm transition ${
                audioEnabled
                  ? "bg-cyan-400/15 text-cyan-100 ring-1 ring-cyan-400/25 hover:bg-cyan-400/20"
                  : "bg-slate-900/60 text-slate-300 ring-1 ring-slate-700 hover:bg-slate-800/80"
              }`}
            >
              <FiMic size={14} />
              {audioEnabled ? "Audio on" : "Audio off"}
            </button>
          </div>
        </header>

        <div className="grid flex-1 gap-6 xl:grid-cols-[340px_minmax(0,1fr)]">
          <aside className="glass-panel hidden rounded-[28px] p-6 xl:flex xl:flex-col xl:gap-6">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.28em] text-cyan-200/80">
                Designed for focus
              </p>
              <h2 className="mt-3 text-2xl font-semibold tracking-tight text-slate-50">
                A quiet place to think clearly.
              </h2>
              <p className="mt-3 text-sm leading-6 text-slate-300">
                This interface should feel like a calm desk: soft contrast, clear hierarchy, and enough
                breathing room to keep the work motivating.
              </p>
            </div>

            <div className="grid gap-3">
              {capabilityCards.map((card) => (
                <div
                  key={card.title}
                  className={`rounded-2xl border border-slate-700/70 bg-gradient-to-br ${card.accent} p-4`}
                >
                  <h3 className="text-sm font-semibold text-slate-50">{card.title}</h3>
                  <p className="mt-1 text-sm leading-6 text-slate-300">{card.body}</p>
                </div>
              ))}
            </div>

            <div className="rounded-2xl border border-slate-700/70 bg-slate-900/50 p-4">
              <div className="flex items-center gap-2 text-sm font-medium text-slate-100">
                <FiLayers className="text-cyan-200" size={16} />
                Future roadmap
              </div>
              <ul className="mt-3 space-y-2 text-sm text-slate-300">
                {roadmapItems.map((item) => (
                  <li key={item} className="flex gap-2">
                    <span className="mt-2 h-1.5 w-1.5 rounded-full bg-cyan-300" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="rounded-2xl border border-slate-700/70 bg-slate-900/50 p-4">
              <div className="flex items-center justify-between text-sm text-slate-200">
                <span className="inline-flex items-center gap-2 font-medium">
                  <FiClock size={14} className="text-cyan-200" />
                  Session state
                </span>
                <span className="rounded-full bg-emerald-400/10 px-2.5 py-1 text-xs text-emerald-200">
                  Ready
                </span>
              </div>
              <p className="mt-3 text-sm leading-6 text-slate-300">
                Chats can later be extended into history, resume points, and longer-lived workspaces
                without changing the calm visual language.
              </p>
            </div>
          </aside>

          <section className="glass-panel flex min-h-[calc(100vh-8rem)] flex-col overflow-hidden rounded-[32px]">
            <div className="flex items-center justify-between border-b border-slate-700/70 px-5 py-4">
              <div>
                <p className="text-xs font-semibold uppercase tracking-[0.28em] text-cyan-200/80">
                  Conversational workspace
                </p>
                <div className="mt-1 flex flex-wrap items-center gap-3">
                  <h2 className="text-lg font-semibold text-slate-50">Chat studio</h2>
                  <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-700/80 bg-slate-900/60 px-3 py-1 text-xs text-slate-300">
                    <FiActivity size={12} className="text-cyan-200" />
                    {isLoading ? "Processing response" : "Idle and ready"}
                  </span>
                </div>
              </div>

              <div className="hidden items-center gap-2 md:flex">
                <span className="rounded-full border border-slate-700/70 bg-slate-900/60 px-3 py-1 text-xs text-slate-300">
                  Private project
                </span>
                <span className="rounded-full border border-cyan-400/20 bg-cyan-400/10 px-3 py-1 text-xs text-cyan-100">
                  One-stop AI hub
                </span>
              </div>
            </div>

            <div className="flex-1 overflow-y-auto px-4 py-5 sm:px-6">
              {messages.length === 0 ? (
                <div className="flex min-h-full items-center justify-center py-10">
                  <div className="max-w-3xl text-center">
                    <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-3xl bg-cyan-400/10 text-cyan-100 ring-1 ring-cyan-400/15">
                      <FiZap size={26} />
                    </div>
                    <h3 className="mt-6 text-3xl font-semibold tracking-tight text-slate-50 sm:text-4xl">
                      Start calm. Build something useful.
                    </h3>
                    <p className="mx-auto mt-4 max-w-2xl text-base leading-7 text-slate-300">
                      Use AI Workbench as your quiet command center for skills, chat, future memory, and
                      agentic workflows that grow with your project.
                    </p>

                    <div className="mt-8 flex flex-wrap justify-center gap-3">
                      {quickPrompts.map((prompt) => (
                        <button
                          key={prompt}
                          type="button"
                          onClick={() => handleQuickPrompt(prompt)}
                          className="rounded-full border border-slate-700/80 bg-slate-900/55 px-4 py-2 text-sm text-slate-200 transition hover:border-cyan-400/30 hover:bg-cyan-400/10 hover:text-white"
                        >
                          {prompt}
                        </button>
                      ))}
                    </div>

                    <div className="mt-10 grid gap-4 md:grid-cols-3">
                      {capabilityCards.map((card) => (
                        <div
                          key={card.title}
                          className="rounded-2xl border border-slate-700/70 bg-slate-900/50 p-5 text-left"
                        >
                          <h4 className="text-sm font-semibold text-slate-50">{card.title}</h4>
                          <p className="mt-2 text-sm leading-6 text-slate-300">{card.body}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              ) : (
                <div className="space-y-2">
                  {messages.map((message, index) => (
                    <ChatMessage
                      key={`${message.role}-${index}-${message.timestamp.toISOString()}`}
                      message={message.content}
                      isAI={message.role === "assistant"}
                      timestamp={message.timestamp}
                      showDateSeparator={shouldShowDateSeparator(message, index)}
                      showAvatar={shouldShowAvatar(message, index)}
                      isConsecutive={index > 0 && messages[index - 1].role === message.role}
                      isLoading={message.isStreaming && message.content.length === 0}
                    />
                  ))}
                  <div ref={messagesEndRef} />
                </div>
              )}
            </div>

            <footer className="border-t border-slate-700/70 px-4 py-4 sm:px-6">
              <div className="glass-panel flex items-end gap-3 rounded-[24px] p-3">
                <textarea
                  ref={inputRef}
                  placeholder="Ask for a skill, a workflow, or a calm next step..."
                  className="min-h-[56px] flex-1 resize-none border-0 bg-transparent px-1 py-2 text-sm leading-6 text-slate-100 outline-none placeholder:text-slate-500 focus:ring-0"
                  value={input}
                  onChange={(event) => setInput(event.target.value)}
                  onKeyDown={handleKeyDown}
                  disabled={isLoading}
                  rows={1}
                  style={{
                    height: textAreaHeight,
                    overflowY: "auto",
                  }}
                />

                <button
                  type="button"
                  onClick={handleSend}
                  disabled={isLoading || !input.trim()}
                  className={`inline-flex h-11 items-center justify-center gap-2 rounded-2xl px-4 text-sm font-medium transition ${
                    isLoading || !input.trim()
                      ? "cursor-not-allowed bg-slate-800 text-slate-500"
                      : "bg-cyan-400 text-slate-950 shadow-lg shadow-cyan-500/20 hover:bg-cyan-300"
                  }`}
                >
                  {isLoading ? (
                    <>
                      <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-slate-950/25 border-t-slate-950" />
                      Sending
                    </>
                  ) : (
                    <>
                      <FiArrowUpRight size={15} />
                      Send
                    </>
                  )}
                </button>
              </div>

              <div className="mt-3 flex flex-wrap items-center justify-center gap-x-4 gap-y-2 text-xs text-slate-400">
                <span>Enter to send</span>
                <span className="hidden sm:inline">Shift+Enter for new line</span>
                <span className="hidden md:inline">Calm UI, focused flow, future-ready structure</span>
              </div>
            </footer>
          </section>
        </div>
      </div>
    </main>
  );
}
