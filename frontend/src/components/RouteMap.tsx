"use client";

import { useEffect, useRef, useState } from "react";
import {
  AttributionControl,
  FullscreenControl,
  LngLatBounds,
  Map as MapView,
  Marker,
  NavigationControl,
  ScaleControl,
  addProtocol,
  setWorkerUrl,
} from "maplibre-gl";
import { Protocol } from "pmtiles";
import "maplibre-gl/dist/maplibre-gl.css";
import { ENDPOINTS } from "@/config";
import { EMPTY_STYLE, MAP_STYLE } from "@/mapStyle";
import type { RouteMapData } from "@/types";

// "pmtiles://" addresses read small parts of the one large map file.
addProtocol("pmtiles", new Protocol().tile);
setWorkerUrl("/maplibre/maplibre-gl-worker.mjs"); // see scripts/copy-map-worker.mjs

async function mapFileExists(signal: AbortSignal): Promise<boolean> {
  const res = await fetch(ENDPOINTS.mapTiles, { headers: { Range: "bytes=0-0" }, signal });
  return res.ok;
}

function addStop(map: MapView, stop: RouteMapData["stops"][number], kind: "start" | "via" | "end", isOnRight: boolean) {
  const element = document.createElement("div");
  // A name on the right half goes to the left of its dot, so the edge does not cut it off.
  element.className = `route-stop ${kind} ${isOnRight ? "name-left" : ""}`;
  const name = document.createElement("span");
  name.textContent = stop.name; // names come from the map data, so never add them as HTML
  element.append(name);
  new Marker({ element }).setLngLat([stop.lon, stop.lat]).addTo(map);
}

function drawRoute(map: MapView, route: RouteMapData) {
  map.addSource("route", {
    type: "geojson",
    data: { type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: route.line } },
  });
  // Below the names, so that they stay readable.
  const firstName = map.getStyle().layers.find((layer) => layer.type === "symbol")?.id;
  const layout = { "line-cap": "round", "line-join": "round" } as const;
  map.addLayer(
    { id: "route-glow", type: "line", source: "route", layout, paint: { "line-color": "#00e5ff", "line-width": 11, "line-opacity": 0.2 } },
    firstName,
  );
  map.addLayer(
    { id: "route-line", type: "line", source: "route", layout, paint: { "line-color": "#00e5ff", "line-width": 4 } },
    firstName,
  );
}

/** The route on the offline map. Nothing is requested from the internet. */
export default function RouteMap({ route }: { route: RouteMapData }) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    const controller = new AbortController();
    let map: MapView | null = null;

    const show = async () => {
      let hasMap = false;
      try {
        hasMap = await mapFileExists(controller.signal);
      } catch {
        // The backend is not reachable. The route can still be drawn.
      }
      if (controller.signal.aborted) return;
      setProblem(hasMap ? null : "No background map has been set up yet. See docs/map-view.md.");

      // The map keeps the whole route in view, so its middle is the middle of the screen.
      const bounds = route.line.reduce((area, point) => area.extend(point), new LngLatBounds());
      const middle = bounds.getCenter().lng;
      try {
        map = new MapView({
          container,
          style: hasMap ? MAP_STYLE : EMPTY_STYLE,
          bounds,
          fitBoundsOptions: { padding: 48, maxZoom: 14 },
          attributionControl: false, // added below, folded
          maxZoom: 17,
        });
      } catch (error) {
        console.error("Failed to start the map:", error);
        setProblem("This browser could not draw the map. It needs WebGL.");
        return;
      }
      const shown = map;
      shown.addControl(new NavigationControl(), "top-right");
      shown.addControl(new FullscreenControl(), "top-right");
      shown.addControl(new ScaleControl());
      shown.addControl(new AttributionControl({ compact: true }));
      shown.on("error", (event) => console.error("Map problem:", event.error));
      shown.once("load", () => drawRoute(shown, route));
      route.stops.forEach((stop, i) =>
        addStop(shown, stop, i === 0 ? "start" : i === route.stops.length - 1 ? "end" : "via", stop.lon > middle),
      );
    };
    show();

    return () => {
      controller.abort();
      map?.remove();
    };
  }, [route]);

  const via = route.stops.slice(1, -1).map((stop) => stop.name);
  return (
    <div className="map-view-blueprint">
      <div className="route-map" ref={containerRef} />
      <div className="map-metadata-drawer">
        {problem && <p className="route-map-problem">{problem}</p>}
        <div className="meta-row"><span>Distance</span><span>{route.distance}</span></div>
        <div className="meta-row"><span>Time by {route.vehicle}, without breaks</span><span>{route.time}</span></div>
        {route.style && <div className="meta-row"><span>Route</span><span>{route.style}</span></div>}
        {via.length > 0 && <div className="meta-row"><span>Via</span><span>{via.join(", ")}</span></div>}
        {route.roads.length > 0 && <div className="meta-row"><span>Main roads</span><span>{route.roads.join(", ")}</span></div>}
        {route.avoided && <div className="meta-row"><span>Avoided</span><span>{route.avoided}</span></div>}
      </div>
    </div>
  );
}
