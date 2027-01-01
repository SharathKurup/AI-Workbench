"use client";

import React, { useState, useRef, useEffect } from "react";
import ChatMessage from "@/app/ChatMessage";
import Sidebar from "@/components/Sidebar";
import ArtifactsPanel from "@/components/ArtifactsPanel";
import type { Artifact } from "@/types";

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

export default function Home() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [sessions, setSessions] = useState<Session[]>([]);
  const [artifacts, setArtifacts] = useState<Artifact[]>([]);
  const [selectedArtifact, setSelectedArtifact] = useState<Artifact | null>(null);
  const [audioEnabled, setAudioEnabled] = useState(true);
  const [isCanvasMinimized, setIsCanvasMinimized] = useState(false);
  const [workflow, setWorkflow] = useState<"chat" | "research">("chat");
  const [isInputFocused, setIsInputFocused] = useState(false);
  const [showToolIndicator, setShowToolIndicator] = useState(false);
  const [isBackendAvailable, setIsBackendAvailable] = useState(true);
  const [pendingDeleteSessionId, setPendingDeleteSessionId] = useState<string | null>(null);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const fetchArtifacts = async (): Promise<Artifact[] | null> => {
    try {
      const res = await fetch("http://127.0.0.1:8000/artifacts");
      if (!res.ok) {
        console.error("Failed to fetch artifacts:", res.status);
        setIsBackendAvailable(false);
        return null;
      }
      const data = await res.json();
      const latest: Artifact[] = data.artifacts || [];
      setArtifacts(latest);
      setIsBackendAvailable(true);
      return latest;
    } catch (error) {
      console.error("Failed to fetch artifacts:", error);
      setIsBackendAvailable(false);
      return null;
    }
  };

  // Fetch sessions on mount
  useEffect(() => {
    const fetchSessions = async () => {
      try {
        const res = await fetch("http://127.0.0.1:8000/sessions");
        
        if (!res.ok) {
          console.error("Failed to fetch sessions:", res.status);
          setIsBackendAvailable(false);
          return;
        }
        
        const data = await res.json();
        setSessions(data.sessions || []);
        setIsBackendAvailable(true);
      } catch (error) {
        console.error("Failed to fetch sessions:", error);
        setIsBackendAvailable(false);
        // Don't set sessions to empty, keep whatever we have
      }
    };
    fetchSessions();
    fetchArtifacts();
  }, []);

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
        `http://127.0.0.1:8000/history?session_id=${session_id}`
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

  const refreshSessions = async () => {
    try {
      const res = await fetch("http://127.0.0.1:8000/sessions");
      if (res.ok) {
        const data = await res.json();
        setSessions(data.sessions || []);
      }
    } catch (error) {
      console.error("Failed to refresh sessions:", error);
    }
  };

  const handleDeleteSession = async () => {
    if (!pendingDeleteSessionId) return;

    try {
      const res = await fetch("http://127.0.0.1:8000/sessions/delete", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: pendingDeleteSessionId }),
      });

      if (!res.ok) throw new Error("Delete failed");

      setPendingDeleteSessionId(null);
      if (sessionId === pendingDeleteSessionId) {
        setMessages([]);
        setSessionId(null);
      }
      await refreshSessions();
    } catch (error) {
      console.error("Failed to delete session", error);
      setPendingDeleteSessionId(null);
    }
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
          content: "❌ Cannot connect to the backend server. Please make sure the server is running at http://127.0.0.1:8000",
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
      const isResearchWorkflow = workflow === "research";
      const endpoint = isResearchWorkflow
        ? "http://127.0.0.1:8000/research"
        : "http://127.0.0.1:8000/chat/stream";

      const response = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content: userInput, session_id: sessionId }),
      });

      if (!response.ok) throw new Error(`HTTP error: ${response.status}`);

      if (isResearchWorkflow) {
        const data = await response.json();
        const researchResponse = data.content || "Research Endpoint invoked";
        setMessages((prev) => {
          const updated = [...prev];
          const last = updated[updated.length - 1];
          if (last.role === "assistant") {
            updated[updated.length - 1] = {
              ...last,
              content: researchResponse,
              isStreaming: false,
            };
          }
          return updated;
        });
        await fetchArtifacts();
      } else {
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
          const sessionsRes = await fetch("http://127.0.0.1:8000/sessions");
          if (sessionsRes.ok) {
            const data = await sessionsRes.json();
            setSessions(data.sessions || []);
          }
        } catch (error) {
          console.error("Failed to refresh sessions:", error);
        }

        // Open the file this reply created or updated. The backend keeps the
        // most recently saved artifact last.
        const latest = await fetchArtifacts();
        const newest = latest?.at(-1);
        const known = artifacts.find((a) => a.id === newest?.id);
        if (newest && known?.updated_at !== newest.updated_at) {
          handleArtifactSelect(newest);
        }
      }
    } catch (error) {
      console.error("Request error:", error);
      setIsBackendAvailable(false);
      setMessages((prev) => {
        const updated = [...prev];
        const last = updated[updated.length - 1];
        if (last.role === "assistant") {
          updated[updated.length - 1] = {
            ...last,
            content: "❌ Connection error. Please check if the backend server is running at http://127.0.0.1:8000",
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

  const restoreCanvas = () => {
    setIsCanvasMinimized(false);
  };

  const handleArtifactSelect = (artifact: Artifact) => {
    setSelectedArtifact(artifact);
    restoreCanvas();
  };

  const isWorkflowCompact = isInputFocused;

  const toggleAudio = () => {
    setAudioEnabled((prev) => !prev);
  };

  return (
    <div className="flex h-screen overflow-hidden bg-[#0f111a] text-[#f8fafc] font-sans">
      <Sidebar
        sessions={sessions}
        artifacts={artifacts}
        activeSessionId={sessionId}
        onSelectSession={loadSession}
        onNewChat={handleNewChat}
        onSessionDeleted={refreshSessions}
        onRequestDeleteSession={setPendingDeleteSessionId}
        onSelectArtifact={handleArtifactSelect}
        isBackendAvailable={isBackendAvailable}
      />

      <div className="app-workspace">
        {pendingDeleteSessionId && (
          <div className="delete-confirm-card">
            <h3>Delete conversation?</h3>
            <p>This will remove the conversation and its saved session data from the workspace.</p>
            <div className="delete-confirm-actions">
              <button className="session-menu-item" onClick={() => setPendingDeleteSessionId(null)}>Cancel</button>
              <button className="session-menu-item danger" onClick={handleDeleteSession}>Delete</button>
            </div>
          </div>
        )}

        {/* Restore Canvas Button */}
        <button
          className="restore-canvas-trigger"
          id="restoreCanvasBtn"
          style={{ display: isCanvasMinimized ? "block" : "none" }}
          onClick={restoreCanvas}
        >
          👁️ Restore Canvas
        </button>

        {/* Chat Panel */}
        <div className="chat-panel" id="chatPanel">
          <header className="top-bar">
            <div className="top-bar-left">
              <div className={`status-pill ${!isBackendAvailable ? "border-red-500" : ""}`}>
                <div className={`status-dot ${!isBackendAvailable ? "bg-red-500 shadow-red-500" : ""}`}></div>
                {isBackendAvailable ? "Ollama: Connected" : "⚠️ Backend Unavailable"}
              </div>
            </div>
            <div className={`top-bar-right ${isCanvasMinimized ? "canvas-minimized" : ""}`}>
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
                  {!isBackendAvailable && (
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
              <div className={`workflow-select-wrap ${isWorkflowCompact ? "compact" : ""}`}>
                <label htmlFor="workflow-select" className="workflow-label">
                  Workflow
                </label>
                <select
                  id="workflow-select"
                  className="workflow-select"
                  value={workflow}
                  onChange={(e) => setWorkflow(e.target.value as "chat" | "research")}
                  onFocus={() => setIsInputFocused(true)}
                  onBlur={() => setIsInputFocused(false)}
                  disabled={isLoading}
                >
                  <option value="chat">Chat</option>
                  <option value="research">Research</option>
                </select>
              </div>
              <input
                ref={inputRef}
                type="text"
                placeholder={
                  isBackendAvailable
                    ? workflow === "research"
                      ? "Ask Nova to research..."
                      : "Ask Nova..."
                    : "⚠️ Backend not available"
                }
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onFocus={() => setIsInputFocused(true)}
                onBlur={() => setIsInputFocused(false)}
                onKeyDown={handleKeyDown}
                disabled={isLoading || !isBackendAvailable}
              />
              <button 
                className="send-btn" 
                onClick={handleSend} 
                disabled={isLoading || !input.trim() || !isBackendAvailable}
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

        <ArtifactsPanel
          artifact={selectedArtifact}
          isMinimized={isCanvasMinimized}
          onClose={() => setSelectedArtifact(null)}
          onToggleMinimize={toggleCanvas}
        />
      </div>
    </div>
  );
}