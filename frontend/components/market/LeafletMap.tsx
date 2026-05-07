"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import {
  MapContainer,
  TileLayer,
  CircleMarker,
  Popup,
  Circle,
  useMap,
} from "react-leaflet";
import MarkerClusterGroup from "react-leaflet-cluster";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

const BU_COLORS: Record<string, string> = {
  pharma: "#1E40AF",
  hpc: "#7C3AED",
  ff: "#D97706",
};

const COMPANY_TYPE_COLORS: Record<string, string> = {
  distributor: "#059669",   // green
  competitor: "#EA580C",    // orange
  trader: "#0891B2",        // teal
  cmo: "#DB2777",           // pink
  brand_owner: "#C026D3",   // magenta — H&PC parents
  manufacturer: "#1E40AF",  // blue
  unknown: "#64748B",       // slate
};

const COMPANY_TYPE_LABELS: Record<string, string> = {
  distributor: "Distributor",
  competitor: "Competitor",
  trader: "Trader",
  cmo: "CMO",
  brand_owner: "H&PC Parent",
  manufacturer: "Manufacturer",
};

interface Facility {
  id: string;
  name: string;
  city: string | null;
  state_province: string | null;
  country: string | null;
  latitude: number | null;
  longitude: number | null;
  _company: {
    id: string;
    name: string;
    verticals: string[] | null;
    company_type?: string | null;
    relationship_type?: string | null;
  };
}

// Legend component overlaid bottom-right on the map.
function MapLegend({ showDots, showReps }: { showDots: boolean; showReps: boolean }) {
  const facilityRows = showDots
    ? Object.entries(COMPANY_TYPE_LABELS).map(([key, label]) => ({
        color: COMPANY_TYPE_COLORS[key],
        label,
      }))
    : [];
  const buRows = Object.entries(BU_COLORS).map(([k, v]) => ({
    color: v,
    label: k === "ff" ? "F&F" : k.toUpperCase(),
  }));

  return (
    <div
      className="leaflet-bottom leaflet-right"
      style={{ pointerEvents: "auto", marginBottom: 24, marginRight: 12 }}
    >
      <div
        className="leaflet-control"
        style={{
          background: "rgba(255,255,255,0.95)",
          color: "#111827",
          padding: "8px 10px",
          borderRadius: 6,
          fontSize: 11,
          lineHeight: 1.5,
          boxShadow: "0 1px 4px rgba(0,0,0,0.15)",
          maxWidth: 200,
        }}
      >
        {showDots && facilityRows.length > 0 && (
          <>
            <div style={{ fontWeight: 700, marginBottom: 4 }}>Facilities</div>
            {facilityRows.map((r) => (
              <div key={r.label} style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <span
                  style={{
                    width: 10,
                    height: 10,
                    borderRadius: "50%",
                    background: r.color,
                    border: "1px solid #fff",
                    boxShadow: "0 0 0 1px rgba(0,0,0,0.15)",
                  }}
                />
                <span>{r.label}</span>
              </div>
            ))}
          </>
        )}
        {showReps && (
          <>
            <div style={{ fontWeight: 700, margin: "8px 0 4px" }}>RA business unit</div>
            {buRows.map((r) => (
              <div key={r.label} style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <span
                  style={{
                    width: 10,
                    height: 10,
                    borderRadius: "50%",
                    background: r.color,
                    border: "1px solid #fff",
                    boxShadow: "0 0 0 1px rgba(0,0,0,0.15)",
                  }}
                />
                <span>{r.label}</span>
              </div>
            ))}
          </>
        )}
      </div>
    </div>
  );
}

interface MapRA {
  id: string;
  full_name: string;
  job_title: string | null;
  company_name: string | null;
  company_type: string;
  verticals: string[];
  latitude: number | null;
  longitude: number | null;
  city: string | null;
  state: string | null;
  linkedin_url: string | null;
  mobile_number: string | null;
  seniority_level: string | null;
  title_score: number;
  final_score: number;
}

// Heatmap layer component — dynamically loads leaflet.heat client-side
function HeatmapLayer({ points, gradient }: { points: [number, number, number][]; gradient?: any }) {
  const map = useMap();
  const heatRef = useRef<any>(null);

  useEffect(() => {
    if (!points.length) return;

    let cancelled = false;

    (async () => {
      try {
        // Dynamic import ensures leaflet.heat loads client-side and patches L
        await import("leaflet.heat");
        if (cancelled) return;

        // After import, L.heatLayer should exist
        const heat = (L as any).heatLayer(points, {
          radius: 25,
          blur: 15,
          maxZoom: 10,
          max: 1.0,
          gradient: gradient || {
            0.2: "#313695",
            0.4: "#4575B4",
            0.6: "#FEE090",
            0.8: "#F46D43",
            1.0: "#A50026",
          },
        });
        heat.addTo(map);
        heatRef.current = heat;
      } catch (err) {
        console.warn("leaflet.heat failed to load, skipping heatmap:", err);
      }
    })();

    return () => {
      cancelled = true;
      if (heatRef.current) {
        map.removeLayer(heatRef.current);
        heatRef.current = null;
      }
    };
  }, [map, points]);

  return null;
}

export default function LeafletMap({
  facilities,
  reps = [],
  onMarkerClick,
  onRepClick,
  showHeatmap = true,
  showDots = false,
  showReps = true,
  selectedRepId,
  radiusCenter,
  radiusKm = 321.869,
  raPoints,
  showRaHeatmap = false,
  hubs,
  hubRadiusKm,
}: {
  facilities: Facility[];
  reps?: MapRA[];
  onMarkerClick: (company: any) => void;
  onRepClick?: (rep: MapRA) => void;
  showHeatmap?: boolean;
  showDots?: boolean;
  showReps?: boolean;
  selectedRepId?: string | null;
  radiusCenter?: [number, number] | null;
  radiusKm?: number;
  raPoints?: [number, number, number][];
  showRaHeatmap?: boolean;
  /** Coverage-plan hubs: each renders an orange marker + dashed radius ring. */
  hubs?: {
    lat: number;
    lng: number;
    covered_count: number;
    city?: string | null;
    state_province?: string | null;
    country?: string | null;
  }[];
  /** Service radius for the hub rings (km). Defaults to whatever radiusKm is. */
  hubRadiusKm?: number;
}) {
  const validFacilities = facilities.filter(
    (f) => f.latitude && f.longitude && f.latitude !== 0 && f.longitude !== 0
  );

  const validReps = reps.filter(
    (r) => r.latitude && r.longitude && r.latitude !== 0 && r.longitude !== 0
  );

  // Build heatmap points: [lat, lng, intensity]
  const heatPoints: [number, number, number][] = validFacilities.map((f) => [
    f.latitude!,
    f.longitude!,
    0.5,
  ]);

  return (
    <MapContainer
      center={[39, -98] as [number, number]}
      zoom={4}
      style={{ height: "100%", width: "100%" }}
      maxBounds={[[-85, -180], [85, 180]]}
      maxBoundsViscosity={1.0}
      minZoom={2}
    >
      <TileLayer
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
      />

      {/* Legend overlay (bottom-right) */}
      <MapLegend showDots={showDots} showReps={showReps} />

      {/* Layer 1: Customer heatmap */}
      {showHeatmap && heatPoints.length > 0 && (
        <HeatmapLayer points={heatPoints} />
      )}

      {/* Layer 1b: RA density heatmap */}
      {showRaHeatmap && raPoints && raPoints.length > 0 && (
        <HeatmapLayer
          points={raPoints}
          gradient={{ 0.2: "#1e293b", 0.4: "#0e7490", 0.6: "#22d3ee", 0.8: "#a5f3fc", 1.0: "#ffffff" }}
        />
      )}

      {/* Layer 2: Customer facility dots (with clustering) */}
      {showDots && (
        <MarkerClusterGroup
          chunkedLoading
          maxClusterRadius={50}
          spiderfyOnMaxZoom
          showCoverageOnHover={false}
        >
          {validFacilities.map((f) => {
            // Color priority: company_type (more specific) > vertical (BU) > unknown
            const ct = f._company?.company_type;
            const color =
              (ct && COMPANY_TYPE_COLORS[ct]) ||
              BU_COLORS[(f._company?.verticals || [])[0]] ||
              "#64748b";
            return (
              <CircleMarker
                key={f.id}
                center={[f.latitude!, f.longitude!]}
                radius={5}
                pathOptions={{
                  color: "#fff",
                  weight: 1,
                  fillColor: color,
                  fillOpacity: 0.75,
                }}
                eventHandlers={{
                  click: () => onMarkerClick(f._company),
                }}
              >
                <Popup>
                  <div style={{ fontFamily: "inherit", minWidth: 180 }}>
                    <div style={{ fontWeight: 600, fontSize: 13, color: "#111827" }}>
                      {f._company?.name}
                    </div>
                    <div style={{ fontSize: 11, color: "#6b7280", marginTop: 2 }}>
                      {[f.city, f.state_province, f.country].filter(Boolean).join(", ")}
                    </div>
                  </div>
                </Popup>
              </CircleMarker>
            );
          })}
        </MarkerClusterGroup>
      )}

      {/* 200mi radius circle for selected RA */}
      {radiusCenter && (
        <Circle
          center={radiusCenter}
          radius={radiusKm * 1000}
          pathOptions={{
            color: "#3B82F6",
            weight: 2,
            fillColor: "#3B82F6",
            fillOpacity: 0.08,
            dashArray: "8 4",
          }}
        />
      )}

      {/* Layer 2.5: Coverage-plan hubs (proposed RA hire locations) */}
      {hubs && hubs.map((h, i) => (
        <Circle
          key={`hub-ring-${i}`}
          center={[h.lat, h.lng]}
          radius={(hubRadiusKm || radiusKm) * 1000}
          pathOptions={{
            color: "#F97316",
            weight: 1.5,
            fillColor: "#F97316",
            fillOpacity: 0.06,
            dashArray: "4 4",
          }}
        />
      ))}
      {hubs && hubs.map((h, i) => (
        <CircleMarker
          key={`hub-marker-${i}`}
          center={[h.lat, h.lng]}
          radius={Math.min(14, 6 + Math.log2(Math.max(h.covered_count, 1)))}
          pathOptions={{
            color: "#FFFFFF",
            weight: 2,
            fillColor: "#F97316",
            fillOpacity: 0.95,
          }}
        >
          <Popup>
            <div style={{ fontFamily: "inherit", minWidth: 180 }}>
              <div style={{ fontWeight: 700, fontSize: 13, color: "#111827" }}>
                Proposed RA hub #{i + 1}
              </div>
              {(h.city || h.state_province) && (
                <div style={{ fontSize: 11, color: "#6b7280", marginTop: 1 }}>
                  {[h.city, h.state_province, h.country].filter(Boolean).join(", ")}
                </div>
              )}
              <div style={{ fontSize: 11, color: "#374151", marginTop: 4 }}>
                Covers <b>{h.covered_count}</b> customer facilities within{" "}
                {Math.round((hubRadiusKm || radiusKm) / 1.60934)} mi
              </div>
            </div>
          </Popup>
        </CircleMarker>
      ))}

      {/* Layer 3: RA markers */}
      {showReps &&
        validReps.map((r) => {
          const isSelected = selectedRepId === r.id;
          const color = COMPANY_TYPE_COLORS[r.company_type] || "#64748B";
          return (
            <CircleMarker
              key={r.id}
              center={[r.latitude!, r.longitude!]}
              radius={isSelected ? 10 : 7}
              pathOptions={{
                color: isSelected ? "#1D4ED8" : "#fff",
                weight: isSelected ? 3 : 2,
                fillColor: color,
                fillOpacity: 0.95,
              }}
              eventHandlers={{
                click: () => onRepClick?.(r),
              }}
            >
              <Popup>
                <div style={{ fontFamily: "inherit", minWidth: 220 }}>
                  <div style={{ fontWeight: 700, fontSize: 14, color: "#111827" }}>
                    {r.full_name}
                  </div>
                  <div style={{ fontSize: 12, color: "#374151", marginTop: 2 }}>
                    {r.job_title}
                  </div>
                  <div style={{ fontSize: 11, color: "#6b7280", marginTop: 2 }}>
                    {r.company_name}
                    <span
                      style={{
                        marginLeft: 6,
                        padding: "1px 6px",
                        borderRadius: 4,
                        backgroundColor: color + "22",
                        color: color,
                        fontSize: 10,
                        fontWeight: 600,
                      }}
                    >
                      {r.company_type}
                    </span>
                  </div>
                  <div style={{ fontSize: 11, color: "#9ca3af", marginTop: 2 }}>
                    {[r.city, r.state].filter(Boolean).join(", ")}
                  </div>
                  {r.verticals?.length > 0 && (
                    <div style={{ marginTop: 4, display: "flex", gap: 4 }}>
                      {r.verticals.map((v) => (
                        <span
                          key={v}
                          style={{
                            padding: "1px 6px",
                            borderRadius: 4,
                            backgroundColor: (BU_COLORS[v] || "#64748b") + "22",
                            color: BU_COLORS[v] || "#64748b",
                            fontSize: 10,
                            fontWeight: 600,
                          }}
                        >
                          {v === "ff" ? "F&F" : v.toUpperCase()}
                        </span>
                      ))}
                    </div>
                  )}
                  {r.linkedin_url && (
                    <a
                      href={r.linkedin_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      style={{
                        display: "inline-block",
                        marginTop: 6,
                        padding: "3px 10px",
                        backgroundColor: "#0A66C2",
                        color: "#fff",
                        borderRadius: 4,
                        fontSize: 11,
                        fontWeight: 600,
                        textDecoration: "none",
                      }}
                    >
                      Connect on LinkedIn
                    </a>
                  )}
                  <div style={{ fontSize: 10, color: "#d1d5db", marginTop: 4 }}>
                    Score: {r.final_score}
                  </div>
                </div>
              </Popup>
            </CircleMarker>
          );
        })}
    </MapContainer>
  );
}
