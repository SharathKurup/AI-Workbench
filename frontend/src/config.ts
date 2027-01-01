/**
 * Where the backend is, and the path of every endpoint the app calls.
 *
 * To use another backend, set NEXT_PUBLIC_API_URL in `frontend/.env.local`.
 * Next.js copies the value into the code when it builds, so restart `npm run dev`
 * or run `npm run build` again after changing it.
 */
export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");

export const ENDPOINTS = {
  chatStream: `${API_URL}/chat/stream`,
  research: `${API_URL}/research`,
  status: `${API_URL}/status`,
  sessions: `${API_URL}/sessions`,
  deleteSession: `${API_URL}/sessions/delete`,
  session: (id: string) => `${API_URL}/sessions/${encodeURIComponent(id)}`,
  sessionTitle: (id: string) => `${API_URL}/sessions/${encodeURIComponent(id)}/title`,
  history: (sessionId: string) => `${API_URL}/history?session_id=${encodeURIComponent(sessionId)}`,
  mapTiles: `${API_URL}/map/tiles`,
  mapFonts: `${API_URL}/map/fonts/{fontstack}/{range}.pbf`, // MapLibre fills in the braces
  artifacts: `${API_URL}/artifacts`,
  artifact: (id: string) => `${API_URL}/artifacts/${encodeURIComponent(id)}`,
};
