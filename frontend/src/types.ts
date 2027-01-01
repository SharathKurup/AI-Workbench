export interface Artifact {
  id?: string;
  name?: string;
  filename?: string;
  kind?: string;
  folder?: string;
  path?: string;
  created_at?: string;
  updated_at?: string;
}

/** Totals for one answer, sent by the backend when it is finished. */
export interface ReplyStats {
  model: string | null; // null when the answer did not need the model
  seconds: number;
  tokens: number;
  tokens_per_second: number | null;
  tools: string[];
}

export interface RequestInfo extends ReplyStats {
  question: string;
  steps: { label: string; seconds: number }[];
  failed?: boolean;
}

/** Response of GET /status. */
export interface BackendStatus {
  model: string;
  provider: {
    name: string; // "Ollama", or the address of the service
    available: boolean;
    loaded: boolean | null; // null when the service does not say
    problem: string | null;
  };
  current: RequestInfo | null;
  recent: RequestInfo[];
}

/** What the model is doing for the reply being written. */
export interface LiveReply {
  label: string;
  startedAt: number;
  tokens: number;
}

/** A route to draw on the map. The backend's route tool makes it, not the model. */
export interface RouteMapData {
  stops: { name: string; lat: number; lon: number }[]; // start, places on the way, destination
  line: [number, number][]; // longitude first
  distance: string;
  time: string;
  vehicle: string;
  roads: string[];
  style?: string | null; // "Scenic", or nothing for the normal route
  avoided?: string | null; // both are missing in older chats
}
