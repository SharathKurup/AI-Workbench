"use client";

import React from "react";

interface ArtifactsPanelProps {
  isMinimized: boolean;
  onToggleMinimize: (minimize: boolean) => void;
}

export default function ArtifactsPanel({ isMinimized, onToggleMinimize }: ArtifactsPanelProps) {
  return (
    <section className={`artifacts-canvas ${isMinimized ? "minimized" : ""}`}>
      <header className="canvas-header">
        <div className="canvas-title-group">
          <h3>Artifacts</h3>
          <span className="canvas-tag">Preview</span>
        </div>
        <div className="canvas-actions">
          <button className="canvas-control-btn" onClick={() => onToggleMinimize(true)}>
            Minimize Panel
          </button>
        </div>
      </header>
      <div className="canvas-body flex items-center justify-center text-gray-500 text-sm">
        <div className="text-center">
          <div className="text-3xl mb-2">📁</div>
          <p>No artifacts available</p>
          <p className="text-xs text-gray-600 mt-1">Artifacts will appear here once generated.</p>
        </div>
      </div>
    </section>
  );
}