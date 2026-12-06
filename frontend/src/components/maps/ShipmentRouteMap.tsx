"use client";

import React, { useEffect, useRef } from "react";
import "leaflet/dist/leaflet.css";

interface Waypoint {
  lat: number;
  lon: number;
  label?: string;
}

export function ShipmentRouteMap({
  originLat,
  originLon,
  originLabel,
  destLat,
  destLon,
  destLabel,
  waypoints,
}: {
  originLat: number;
  originLon: number;
  originLabel: string;
  destLat: number;
  destLon: number;
  destLabel: string;
  waypoints?: Waypoint[];
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let map: import("leaflet").Map | null = null;
    let isMounted = true;

    async function initMap() {
      const L = (await import("leaflet")).default;
      if (!isMounted || !containerRef.current) return;

      map = L.map(containerRef.current).setView(
        [(originLat + destLat) / 2, (originLon + destLon) / 2],
        4
      );

      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "&copy; OpenStreetMap contributors",
      }).addTo(map);

      const coords: [number, number][] =
        waypoints && waypoints.length >= 2
          ? waypoints.map((w) => [w.lat, w.lon])
          : [
              [originLat, originLon],
              [destLat, destLon],
            ];

      const polyline = L.polyline(coords, {
        color: "#6D5AE6",
        weight: 3,
        dashArray: "6 6",
      }).addTo(map);

      L.circleMarker([originLat, originLon], {
        radius: 8,
        color: "#4F46E5",
        fillColor: "#6D5AE6",
        fillOpacity: 0.9,
      })
        .bindPopup(`<strong>Origin:</strong> ${originLabel}`)
        .addTo(map);

      L.circleMarker([destLat, destLon], {
        radius: 8,
        color: "#0284C7",
        fillColor: "#0EA5E9",
        fillOpacity: 0.9,
      })
        .bindPopup(`<strong>Destination:</strong> ${destLabel}`)
        .addTo(map);

      map.fitBounds(polyline.getBounds(), { padding: [30, 30] });
    }

    void initMap();
    return () => {
      isMounted = false;
      if (map) {
        map.remove();
      }
    };
  }, [originLat, originLon, originLabel, destLat, destLon, destLabel, waypoints]);

  return (
    <div
      ref={containerRef}
      className="h-72 w-full overflow-hidden rounded-xl border border-slate-200 bg-slate-100"
    />
  );
}
