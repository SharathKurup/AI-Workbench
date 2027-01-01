import type { StyleSpecification } from "maplibre-gl";
import { ENDPOINTS } from "@/config";

// The map file holds only shapes and names. This decides how they look.
// Layer names such as "transportation" come from the OpenMapTiles schema.

const MAJOR_ROADS = ["motorway", "trunk"];
const MEDIUM_ROADS = ["primary", "secondary"];
const SMALL_ROADS = ["tertiary", "minor", "service"];

type Layer = StyleSpecification["layers"][number];
type Filter = Extract<Layer, { type: "line" }>["filter"];

const roadClass = (classes: string[]): Filter => ["match", ["get", "class"], classes, true, false];
const NAME = ["coalesce", ["get", "name:en"], ["get", "name:latin"]] as never;

/** Line width that grows as the user zooms in. */
const width = (far: number, near: number) => ["interpolate", ["exponential", 1.5], ["zoom"], 6, far, 16, near] as never;

const road = (id: string, classes: string[], color: string, minzoom: number, far: number, near: number): Layer => ({
  id,
  type: "line",
  source: "map",
  "source-layer": "transportation",
  minzoom,
  filter: roadClass(classes),
  layout: { "line-cap": "round", "line-join": "round" },
  paint: { "line-color": color, "line-width": width(far, near) },
});

const place = (id: string, classes: string[], minzoom: number, size: number, color: string, font = "regular"): Layer => ({
  id,
  type: "symbol",
  source: "map",
  "source-layer": "place",
  minzoom,
  filter: roadClass(classes),
  layout: {
    "text-field": NAME,
    "text-font": [font],
    "text-size": ["interpolate", ["linear"], ["zoom"], minzoom, size, 14, size + 4],
    "text-max-width": 8,
    "symbol-sort-key": ["get", "rank"], // more important places first
  },
  paint: { "text-color": color, "text-halo-color": "#10141e", "text-halo-width": 1.4 },
});

const BACKGROUND: Layer = { id: "background", type: "background", paint: { "background-color": "#151a26" } };

/** Used when no map file has been set up: the route is still drawn. */
export const EMPTY_STYLE: StyleSpecification = { version: 8, sources: {}, layers: [BACKGROUND] };

export const MAP_STYLE: StyleSpecification = {
  version: 8,
  glyphs: ENDPOINTS.mapFonts,
  sources: {
    map: {
      type: "vector",
      url: `pmtiles://${ENDPOINTS.mapTiles}`,
      attribution:
        '<a href="https://openmaptiles.org/" target="_blank" rel="noreferrer">© OpenMapTiles</a> ' +
        '<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">© OpenStreetMap contributors</a>',
    },
  },
  layers: [
    BACKGROUND,
    {
      id: "green",
      type: "fill",
      source: "map",
      "source-layer": "landcover",
      filter: roadClass(["wood", "grass"]),
      paint: { "fill-color": "#1a2a2a", "fill-opacity": 0.6 },
    },
    {
      id: "towns",
      type: "fill",
      source: "map",
      "source-layer": "landuse",
      filter: roadClass(["residential", "commercial", "industrial"]),
      paint: { "fill-color": "#1e2433" },
    },
    { id: "water", type: "fill", source: "map", "source-layer": "water", paint: { "fill-color": "#0b2233" } },
    {
      id: "rivers",
      type: "line",
      source: "map",
      "source-layer": "waterway",
      minzoom: 8,
      paint: { "line-color": "#0f2c41", "line-width": width(0.5, 4) },
    },
    road("small-roads", SMALL_ROADS, "#2a3245", 11, 0.2, 7),
    {
      id: "railways",
      type: "line",
      source: "map",
      "source-layer": "transportation",
      minzoom: 9,
      filter: roadClass(["rail"]),
      paint: { "line-color": "#333b50", "line-width": 1, "line-dasharray": [3, 3] },
    },
    road("medium-roads", MEDIUM_ROADS, "#3a4560", 7, 0.4, 11),
    road("major-roads", MAJOR_ROADS, "#57658a", 4, 0.8, 14),
    {
      id: "state-borders",
      type: "line",
      source: "map",
      "source-layer": "boundary",
      filter: ["all", ["<=", ["get", "admin_level"], 4], ["!=", ["get", "maritime"], 1]],
      paint: { "line-color": "#4a5570", "line-width": 1, "line-dasharray": [4, 3] },
    },
    {
      id: "road-numbers",
      type: "symbol",
      source: "map",
      "source-layer": "transportation_name",
      minzoom: 7,
      filter: ["all", ["has", "ref"], roadClass([...MAJOR_ROADS, "primary"])] as Filter,
      layout: {
        "symbol-placement": "line",
        "symbol-spacing": 350,
        "text-field": ["get", "ref"],
        "text-font": ["medium"],
        "text-size": 10,
        "text-rotation-alignment": "viewport",
      },
      paint: { "text-color": "#a9b6d3", "text-halo-color": "#2b3550", "text-halo-width": 2 },
    },
    {
      id: "road-names",
      type: "symbol",
      source: "map",
      "source-layer": "transportation_name",
      minzoom: 13,
      layout: { "symbol-placement": "line", "text-field": NAME, "text-font": ["regular"], "text-size": 11 },
      paint: { "text-color": "#7f8ba6", "text-halo-color": "#10141e", "text-halo-width": 1.2 },
    },
    place("villages", ["village", "hamlet", "suburb", "neighbourhood", "quarter"], 11, 10, "#8e9ab3"),
    place("town-names", ["town"], 8, 11, "#b6c1d6"),
    place("city-names", ["city"], 3, 12, "#e2e8f0", "medium"),
  ],
};
