// MapLibre draws the map in a web worker, which the browser loads as a separate
// file. Next.js does not copy it, so this does, before "npm run dev" and "build".
import { copyFile, mkdir } from "node:fs/promises";

const from = new URL("../node_modules/maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url);
const folder = new URL("../public/maplibre/", import.meta.url);

await mkdir(folder, { recursive: true });
await copyFile(from, new URL("maplibre-gl-worker.mjs", folder));
