"use client";

import React, { useState, useRef, useEffect } from "react";
import ChatMessage from "@/app/ChatMessage";
import Sidebar from "@/components/Sidebar";
import ArtifactsPanel from "@/components/ArtifactsPanel";

interface Message {
  role: "user" | "assistant";
  content: string;
  timestamp: Date;
  isStreaming?: boolean;
}

interface Session {
  session_id: string;
  title: string;
  updated_at: string;
}

interface ReadyResponse {
  state: string;  // "starting" | "warming_up" | "ready" | "degraded" | "failed"
  ollama: boolean;
  model: boolean;
  error: string | null;
  message?: string;
  warmup_attempts?: number;
  warmup_max_attempts?: number;
}

const BACKEND_URL = "http://127.0.0.1:8000";
const MAX_POLL_ATTEMPTS = 60; // 120 seconds max (2s interval)
const POLL_INTERVAL = 2000;

export default function Home() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [sessions, setSessions] = useState<Session[]>([]);
  const [audioEnabled, setAudioEnabled] = useState(true);
  const [isCanvasMinimized, setIsCanvasMinimized] = useState(false);
  const [showToolIndicator, setShowToolIndicator] = useState(false);
  
  // Backend status states
  const [isBackendAvailable, setIsBackendAvailable] = useState(false);
  const [backendStatus, setBackendStatus] = useState<"starting" | "warming_up" | "ready" | "degraded" | "failed">("starting");
  const [backendError, setBackendError] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string>("Connecting to backend...");
  const [warmupAttempts, setWarmupAttempts] = useState(0);
  const [warmupMaxAttempts, setWarmupMaxAttempts] = useState(3);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const pollTimerRef = useRef<NodeJS.Timeout | null>(null);
  const isMountedRef = useRef(true);

  // Poll /ready on mount until backend is ready or fails
  useEffect(() => {
    isMountedRef.current = true;
    let attempts = 0;

    const poll = async () => {
      if (!isMountedRef.current) return;
      
      attempts++;
      try {
        const res = await fetch(`${BACKEND_URL}/ready`);
        
        if (!res.ok) {
          // Server is up but returned error status
          if (attempts >= MAX_POLL_ATTEMPTS) {
            setBackendStatus("failed");
            setBackendError("Backend is taking too long to start.");
            setIsBackendAvailable(false);
            setStatusMessage("❌ Backend startup timeout");
            return;
          }
          pollTimerRef.current = setTimeout(poll, POLL_INTERVAL);
          return;
        }

        const data: ReadyResponse = await res.json();
        
        if (!isMountedRef.current) return;

        // Update warmup tracking
        if (data.warmup_attempts !== undefined) {
          setWarmupAttempts(data.warmup_attempts);
        }
        if (data.warmup_max_attempts !== undefined) {
          setWarmupMaxAttempts(data.warmup_max_attempts);
        }
        if (data.message) {
          setStatusMessage(data.message);
        }

        // Handle different states
        switch (data.state) {
          case "ready":
            setBackendStatus("ready");
            setIsBackendAvailable(true);
            setBackendError(null);
            setStatusMessage("✅ Backend ready");
            // Fetch sessions now
            await fetchSessions();
            break;

          case "degraded":
            setBackendStatus("degraded");
            setIsBackendAvailable(true); // Still allow usage
            setBackendError(data.error || "Running in degraded mode");
            setStatusMessage("⚠️ " + (data.message || "Degraded mode - model may load on first request"));
            // Still try to fetch sessions
            await fetchSessions();
            break;

          case "warming_up":
            setBackendStatus("warming_up");
            setIsBackendAvailable(false);
            setStatusMessage(data.message || `⏳ Warming up model... (${attempts}/${MAX_POLL_ATTEMPTS})`);
            // Continue polling
            if (attempts < MAX_POLL_ATTEMPTS) {
              pollTimerRef.current = setTimeout(poll, POLL_INTERVAL);
            } else {
              setBackendStatus("failed");
              setBackendError("Timeout waiting for model warmup");
              setIsBackendAvailable(false);
              setStatusMessage("❌ Model warmup timeout");
            }
            break;

          case "starting":
            setBackendStatus("starting");
            setIsBackendAvailable(false);
            setStatusMessage(data.message || "⏳ Starting backend...");
            if (attempts < MAX_POLL_ATTEMPTS) {
              pollTimerRef.current = setTimeout(poll, POLL_INTERVAL);
            } else {
              setBackendStatus("failed");
              setBackendError("Backend startup timeout");
              setIsBackendAvailable(false);
              setStatusMessage("❌ Backend startup timeout");
            }
            break;

          case "failed":
            setBackendStatus("failed");
            setIsBackendAvailable(false);
            setBackendError(data.error || "Backend failed to start");
            setStatusMessage("❌ " + (data.error || "Backend failed"));
            break;

          default:
            if (attempts < MAX_POLL_ATTEMPTS) {
              pollTimerRef.current = setTimeout(poll, POLL_INTERVAL);
            } else {
              setBackendStatus("failed");
              setBackendError("Unknown backend state");
              setIsBackendAvailable(false);
              setStatusMessage("❌ Unknown backend state");
            }
        }
      } catch {
        // Backend not listening yet - keep polling
        if (isMountedRef.current && attempts < MAX_POLL_ATTEMPTS) {
          setStatusMessage(`⏳ Waiting for backend... (${attempts}/${MAX_POLL_ATTEMPTS})`);
          pollTimerRef.current = setTimeout(poll, POLL_INTERVAL);
        } else if (isMountedRef.current) {
          setBackendStatus("failed");
          setBackendError("Cannot reach backend server");
          setIsBackendAvailable(false);
          setStatusMessage("❌ Cannot reach backend server");
        }
      }
    };

    // Start polling
    poll();

    return () => {
      isMountedRef.current = false;
      if (pollTimerRef.current) {
        clearTimeout(pollTimerRef.current);
        pollTimerRef.current = null;
      }
    };
  }, []);

  // Fetch sessions function
  const fetchSessions = async () => {
    try {
      const res = await fetch(`${BACKEND_URL}/sessions`);
      if (res.ok) {
        const data = await res.json();
        setSessions(data.sessions || []);
      }
    } catch (error) {
      console.error("Failed to fetch sessions:", error);
    }
  };

  // Scroll to bottom on new messages
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "auto" });
  }, [messages]);

  // Focus input on load
  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  // Load session history
  const loadSession = async (session_id: string) => {
    if (!isBackendAvailable) {
      console.warn("Backend not available, cannot load session");
      return;
    }

    const chatPanel = document.getElementById("chatPanel");
    chatPanel?.classList.add("workspace-blurring");

    try {
      const res = await fetch(
        `${BACKEND_URL}/history?session_id=${session_id}`
      );
      
      if (!res.ok) {
        console.error("Failed to load session:", res.status);
        return;
      }
      
      const data = await res.json();
      const history = data.history || [];
      const msgs: Message[] = history
        .filter((item: any) => item.role !== "system")
        .map((item: any) => ({
          role: item.role,
          content: item.content || "",
          timestamp: new Date(),
          isStreaming: false,
        }));
      setMessages(msgs);
      setSessionId(session_id);
      setIsBackendAvailable(true);
    } catch (error) {
      console.error("Failed to load session:", error);
      setIsBackendAvailable(false);
    } finally {
      setTimeout(() => {
        chatPanel?.classList.remove("workspace-blurring");
      }, 400);
    }
  };

  // New chat
  const handleNewChat = () => {
    setMessages([]);
    setSessionId(null);
    setInput("");
    setIsLoading(false);
    setShowToolIndicator(false);
    inputRef.current?.focus();
  };

  // Send message
  const handleSend = async () => {
    if (!input.trim() || isLoading) return;
    
    if (!isBackendAvailable) {
      // Show error message to user
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: `❌ Cannot connect to the backend server. Status: ${statusMessage}`,
          timestamp: new Date(),
          isStreaming: false,
        },
      ]);
      return;
    }

    const userInput = input;
    const userMsg: Message = {
      role: "user",
      content: userInput,
      timestamp: new Date(),
    };

    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setIsLoading(true);
    setShowToolIndicator(true);

    setMessages((prev) => [
      ...prev,
      {
        role: "assistant",
        content: "",
        timestamp: new Date(),
        isStreaming: true,
      },
    ]);

    try {
      const response = await fetch(`${BACKEND_URL}/chat/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content: userInput, session_id: sessionId }),
      });

      if (!response.ok) throw new Error(`HTTP error: ${response.status}`);

      const newSessionId = response.headers.get("X-Session-Id");
      if (newSessionId) setSessionId(newSessionId);
      
      setIsBackendAvailable(true);

      const reader = response.body!.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let fullContent = "";

      setShowToolIndicator(false);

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
                  const audioBytes = Uint8Array.from(
                    atob(data.audio),
                    (c) => c.charCodeAt(0)
                  );
                  const blob = new Blob([audioBytes], { type: "audio/wav" });
                  const url = URL.createObjectURL(blob);
                  const audio = new Audio(url);
                  audio.play();
                  audio.onended = () => URL.revokeObjectURL(url);
                } catch (e) {
                  console.error("Audio playback error", e);
                }
              }
              break;
            }

            if (data.token) {
              fullContent += data.token;
              setMessages((prev) => {
                const updated = [...prev];
                const last = updated[updated.length - 1];
                if (last.role === "assistant") {
                  updated[updated.length - 1] = {
                    ...last,
                    content: fullContent,
                    isStreaming: true,
                  };
                }
                return updated;
              });
            }
          } catch {
            // skip incomplete JSON
          }
        }
      }

      setMessages((prev) => {
        const updated = [...prev];
        const last = updated[updated.length - 1];
        if (last.role === "assistant") {
          updated[updated.length - 1] = { ...last, isStreaming: false };
        }
        return updated;
      });

      // Refresh sessions
      try {
        const sessionsRes = await fetch(`${BACKEND_URL}/sessions`);
        if (sessionsRes.ok) {
          const data = await sessionsRes.json();
          setSessions(data.sessions || []);
        }
      } catch (error) {
        console.error("Failed to refresh sessions:", error);
      }
    } catch (error) {
      console.error("Streaming error:", error);
      setIsBackendAvailable(false);
      setMessages((prev) => {
        const updated = [...prev];
        const last = updated[updated.length - 1];
        if (last.role === "assistant") {
          updated[updated.length - 1] = {
            ...last,
            content: `❌ Connection error. ${statusMessage || 'Please check if the backend server is running at http://127.0.0.1:8000'}`,
            isStreaming: false,
          };
        }
        return updated;
      });
    } finally {
      setIsLoading(false);
      setShowToolIndicator(false);
      inputRef.current?.focus();
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (!isLoading) handleSend();
    }
  };

  const toggleCanvas = (minimize: boolean) => {
    setIsCanvasMinimized(minimize);
  };

  const toggleAudio = () => {
    setAudioEnabled((prev) => !prev);
  };

  // Get status display for the UI
  const getStatusDisplay = () => {
    switch (backendStatus) {
      case "ready":
        return { dot: "bg-green-500", text: "✅ Ready", shadow: "shadow-green-500" };
      case "warming_up":
        return { dot: "bg-yellow-500", text: `⏳ ${statusMessage}`, shadow: "shadow-yellow-500" };
      case "starting":
        return { dot: "bg-yellow-500", text: `⏳ ${statusMessage}`, shadow: "shadow-yellow-500" };
      case "degraded":
        return { dot: "bg-orange-500", text: `⚠️ ${statusMessage}`, shadow: "shadow-orange-500" };
      case "failed":
        return { dot: "bg-red-500", text: `❌ ${backendError || "Backend unavailable"}`, shadow: "shadow-red-500" };
      default:
        return { dot: "bg-gray-500", text: "⏳ Connecting...", shadow: "shadow-gray-500" };
    }
  };

  const statusDisplay = getStatusDisplay();

  // Get placeholder text for input
  const getPlaceholder = () => {
    switch (backendStatus) {
      case "ready":
        return "Type your message...";
      case "degraded":
        return "⚠️ Degraded mode - type to continue...";
      case "warming_up":
        return "⏳ Model warming up, please wait...";
      case "starting":
        return "⏳ Backend starting up...";
      case "failed":
        return `❌ ${backendError || "Backend not available"}`;
      default:
        return "Connecting to backend...";
    }
  };

  return (
    <div className="flex h-screen overflow-hidden bg-[#0f111a] text-[#f8fafc] font-sans">
      <Sidebar
        sessions={sessions}
        activeSessionId={sessionId}
        onSelectSession={loadSession}
        onNewChat={handleNewChat}
        isBackendAvailable={isBackendAvailable}
      />

      <div className="app-workspace">
        {/* Restore Canvas Button */}
        <button
          className="restore-canvas-trigger"
          id="restoreCanvasBtn"
          style={{ display: isCanvasMinimized ? "block" : "none" }}
          onClick={() => toggleCanvas(false)}
        >
          👁️ Restore Canvas
        </button>

        {/* Chat Panel */}
        <div className="chat-panel" id="chatPanel">
          <header className="top-bar">
            <div className="top-bar-left">
              <div className={`status-pill ${!isBackendAvailable && backendStatus !== "degraded" ? "border-yellow-500" : ""}`}>
                <div className={`status-dot ${statusDisplay.dot} ${statusDisplay.shadow}`}></div>
                <span className="text-xs">{statusDisplay.text}</span>
                {warmupAttempts > 0 && backendStatus === "warming_up" && (
                  <span className="text-[10px] text-gray-400 ml-1">
                    ({warmupAttempts}/{warmupMaxAttempts})
                  </span>
                )}
              </div>
            </div>
            <div className="top-bar-right">
              <div
                className={`status-pill audio-toggle-wrapper ${
                  audioEnabled ? "active" : ""
                }`}
                onClick={toggleAudio}
              >
                <span>
                  {audioEnabled ? "🔊 Ambient Audio On" : "🔇 Ambient Audio Off"}
                </span>
                <div className="audio-wave-container">
                  <div className="audio-bar"></div>
                  <div className="audio-bar"></div>
                  <div className="audio-bar"></div>
                  <div className="audio-bar"></div>
                </div>
              </div>
            </div>
          </header>

          <div className="conversation-thread">
            {messages.length === 0 && !isLoading && (
              <div className="h-full flex items-center justify-center">
                <div className="text-center text-gray-500">
                  <div className="text-4xl mb-2">💬</div>
                  <p className="text-sm">Send a message to start</p>
                  <p className="text-xs text-gray-600 mt-2">Press Enter to send</p>
                  {backendStatus === "warming_up" && (
                    <p className="text-xs text-yellow-400 mt-4">
                      ⏳ Backend is warming up the model. Please wait...
                    </p>
                  )}
                  {backendStatus === "starting" && (
                    <p className="text-xs text-yellow-400 mt-4">
                      ⏳ Backend is starting up. Please wait...
                    </p>
                  )}
                  {backendStatus === "failed" && (
                    <p className="text-xs text-red-400 mt-4">
                      ❌ {backendError || "Backend unavailable"}
                    </p>
                  )}
                  {backendStatus === "degraded" && (
                    <p className="text-xs text-orange-400 mt-4">
                      ⚠️ {backendError || "Running in degraded mode"}
                    </p>
                  )}
                  {!isBackendAvailable && backendStatus === "ready" && (
                    <p className="text-xs text-red-400 mt-4">
                      ⚠️ Cannot connect to backend server. Please start the server at http://127.0.0.1:8000
                    </p>
                  )}
                </div>
              </div>
            )}

            {messages.map((msg, idx) => (
              <ChatMessage
                key={idx}
                message={msg.content}
                isAI={msg.role === "assistant"}
                timestamp={msg.timestamp}
                isStreaming={msg.isStreaming}
                showAvatar={idx === 0 || messages[idx - 1]?.role !== msg.role}
                isConsecutive={idx > 0 && messages[idx - 1]?.role === msg.role}
              />
            ))}

            {showToolIndicator && (
              <div className="message assistant">
                <div className="tool-indicator-box">
                  <div className="tool-status-header">
                    <span>⚙️</span> Processing your request...
                  </div>
                  <div className="skeleton-loader"></div>
                  <div className="skeleton-loader short"></div>
                </div>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          <div className="input-frame">
            <div className="input-box">
              <input
                ref={inputRef}
                type="text"
                placeholder={getPlaceholder()}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                disabled={isLoading || (!isBackendAvailable && backendStatus !== "degraded")}
              />
              <button 
                className="send-btn" 
                onClick={handleSend} 
                disabled={isLoading || !input.trim() || (!isBackendAvailable && backendStatus !== "degraded")}
              >
                <svg viewBox="0 0 24 24">
                  <path d="M2.01 21L23 12 2.01 3 2 10l15 2-15 2z" />
                </svg>
              </button>
            </div>
            <div className="footer-desc">
              AI Workbench Engine Framework v1.4 · Streaming Operations Contextualized
            </div>
          </div>
        </div>

        <ArtifactsPanel isMinimized={isCanvasMinimized} onToggleMinimize={toggleCanvas} />
      </div>
    </div>
  );
}