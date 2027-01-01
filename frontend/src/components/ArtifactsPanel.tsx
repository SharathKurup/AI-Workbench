"use client";

import React, { useEffect, useState } from "react";
import dynamic from "next/dynamic";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { ENDPOINTS } from "@/config";
import type { Artifact, RouteMapData } from "@/types";

// The map library is large and works only in the browser, so load it on first use.
const RouteMap = dynamic(() => import("@/components/RouteMap"), {
  ssr: false,
  loading: () => <div className="artifact-message">Loading the map...</div>,
});

interface ArtifactsPanelProps {
  artifact: Artifact | null;
  route: RouteMapData | null; // shown instead of the artifact
  isMinimized: boolean;
  onClose: () => void;
  onToggleMinimize: (minimize: boolean) => void;
}

interface LoadedArtifact {
  key: string;
  content: string | null;
}

// Pages are written by a model, so treat them as untrusted. The sandbox lets
// scripts draw the page but gives them no access to this app, and this policy
// stops them from sending requests, for example to the backend.
const PREVIEW_POLICY =
  `<!DOCTYPE html><meta http-equiv="Content-Security-Policy" content="default-src 'none'; ` +
  `script-src 'unsafe-inline'; style-src 'unsafe-inline' https:; font-src https: data:; img-src https: data:">`;

function ArtifactContent({ filename, content }: { filename: string; content: string }) {
  if (/\.html?$/i.test(filename)) {
    return (
      <iframe
        className="artifact-frame"
        title={filename}
        sandbox="allow-scripts"
        srcDoc={PREVIEW_POLICY + content}
      />
    );
  }
  if (/\.md$/i.test(filename)) {
    return (
      <div className="artifact-text">
        <ReactMarkdown remarkPlugins={[remarkGfm]}>{content}</ReactMarkdown>
      </div>
    );
  }
  return <pre className="artifact-text">{content}</pre>;
}

export default function ArtifactsPanel({ artifact, route, isMinimized, onClose, onToggleMinimize }: ArtifactsPanelProps) {
  const [loaded, setLoaded] = useState<LoadedArtifact | null>(null);

  const id = artifact?.id;
  const filename = artifact?.filename || artifact?.name || "Untitled artifact";
  // updated_at is part of the key so a file saved again is loaded again.
  const key = `${id}:${artifact?.updated_at}`;

  useEffect(() => {
    if (!id) return;
    const controller = new AbortController();

    const load = async () => {
      try {
        const res = await fetch(ENDPOINTS.artifact(id), {
          signal: controller.signal,
        });
        if (!res.ok) throw new Error(`HTTP error: ${res.status}`);
        const data = await res.json();
        setLoaded({ key, content: data.artifact.content });
      } catch (error) {
        if (controller.signal.aborted) return;
        console.error("Failed to load artifact:", error);
        setLoaded({ key, content: null });
      }
    };
    load();

    // Ignore a slow response if another artifact is selected meanwhile.
    return () => controller.abort();
  }, [id, key]);

  const current = loaded?.key === key ? loaded : null;

  const routeName = route && `${route.stops[0].name} to ${route.stops.at(-1)?.name}`;
  const title = routeName ?? (artifact ? filename : null);

  const renderBody = () => {
    if (route) return <RouteMap route={route} />;
    if (!artifact) {
      return (
        <div className="artifact-message">
          <div className="text-3xl mb-2">📁</div>
          <p>No artifact selected</p>
          <p className="text-xs text-gray-600 mt-1">Choose a saved artifact, or ask Nova to create one.</p>
        </div>
      );
    }
    if (!current) return <div className="artifact-message">Loading...</div>;
    if (current.content === null) {
      return <div className="artifact-message">Could not load this artifact.</div>;
    }
    return <ArtifactContent filename={filename} content={current.content} />;
  };

  return (
    <section className={`artifacts-canvas ${isMinimized ? "minimized" : ""}`}>
      <header className="canvas-header">
        <div className="canvas-title-group">
          <h3 title={title ?? undefined}>{title ?? "Artifacts"}</h3>
          <span className="canvas-tag">{route ? "Map" : "Preview"}</span>
        </div>
        <div className="canvas-actions">
          {title && (
            <button className="canvas-control-btn" onClick={onClose} aria-label={`Close ${title}`}>
              Close
            </button>
          )}
          <button className="canvas-control-btn" onClick={() => onToggleMinimize(true)}>
            Minimize Panel
          </button>
        </div>
      </header>
      <div className="canvas-body">{renderBody()}</div>
    </section>
  );
}
