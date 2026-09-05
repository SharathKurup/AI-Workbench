"use client";

import React, { useState } from "react";

interface Session {
  session_id: string;
  title: string;
  updated_at: string;
}

interface Artifact {
  id?: string;
  name?: string;
  filename?: string;
  kind?: string;
  folder?: string;
  path?: string;
  created_at?: string;
}

interface SidebarProps {
  sessions: Session[];
  artifacts: Artifact[];
  activeSessionId: string | null;
  onSelectSession: (id: string) => void;
  onNewChat: () => void;
  onSessionDeleted?: () => void;
  onRequestDeleteSession?: (sessionId: string) => void;
  onSelectArtifact?: () => void;
  isBackendAvailable?: boolean;
}

export default function Sidebar({
  sessions,
  artifacts,
  activeSessionId,
  onSelectSession,
  onNewChat,
  onSessionDeleted,
  onRequestDeleteSession,
  onSelectArtifact,
  isBackendAvailable = true,
}: SidebarProps) {
  const [openMenuId, setOpenMenuId] = useState<string | null>(null);

  const handleDelete = async (sessionId: string) => {
    if (!isBackendAvailable) return;

    try {
      const res = await fetch("http://127.0.0.1:8000/sessions/delete", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId }),
      });

      if (!res.ok) throw new Error("Delete failed");
      setOpenMenuId(null);
      if (onSessionDeleted) onSessionDeleted();
    } catch (error) {
      console.error("Failed to delete session", error);
    }
  };

  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-icon">✦</div>
        <div className="brand-text">
          <h1>AI Workbench</h1>
          <span>System Operations</span>
        </div>
      </div>

      <button 
        className="new-chat-btn" 
        onClick={onNewChat}
        disabled={!isBackendAvailable}
        style={{ opacity: !isBackendAvailable ? 0.5 : 1 }}
      >
        <span>+</span> New Conversation
      </button>

      <div className="nav-section">
        <div className="section-title">Saved Artifacts</div>
        {!isBackendAvailable ? (
          <div className="text-xs text-red-400 px-3 py-2">
            ⚠️ Cannot load artifacts - backend unavailable
          </div>
        ) : artifacts.length === 0 ? (
          <div className="nav-item" style={{ opacity: 0.5, cursor: "default" }}>
            <div className="nav-icon-label">📁 <span>No artifacts yet</span></div>
          </div>
        ) : (
          artifacts.map((artifact) => {
            const artifactName = artifact.name || artifact.filename || "Untitled artifact";
            return (
              <div
                key={artifact.id || artifact.path || artifactName}
                className="nav-item"
                onClick={() => onSelectArtifact?.()}
                style={{ cursor: "pointer" }}
              >
                <div className="nav-icon-label">
                  <span>📄</span>
                  <span>{artifactName}</span>
                </div>
                {artifact.kind && (
                  <div className="nav-meta" style={{ textTransform: "capitalize" }}>
                    {artifact.kind}
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>

      <div className="nav-section">
        <div className="section-title">Past Conversations</div>
        {!isBackendAvailable ? (
          <div className="text-xs text-red-400 px-3 py-2">
            ⚠️ Cannot load sessions - backend unavailable
          </div>
        ) : sessions.length === 0 ? (
          <div className="text-xs text-gray-500 px-3 py-2">No sessions</div>
        ) : (
          sessions.map((session) => (
            <div
              key={session.session_id}
              className={`nav-item ${session.session_id === activeSessionId ? "active" : ""}`}
            >
              <div
                className="nav-icon-label"
                onClick={() => onSelectSession(session.session_id)}
                style={{ flex: 1, minWidth: 0 }}
              >
                <span>💬</span>
                <span>{session.title || "Untitled"}</span>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <div className="nav-meta">
                  {new Date(session.updated_at).toLocaleDateString()}
                </div>
                <div className="session-menu-wrapper">
                  <button
                    className="session-menu-btn"
                    onClick={(e) => {
                      e.stopPropagation();
                      setOpenMenuId(openMenuId === session.session_id ? null : session.session_id);
                    }}
                    aria-label={`Session options for ${session.title || "Untitled"}`}
                  >
                    ⋯
                  </button>
                  {openMenuId === session.session_id && (
                    <div className="session-menu">
                      <button
                        className="session-menu-item danger"
                        onClick={(e) => {
                          e.stopPropagation();
                          setOpenMenuId(null);
                          if (onRequestDeleteSession) onRequestDeleteSession(session.session_id);
                        }}
                      >
                        Delete
                      </button>
                    </div>
                  )}
                </div>
              </div>
            </div>
          ))
        )}
      </div>
    </aside>
  );
}