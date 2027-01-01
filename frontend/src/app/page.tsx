"use client";

import React, { useState, useRef, useEffect } from "react";
import ChatMessage from "@/app/ChatMessage";
import Sidebar from "@/components/Sidebar";
import ArtifactsPanel from "@/components/ArtifactsPanel";
import DeleteConfirm from "@/components/DeleteConfirm";
import LiveStatus from "@/components/LiveStatus";
import StatusPanel from "@/components/StatusPanel";
import { API_URL, ENDPOINTS } from "@/config";
import type { Artifact, LiveReply, ReplyStats, RouteMapData } from "@/types";

interface Message {
  role: "user" | "assistant";
  content: string;
  timestamp: Date;
  isStreaming?: boolean;
  stats?: ReplyStats;
  routes?: RouteMapData[];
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
  const [selectedRoute, setSelectedRoute] = useState<RouteMapData | null>(null);
  const [audioEnabled, setAudioEnabled] = useState(true);
  const [isCanvasMinimized, setIsCanvasMinimized] = useState(false);
  const [workflow, setWorkflow] = useState<"chat" | "research">("chat");
  const [isInputFocused, setIsInputFocused] = useState(false);
  const [liveReply, setLiveReply] = useState<LiveReply | null>(null);
  const [isBackendAvailable, setIsBackendAvailable] = useState(true);
  const [pendingDeleteSessionId, setPendingDeleteSessionId] = useState<string | null>(null);

  const [pendingDeleteArtifact, setPendingDeleteArtifact] = useState<Artifact | null>(null);
  const [artifactDeleteError, setArtifactDeleteError] = useState<string | null>(null);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  // Follow new text only while the user is at the bottom of the chat.
  const followChatRef = useRef(true);
  // Number of the reply being shown. Opening another chat changes it, so a reply
  // that is still arriving cannot write into that chat.
  const replyRef = useRef(0);
  // The current setting, for replies that started before it was changed.
  const audioEnabledRef = useRef(true);
  const playingAudioRef = useRef<HTMLAudioElement | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const fetchArtifacts = async (): Promise<Artifact[] | null> => {
    try {
      const res = await fetch(ENDPOINTS.artifacts);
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
        const res = await fetch(ENDPOINTS.sessions);
        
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
    if (followChatRef.current) {
      messagesEndRef.current?.scrollIntoView({ behavior: "auto" });
    }
  }, [messages]);

  // Focus input on load
  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  const handleThreadScroll = (e: React.UIEvent<HTMLDivElement>) => {
    const { scrollHeight, scrollTop, clientHeight } = e.currentTarget;
    followChatRef.current = scrollHeight - scrollTop - clientHeight < 80;
  };

  const refreshSessions = async () => {
    try {
      const res = await fetch(ENDPOINTS.sessions);
      if (res.ok) {
        const data = await res.json();
        setSessions(data.sessions || []);
      }
    } catch (error) {
      console.error("Failed to refresh sessions:", error);
    }
  };

  // Stop showing the reply in progress. The backend still finishes and saves it.
  const leaveCurrentReply = () => {
    if (isLoading) refreshSessions(); // a new chat is not in the sidebar yet
    replyRef.current += 1;
    followChatRef.current = true;
    setIsLoading(false);
    setLiveReply(null);
  };

  // Load session history
  const loadSession = async (session_id: string) => {
    if (!isBackendAvailable) {
      console.warn("Backend not available, cannot load session");
      return;
    }
    if (isLoading && session_id === sessionId) return;

    const chatPanel = document.getElementById("chatPanel");
    chatPanel?.classList.add("workspace-blurring");

    try {
      const res = await fetch(ENDPOINTS.history(session_id));
      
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
          stats: item.stats,
          routes: item.routes,
        }));
      leaveCurrentReply();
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
    leaveCurrentReply();
    inputRef.current?.focus();
  };

  const handleDeleteSession = async () => {
    if (!pendingDeleteSessionId) return;

    try {
      const res = await fetch(ENDPOINTS.deleteSession, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: pendingDeleteSessionId }),
      });

      if (!res.ok) throw new Error("Delete failed");

      setPendingDeleteSessionId(null);
      if (sessionId === pendingDeleteSessionId) {
        leaveCurrentReply();
        setMessages([]);
        setSessionId(null);
      }
      await refreshSessions();
    } catch (error) {
      console.error("Failed to delete session", error);
      setPendingDeleteSessionId(null);
    }
  };

  const handleRenameSession = async (id: string, title: string) => {
    setSessions((prev) => prev.map((s) => (s.session_id === id ? { ...s, title } : s)));
    try {
      const res = await fetch(ENDPOINTS.session(id), {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title }),
      });
      if (!res.ok) throw new Error(`HTTP error: ${res.status}`);
    } catch (error) {
      console.error("Failed to rename session:", error);
    }
    await refreshSessions(); // shows the saved title, also if renaming failed
  };

  // Ask for a better title in the background. The user can already type.
  const updateTitle = async (id: string) => {
    try {
      const res = await fetch(ENDPOINTS.sessionTitle(id), { method: "POST" });
      if (res.ok && (await res.json()).changed) await refreshSessions();
    } catch (error) {
      console.error("Failed to update the title:", error);
    }
  };

  const requestDeleteArtifact = (artifact: Artifact | null) => {
    setArtifactDeleteError(null);
    setPendingDeleteArtifact(artifact);
  };

  const handleDeleteArtifact = async () => {
    const id = pendingDeleteArtifact?.id;
    if (!id) return;
    try {
      const res = await fetch(ENDPOINTS.artifact(id), { method: "DELETE" });
      // 404 means it is already gone, which is what the user wanted.
      if (!res.ok && res.status !== 404) throw new Error(`HTTP error: ${res.status}`);
      setPendingDeleteArtifact(null);
      setSelectedArtifact((selected) => (selected?.id === id ? null : selected));
      await fetchArtifacts();
    } catch (error) {
      console.error("Failed to delete artifact:", error);
      setArtifactDeleteError("The file could not be deleted. Please try again.");
    }
  };

  const playAudio = (base64: string) => {
    if (!audioEnabledRef.current) return;
    try {
      const audioBytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
      const url = URL.createObjectURL(new Blob([audioBytes], { type: "audio/wav" }));
      const audio = new Audio(url);
      playingAudioRef.current?.pause();
      playingAudioRef.current = audio;
      audio.onended = () => URL.revokeObjectURL(url);
      audio.play().catch((e) => console.error("Audio playback error", e));
    } catch (e) {
      console.error("Audio playback error", e);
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
          content: `❌ Cannot connect to the backend server. Please make sure the server is running at ${API_URL}`,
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
    setLiveReply({ label: "Sending your message", startedAt: Date.now(), tokens: 0 });
    followChatRef.current = true;
    const replyNumber = ++replyRef.current;
    const isCurrentReply = () => replyRef.current === replyNumber;
    const updateReply = (changes: Partial<Message>) => {
      if (!isCurrentReply()) return;
      setMessages((prev) => [...prev.slice(0, -1), { ...prev[prev.length - 1], ...changes }]);
    };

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
        ? ENDPOINTS.research
        : ENDPOINTS.chatStream;

      const response = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content: userInput, session_id: sessionId, audio: audioEnabled }),
      });

      if (!response.ok) throw new Error(`HTTP error: ${response.status}`);
      if (!isCurrentReply()) return;

      if (isResearchWorkflow) {
        const data = await response.json();
        const researchResponse = data.content || "Research Endpoint invoked";
        updateReply({ content: researchResponse, isStreaming: false });
        await fetchArtifacts();
      } else {
        const newSessionId = response.headers.get("X-Session-Id");
        if (newSessionId) setSessionId(newSessionId);
        
        setIsBackendAvailable(true);

        const reader = response.body!.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        let fullContent = "";

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          if (!isCurrentReply()) {
            await reader.cancel();
            return;
          }

          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split("\n");
          buffer = lines.pop() ?? "";

          for (const line of lines) {
            if (!line.startsWith("data: ")) continue;
            const event = JSON.parse(line.slice(6));
            switch (event.type) {
              case "step":
                setLiveReply((prev) => prev && { ...prev, label: event.label });
                break;
              case "tokens":
                setLiveReply((prev) => prev && { ...prev, tokens: event.count });
                break;
              case "text":
                fullContent += event.text;
                updateReply({ content: fullContent });
                break;
              case "replace": // a check changed text that was already shown
                fullContent = event.text;
                updateReply({ content: fullContent });
                break;
              case "routes":
                updateReply({ routes: event.routes });
                break;
              case "summary":
                updateReply({ stats: event.stats, isStreaming: false });
                break;
              case "error":
                updateReply({ content: `❌ ${event.message}`, isStreaming: false });
                break;
              case "done":
                if (event.audio) playAudio(event.audio);
                break;
            }
          }
        }
        if (!isCurrentReply()) return;
        updateReply({ isStreaming: false });
        if (newSessionId) updateTitle(newSessionId);

        // Refresh sessions
        try {
          const sessionsRes = await fetch(ENDPOINTS.sessions);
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
      if (!isCurrentReply()) return;
      console.error("Request error:", error);
      setIsBackendAvailable(false);
      updateReply({
        content: `❌ Connection error. Please check if the backend server is running at ${API_URL}`,
        isStreaming: false,
      });
    } finally {
      if (isCurrentReply()) {
        setIsLoading(false);
        setLiveReply(null);
        inputRef.current?.focus();
      }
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
    setSelectedRoute(null);
    restoreCanvas();
  };

  const handleShowRoute = (route: RouteMapData) => {
    setSelectedRoute(route);
    restoreCanvas();
  };

  const isWorkflowCompact = isInputFocused;

  const toggleAudio = () => {
    const enabled = !audioEnabled;
    setAudioEnabled(enabled);
    audioEnabledRef.current = enabled;
    if (!enabled) playingAudioRef.current?.pause();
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
        onRenameSession={handleRenameSession}
        onSelectArtifact={handleArtifactSelect}
        onRequestDeleteArtifact={requestDeleteArtifact}
        isBackendAvailable={isBackendAvailable}
      />

      <div className="app-workspace">
        {pendingDeleteSessionId && (
          <DeleteConfirm
            title="Delete conversation?"
            message="This will remove the conversation and its saved session data from the workspace."
            onCancel={() => setPendingDeleteSessionId(null)}
            onConfirm={handleDeleteSession}
          />
        )}
        {pendingDeleteArtifact && (
          <DeleteConfirm
            title="Delete file?"
            message={`This permanently deletes ${pendingDeleteArtifact.filename || "the file"} from the workspace folder.`}
            error={artifactDeleteError}
            onCancel={() => requestDeleteArtifact(null)}
            onConfirm={handleDeleteArtifact}
          />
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
              <StatusPanel
                isBackendAvailable={isBackendAvailable}
                isWorking={isLoading}
                onBackendAvailable={setIsBackendAvailable}
              />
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

          <div className="conversation-thread" onScroll={handleThreadScroll}>
            {messages.length === 0 && !isLoading && (
              <div className="h-full flex items-center justify-center">
                <div className="text-center text-gray-500">
                  <div className="text-4xl mb-2">💬</div>
                  <p className="text-sm">Send a message to start</p>
                  <p className="text-xs text-gray-600 mt-2">Press Enter to send</p>
                  {!isBackendAvailable && (
                    <p className="text-xs text-red-400 mt-4">
                      ⚠️ Cannot connect to backend server. Please start the server at {API_URL}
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
                stats={msg.stats}
                routes={msg.routes}
                onShowRoute={handleShowRoute}
                showAvatar={idx === 0 || messages[idx - 1]?.role !== msg.role}
                isConsecutive={idx > 0 && messages[idx - 1]?.role === msg.role}
              />
            ))}

            {liveReply && (
              <LiveStatus
                key={liveReply.startedAt}
                reply={liveReply}
                hasText={Boolean(messages.at(-1)?.content)}
              />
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
          route={selectedRoute}
          isMinimized={isCanvasMinimized}
          onClose={() => (selectedRoute ? setSelectedRoute(null) : setSelectedArtifact(null))}
          onToggleMinimize={toggleCanvas}
        />
      </div>
    </div>
  );
}