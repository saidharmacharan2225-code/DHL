import "leaflet/dist/leaflet.css";
import { Circle, CircleMarker, MapContainer, Polyline, TileLayer, Tooltip } from "react-leaflet";
import type { LatLngExpression } from "leaflet";
import type { Disruption, Hub, Leg } from "../lib/types";

// Default: OpenStreetMap standard tiles (fine for development; use your own tile service in production).
const TILE_URL = import.meta.env.VITE_MAP_TILE_URL ?? "https://tile.openstreetmap.org/{z}/{x}/{y}.png";

const MODE_COLOR: Record<string, string> = { air: "#257de0", ocean: "#00b894", road: "#f47230", rail: "#6a4ce2" };

/** Shift the destination longitude so Pacific lanes draw the short way round. */
function segment(a: Hub, b: Hub): LatLngExpression[] {
  let lon = b.lon;
  if (lon - a.lon > 180) lon -= 360;
  if (a.lon - lon > 180) lon += 360;
  return [
    [a.lat, a.lon],
    [b.lat, lon],
  ];
}

function hubColor(h: Hub) {
  if (h.disruption_severity > 0.05) return "#dc3c3d";
  if (h.congestion > 0.6) return "#f18a59";
  if (h.congestion > 0.42) return "#fbb315";
  return "#0B7A75";
}

interface Props {
  hubs: Hub[];
  disruptions?: Disruption[];
  route?: { legs: Leg[]; currentLeg: number; delivered: boolean };
  load?: Record<string, number>;
  height?: number;
  onHubClick?: (code: string) => void;
}

export default function NetworkMap({ hubs, disruptions = [], route, load = {}, height = 380, onHubClick }: Props) {
  const byCode = Object.fromEntries(hubs.map((h) => [h.code, h]));
  const routeHubs = route ? new Set(route.legs.flatMap((l) => [l.from, l.to])) : null;
  const maxLoad = Math.max(1, ...Object.values(load));
  let bounds: [number, number][] | undefined;
  if (route) {
    const pts = route.legs.flatMap((l) => segment(byCode[l.from], byCode[l.to])) as [number, number][];
    if (pts.length) bounds = pts;
  }

  return (
    <div style={{ height }} className="relative overflow-hidden rounded-b-xl">
      <MapContainer
        center={[28, 20]}
        zoom={2}
        minZoom={2}
        maxZoom={7}
        worldCopyJump
        bounds={bounds}
        boundsOptions={{ padding: [40, 40] }}
        scrollWheelZoom={false}
        style={{ height: "100%", width: "100%" }}
        attributionControl
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url={TILE_URL}
          className="sentinel-tiles"
        />
        {disruptions.filter((d) => d.active).map((d) => (
          <Circle key={`d${d.id}`} center={[d.lat, d.lon]} radius={d.radius_km * 1000} pathOptions={{ color: "#dc3c3d", weight: 1, fillColor: "#dc3c3d", fillOpacity: 0.12, dashArray: "4 4" }}>
            <Tooltip>
              <strong>{d.title}</strong>
              <br />
              Severity {Math.round(d.severity * 100)}% · {d.source}
            </Tooltip>
          </Circle>
        ))}
        {route &&
          route.legs.map((l, i) => {
            const a = byCode[l.from];
            const b = byCode[l.to];
            if (!a || !b) return null;
            const done = route.delivered || i < route.currentLeg;
            return (
              <Polyline key={i} positions={segment(a, b)} pathOptions={{ color: MODE_COLOR[l.mode], weight: i === route.currentLeg && !route.delivered ? 4 : 3, opacity: done ? 0.45 : 0.95, dashArray: done ? undefined : l.mode === "ocean" ? "2 6" : "8 6" }}>
                <Tooltip sticky>
                  {l.from} → {l.to} · {l.mode} · {l.carrier}
                </Tooltip>
              </Polyline>
            );
          })}
        {hubs.map((h) => {
          const onRoute = routeHubs?.has(h.code);
          if (routeHubs && !onRoute) {
            return <CircleMarker key={h.code} center={[h.lat, h.lon]} radius={3} pathOptions={{ color: "#8395A8", weight: 1, fillOpacity: 0.6 }} />;
          }
          const r = route ? 7 : 4 + 8 * Math.sqrt((load[h.code] ?? 0) / maxLoad);
          return (
            <CircleMarker
              key={h.code}
              center={[h.lat, h.lon]}
              radius={r}
              eventHandlers={onHubClick ? { click: () => onHubClick(h.code) } : undefined}
              pathOptions={{ color: "#ffffff", weight: 2, fillColor: hubColor(h), fillOpacity: 0.95 }}
            >
              <Tooltip direction="top" offset={[0, -4]}>
                <strong>{h.code}</strong> {h.name}
                <br />
                Congestion {Math.round(h.congestion * 100)}%{h.disruption_severity > 0.05 ? ` · disruption ${Math.round(h.disruption_severity * 100)}%` : ""}
                {load[h.code] ? (
                  <>
                    <br />
                    {load[h.code]} active shipments routed through
                  </>
                ) : null}
              </Tooltip>
            </CircleMarker>
          );
        })}
      </MapContainer>
      <div className="pointer-events-none absolute bottom-2 left-2 z-[500] flex flex-wrap gap-x-3 gap-y-1 rounded-lg bg-white/90 px-2.5 py-1.5 text-[11px] text-ink-600 shadow-base">
        {route ? (
          Object.entries(MODE_COLOR).map(([m, c]) => (
            <span key={m} className="flex items-center gap-1">
              <span className="h-0.5 w-3 rounded" style={{ background: c }} />
              {m}
            </span>
          ))
        ) : (
          <>
            <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-signal-700" />Normal</span>
            <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-status-warning" />Busy</span>
            <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-status-serious" />Congested</span>
            <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-status-critical" />Disrupted</span>
          </>
        )}
      </div>
    </div>
  );
}
