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
  context_size: number;
  ollama: { running: boolean; loaded: boolean };
  current: RequestInfo | null;
  recent: RequestInfo[];
}

/** What the model is doing for the reply being written. */
export interface LiveReply {
  label: string;
  startedAt: number;
  tokens: number;
}
