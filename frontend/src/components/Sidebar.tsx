"use client";

import React from "react";

interface Session {
  session_id: string;
  title: string;
  updated_at: string;
}

interface SidebarProps {
  sessions: Session[];
  activeSessionId: string | null;
  onSelectSession: (id: string) => void;
  onNewChat: () => void;
  isBackendAvailable?: boolean;
}

export default function Sidebar({
  sessions,
  activeSessionId,
  onSelectSession,
  onNewChat,
  isBackendAvailable = true,
}: SidebarProps) {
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
        <div className="nav-item" style={{ opacity: 0.5, cursor: "default" }}>
          <div className="nav-icon-label">📁 <span>No artifacts yet</span></div>
        </div>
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
              onClick={() => onSelectSession(session.session_id)}
            >
              <div className="nav-icon-label">
                <span>💬</span>
                <span>{session.title || "Untitled"}</span>
              </div>
              <div className="nav-meta">
                {new Date(session.updated_at).toLocaleDateString()}
              </div>
            </div>
          ))
        )}
      </div>
    </aside>
  );
}