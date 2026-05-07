"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import dynamic from "next/dynamic";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { VERTICALS, VERTICAL_LABELS } from "@/lib/market-types";
import { useAuth } from "@/components/auth/AuthProvider";
import {
  Factory,
  FlaskConical,
  Globe,
  Loader2,
  MapPin,
  Shield,
  Target,
  X,
} from "lucide-react";

const LeafletMap = dynamic(() => import("@/components/market/LeafletMap"), {
  ssr: false,
  loading: () => (
    <div
      className="flex items-center justify-center h-full"
      style={{ color: "var(--text-muted)" }}
    >
      Loading map...
    </div>
  ),
});

export default function MarketMapPage() {
  const router = useRouter();
  const { getScopes } = useAuth();
  const marketScopes = getScopes("market", "view");
  const isAdmin = marketScopes === null;
  const allowedVerticals = isAdmin
    ? ([...VERTICALS] as string[])
    : (marketScopes ?? []);
  const lockedVertical =
    !isAdmin && allowedVerticals.length === 1 ? allowedVerticals[0] : null;

  const [verticalFilter, setVerticalFilter] = useState<string>(lockedVertical ?? "");
  const [typesFilter, setTypesFilter] = useState<string[]>([]);

  useEffect(() => {
    if (lockedVertical && verticalFilter !== lockedVertical) {
      setVerticalFilter(lockedVertical);
    } else if (!isAdmin && verticalFilter && !allowedVerticals.includes(verticalFilter)) {
      setVerticalFilter(allowedVerticals[0] ?? "");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isAdmin, allowedVerticals.join(","), lockedVertical]);
  const [typesOpen, setTypesOpen] = useState(false);
  const [contactedFilter, setContactedFilter] = useState<"all" | "contacted" | "not_contacted">("all");

  const [facilities, setFacilities] = useState<any[]>([]);
  const [reps, setReps] = useState<any[]>([]);

  const [showHeatmap, setShowHeatmap] = useState(true);
  const [showDots, setShowDots] = useState(false);
  const [showReps, setShowReps] = useState(true);
  const [showRaHeatmap, setShowRaHeatmap] = useState(false);

  // Side-panel selection: facility-click → company detail (with facilities,
  // chemistry, licenses sub-resources); RA-click → rep detail.
  const [selected, setSelected] = useState<
    | {
        kind: "company";
        id: string;
        data: any | null;
        facilitiesData: any[] | null;
        chemEdges: any[] | null;
        licenses: any[] | null;
        loading: boolean;
      }
    | { kind: "ra"; id: string; data: any; loading: boolean }
    | null
  >(null);

  // Coverage-plan state. radiusMiles drives both the selected-RA circle and the
  // hub-suggestion endpoint; the user adjusts it once and both layers reflect it.
  const [radiusMiles, setRadiusMiles] = useState(100);
  const [planMode, setPlanMode] = useState(false);
  const [planCountry, setPlanCountry] = useState("USA");
  const [coveragePlan, setCoveragePlan] = useState<any>(null);
  const [planLoading, setPlanLoading] = useState(false);

  const radiusKm = radiusMiles * 1.609344;

  const runCoveragePlan = useCallback(async () => {
    setPlanLoading(true);
    try {
      const params = new URLSearchParams({
        radius_km: String(radiusKm.toFixed(2)),
      });
      if (planCountry) params.set("country", planCountry);
      const r = await api.get(`/api/market/coverage/plan?${params.toString()}`);
      if (r.ok) setCoveragePlan(await r.json());
    } finally {
      setPlanLoading(false);
    }
  }, [planCountry, radiusKm]);

  // Auto-run / re-run plan when entering plan mode or its inputs change.
  useEffect(() => {
    if (planMode) runCoveragePlan();
    else setCoveragePlan(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [planMode, planCountry, radiusMiles]);

  async function onFacilityClick(company: any) {
    if (!company?.id) return;
    setSelected({
      kind: "company",
      id: company.id,
      data: null,
      facilitiesData: null,
      chemEdges: null,
      licenses: null,
      loading: true,
    });
    const [detailR, facR, chemR, licR] = await Promise.all([
      api.get(`/api/market/companies/${company.id}`),
      api.get(`/api/market/companies/${company.id}/facilities`),
      api.get(`/api/market/companies/${company.id}/chemistry-edges`),
      api.get(`/api/market/companies/${company.id}/licenses`),
    ]);
    const data = detailR.ok ? await detailR.json() : null;
    const facilitiesData = facR.ok ? await facR.json() : [];
    const chemEdges = chemR.ok ? await chemR.json() : [];
    const licenses = licR.ok ? await licR.json() : [];
    setSelected((curr) =>
      curr && curr.kind === "company" && curr.id === company.id
        ? {
            kind: "company",
            id: company.id,
            data,
            facilitiesData,
            chemEdges,
            licenses,
            loading: false,
          }
        : curr
    );
  }

  function onRaClick(rep: any) {
    if (!rep?.id) return;
    setSelected({ kind: "ra", id: rep.id, data: rep, loading: false });
  }

  useEffect(() => {
    const params = new URLSearchParams();
    if (verticalFilter) params.set("vertical", verticalFilter);
    if (typesFilter.length > 0) params.set("types", typesFilter.join(","));
    if (contactedFilter === "contacted") params.set("contacted", "true");
    else if (contactedFilter === "not_contacted") params.set("contacted", "false");

    Promise.all([
      api.get(`/api/market/facilities/map?${params.toString()}`).then(async (r) =>
        r.ok ? setFacilities(await r.json()) : null
      ),
      api
        .get(`/api/market/reps/map${verticalFilter ? `?vertical=${verticalFilter}` : ""}`)
        .then(async (r) => (r.ok ? setReps(await r.json()) : null)),
    ]).catch(() => {});
  }, [verticalFilter, typesFilter, contactedFilter]);

  const raPoints: [number, number, number][] = (reps || [])
    .filter((r) => r.latitude && r.longitude)
    .map((r) => [Number(r.latitude), Number(r.longitude), 1]);

  const layerToggles = [
    { key: "heatmap", label: "Heatmap", state: showHeatmap, set: setShowHeatmap, color: "#EF4444" },
    { key: "dots", label: "Facilities", state: showDots, set: setShowDots, color: "#3B82F6" },
    { key: "reps", label: "RA Contacts", state: showReps, set: setShowReps, color: "#059669" },
    {
      key: "ra_heatmap",
      label: "RA Heatmap",
      state: showRaHeatmap,
      set: setShowRaHeatmap,
      color: "#0e7490",
    },
  ];

  return (
    <div className="h-[calc(100vh-96px)] flex flex-col overflow-hidden">
      <PageHeader
        title="Market Map"
        subtitle={`${facilities.length.toLocaleString()} facilities · ${reps.length.toLocaleString()} RAs`}
        breadcrumbs={[{ label: "Market Intelligence", href: "/market" }, { label: "Map" }]}
      />

      {/* Compact filter + layer toggle bar */}
      <div
        className="flex items-center gap-3 flex-wrap py-2 px-1 mb-2 border-b text-xs"
        style={{ borderColor: "var(--border-primary)" }}
      >
        <select
          value={verticalFilter}
          onChange={(e) => setVerticalFilter(e.target.value)}
          disabled={!!lockedVertical}
          className="px-2 py-1 rounded border"
          style={{
            backgroundColor: "var(--bg-elevated)",
            borderColor: "var(--border-primary)",
            opacity: lockedVertical ? 0.6 : 1,
            cursor: lockedVertical ? "not-allowed" : "pointer",
          }}
        >
          {isAdmin && <option value="">All BUs</option>}
          {VERTICALS.filter((v) => isAdmin || allowedVerticals.includes(v)).map((v) => (
            <option key={v} value={v}>
              {VERTICAL_LABELS[v] || v}
            </option>
          ))}
        </select>

        {/* Type — multi-select checkbox dropdown */}
        <div className="relative">
          <button
            onClick={() => setTypesOpen((v) => !v)}
            className="px-2 py-1 rounded border flex items-center gap-2 min-w-[130px] justify-between"
            style={{
              backgroundColor: "var(--bg-elevated)",
              borderColor: "var(--border-primary)",
              color: typesFilter.length > 0 ? "var(--text-primary)" : "var(--text-muted)",
            }}
          >
            <span>{typesFilter.length === 0 ? "All types" : `${typesFilter.length} selected`}</span>
            <span style={{ fontSize: 9 }}>▾</span>
          </button>
          {typesOpen && (
            <>
              <div onClick={() => setTypesOpen(false)} style={{ position: "fixed", inset: 0, zIndex: 9998 }} />
              <div
                className="absolute mt-1 rounded-lg border shadow-lg p-2"
                style={{ background: "#fff", borderColor: "#e5e7eb", minWidth: 200, zIndex: 9999 }}
              >
                {[
                  { value: "prospect", label: "Prospect" },
                  { value: "competitor", label: "Competitor" },
                  { value: "distributor", label: "Distributor" },
                  { value: "trader", label: "Trader" },
                  { value: "cmo", label: "CMO" },
                  { value: "brand_owner", label: "H&PC Parent" },
                  { value: "manufacturer", label: "Manufacturer" },
                ].map((opt) => {
                  const checked = typesFilter.includes(opt.value);
                  return (
                    <label
                      key={opt.value}
                      className="flex items-center gap-2 px-2 py-1.5 rounded cursor-pointer hover:bg-gray-100 text-xs"
                      style={{ color: "#111827" }}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() =>
                          setTypesFilter((curr) =>
                            checked ? curr.filter((v) => v !== opt.value) : [...curr, opt.value]
                          )
                        }
                      />
                      <span>{opt.label}</span>
                    </label>
                  );
                })}
                {typesFilter.length > 0 && (
                  <button
                    onClick={() => setTypesFilter([])}
                    className="w-full text-left px-2 py-1 mt-1 text-xs border-t"
                    style={{ color: "#dc2626", borderColor: "#e5e7eb" }}
                  >
                    Clear types
                  </button>
                )}
              </div>
            </>
          )}
        </div>

        <div className="flex items-center gap-1">
          {(["all", "contacted", "not_contacted"] as const).map((opt) => (
            <button
              key={opt}
              onClick={() => setContactedFilter(opt)}
              className="px-2 py-1 rounded text-xs font-medium"
              style={{
                backgroundColor:
                  contactedFilter === opt ? "var(--accent)" : "var(--bg-elevated)",
                color: contactedFilter === opt ? "#fff" : "var(--text-muted)",
              }}
            >
              {opt === "all" ? "All" : opt === "contacted" ? "Contacted" : "Not contacted"}
            </button>
          ))}
        </div>

        <button
          onClick={() => {
            setSelected(null);
            setPlanMode((v) => !v);
          }}
          className="flex items-center gap-1.5 px-2 py-1 rounded text-xs font-medium border"
          style={{
            background: planMode ? "#F97316" : "var(--bg-elevated)",
            color: planMode ? "#fff" : "var(--text-primary)",
            borderColor: planMode ? "#F97316" : "var(--border-primary)",
          }}
          title="Compute the minimum number of RAs needed to service every customer in a region within a chosen radius"
        >
          <Target size={12} />
          {planMode ? "Plan: ON" : "Plan Coverage"}
        </button>

        <div className="flex items-center gap-1 ml-auto">
          {layerToggles.map((t) => (
            <button
              key={t.key}
              onClick={() => t.set(!t.state)}
              className="flex items-center gap-1.5 px-2 py-1 rounded text-xs font-medium"
              style={{
                backgroundColor: t.state ? t.color : "var(--bg-elevated)",
                color: t.state ? "#fff" : "var(--text-muted)",
              }}
            >
              <span
                style={{
                  width: 8,
                  height: 8,
                  borderRadius: "50%",
                  background: t.state ? "#fff" : t.color,
                }}
              />
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {/* Full-height map area — flex-1 + min-h-0 ensures the leaflet container fills the rest */}
      <div className="flex-1 min-h-0 relative">
        <LeafletMap
          facilities={facilities}
          reps={reps}
          onMarkerClick={onFacilityClick}
          onRepClick={onRaClick}
          showHeatmap={showHeatmap}
          showDots={showDots}
          showReps={showReps}
          raPoints={raPoints}
          showRaHeatmap={showRaHeatmap}
          selectedRepId={selected?.kind === "ra" ? selected.id : null}
          radiusCenter={
            selected?.kind === "ra" && selected.data?.latitude && selected.data?.longitude
              ? [Number(selected.data.latitude), Number(selected.data.longitude)]
              : null
          }
          radiusKm={radiusKm}
          hubs={planMode && coveragePlan ? coveragePlan.hubs : undefined}
          hubRadiusKm={radiusKm}
        />

        {/* Side panel — overlays the map's right edge, slides in when there's a selection or plan */}
        {(selected || planMode) && (
          <div
            className="absolute top-0 right-0 h-full w-[360px] border-l flex flex-col z-[1000]"
            style={{
              background: "var(--bg-elevated)",
              borderColor: "var(--border-primary)",
              boxShadow: "-4px 0 12px rgba(0,0,0,0.08)",
            }}
          >
            <div
              className="flex items-center justify-between p-3 border-b"
              style={{ borderColor: "var(--border-primary)" }}
            >
              <div className="flex items-center gap-2">
                {planMode ? (
                  <Target size={16} style={{ color: "#F97316" }} />
                ) : (
                  <MapPin size={16} style={{ color: "var(--accent)" }} />
                )}
                <h3 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
                  {planMode
                    ? "Coverage Plan"
                    : selected?.kind === "company"
                    ? "Customer"
                    : "RA Contact"}
                </h3>
              </div>
              <button
                onClick={() => {
                  setSelected(null);
                  if (planMode) setPlanMode(false);
                }}
                className="rounded p-1 hover:bg-black/5"
                style={{ color: "var(--text-muted)" }}
              >
                <X size={16} />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-3 text-xs">
              {planMode ? (
                <CoveragePlanPanel
                  loading={planLoading}
                  plan={coveragePlan}
                  radiusMiles={radiusMiles}
                  setRadiusMiles={setRadiusMiles}
                  country={planCountry}
                  setCountry={setPlanCountry}
                />
              ) : selected?.kind === "company" ? (
                <CompanyPanel
                  loading={selected.loading}
                  data={selected.data}
                  facilities={selected.facilitiesData ?? []}
                  chemEdges={selected.chemEdges ?? []}
                  licenses={selected.licenses ?? []}
                  onOpen={() =>
                    selected.id && router.push(`/market/companies?company=${selected.id}`)
                  }
                />
              ) : selected?.kind === "ra" ? (
                <RaPanel
                  rep={selected.data}
                  radiusMiles={radiusMiles}
                  setRadiusMiles={setRadiusMiles}
                  onOpen={() => selected.id && router.push(`/market/companies?ra=${selected.id}`)}
                />
              ) : null}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Side-panel sub-components
// ---------------------------------------------------------------------------

function CompanyPanel({
  loading,
  data,
  facilities,
  chemEdges,
  licenses,
  onOpen,
}: {
  loading: boolean;
  data: any;
  facilities: any[];
  chemEdges: any[];
  licenses: any[];
  onOpen: () => void;
}) {
  const [tab, setTab] = useState<"facilities" | "chemistry" | "licenses">("facilities");

  if (loading) {
    return (
      <div className="flex items-center gap-2" style={{ color: "var(--text-muted)" }}>
        <Loader2 size={14} className="animate-spin" /> Loading...
      </div>
    );
  }
  if (!data) {
    return <div style={{ color: "var(--text-muted)" }}>Couldn&apos;t load this company.</div>;
  }
  const verticals: string[] = Array.isArray(data.verticals) ? data.verticals : [];

  return (
    <div className="space-y-3">
      {/* Header: name + logo (matches Market Master detail) */}
      <div className="flex items-start gap-2">
        {data.logo_url ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={data.logo_url}
            alt=""
            className="w-8 h-8 rounded object-contain shrink-0"
            style={{
              background: "#fff",
              padding: "2px",
              boxShadow: "0 0 0 1px rgba(0,0,0,0.08)",
            }}
          />
        ) : null}
        <div className="flex-1 min-w-0">
          <div
            className="text-base font-semibold leading-tight"
            style={{ color: "var(--text-primary)" }}
          >
            {data.name}
          </div>
          <div className="flex flex-wrap items-center gap-2 mt-0.5" style={{ color: "var(--text-muted)" }}>
            {data.country && <span>{data.country}</span>}
            {data.employee_count_range && <span>{data.employee_count_range} employees</span>}
            {data.website && (
              <a
                href={data.website.startsWith("http") ? data.website : `https://${data.website}`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1"
                style={{ color: "var(--accent)" }}
              >
                <Globe size={11} />
                Website
              </a>
            )}
          </div>
        </div>
      </div>

      {/* Vertical pills + relationship + contacted badge */}
      <div className="flex flex-wrap items-center gap-1.5">
        {verticals.map((v) => (
          <span
            key={v}
            className="rounded px-1.5 py-0.5 text-[10px] font-semibold"
            style={{
              background:
                v === "hpc"
                  ? "rgba(217,70,239,0.14)"
                  : v === "pharma"
                  ? "rgba(99,102,241,0.14)"
                  : "rgba(245,158,11,0.14)",
              color: v === "hpc" ? "#a21caf" : v === "pharma" ? "#4f46e5" : "#b45309",
            }}
          >
            {v === "ff" ? "F&F" : v.toUpperCase()}
          </span>
        ))}
        {data.relationship_type && (
          <span
            className="rounded px-1.5 py-0.5 text-[10px] font-semibold"
            style={{ background: "rgba(15,118,110,0.10)", color: "#0f766e" }}
          >
            {String(data.relationship_type).replace(/_/g, " ")}
          </span>
        )}
        {data.company_type && (
          <span
            className="rounded px-1.5 py-0.5 text-[10px] font-semibold"
            style={{ background: "rgba(100,116,139,0.10)", color: "#475569" }}
          >
            {String(data.company_type).replace(/_/g, " ")}
          </span>
        )}
        {data.promoted_to_sales_at && (
          <span
            className="rounded px-1.5 py-0.5 text-[10px] font-semibold"
            style={{ background: "rgba(5,150,105,0.12)", color: "#059669" }}
          >
            Contacted
          </span>
        )}
      </div>

      {/* Tabs */}
      <div className="flex gap-1 border-b pb-1" style={{ borderColor: "var(--border-primary)" }}>
        <TabBtn active={tab === "facilities"} onClick={() => setTab("facilities")} icon={Factory}>
          Facilities ({facilities.length})
        </TabBtn>
        <TabBtn active={tab === "chemistry"} onClick={() => setTab("chemistry")} icon={FlaskConical}>
          Chemistry ({chemEdges.length})
        </TabBtn>
        <TabBtn active={tab === "licenses"} onClick={() => setTab("licenses")} icon={Shield}>
          Licenses ({licenses.length})
        </TabBtn>
      </div>

      {/* Tab content */}
      {tab === "facilities" && <FacilitiesList facilities={facilities} />}
      {tab === "chemistry" && <ChemistryList edges={chemEdges} />}
      {tab === "licenses" && <LicensesList licenses={licenses} />}

      <button
        onClick={onOpen}
        className="w-full rounded-lg px-3 py-2 text-xs font-medium"
        style={{ background: "var(--accent)", color: "#fff" }}
      >
        Open in Market Master
      </button>
    </div>
  );
}

function TabBtn({
  active,
  onClick,
  icon: Icon,
  children,
}: {
  active: boolean;
  onClick: () => void;
  icon: any;
  children: React.ReactNode;
}) {
  return (
    <button
      onClick={onClick}
      className="flex items-center gap-1 px-2 py-1 rounded text-[11px] font-medium"
      style={{
        background: active ? "var(--accent)" : "transparent",
        color: active ? "#fff" : "var(--text-muted)",
      }}
    >
      <Icon size={11} />
      {children}
    </button>
  );
}

function FacilitiesList({ facilities }: { facilities: any[] }) {
  if (facilities.length === 0) {
    return (
      <div className="py-3 text-center" style={{ color: "var(--text-muted)" }}>
        No facilities found.
      </div>
    );
  }
  return (
    <div className="space-y-2">
      {facilities.map((f) => (
        <div
          key={f.id}
          className="rounded border p-2"
          style={{
            borderColor: "var(--border-primary)",
            background: "var(--bg-card)",
          }}
        >
          <div className="flex items-start justify-between gap-2">
            <span className="text-xs font-medium" style={{ color: "var(--text-primary)" }}>
              {f.name}
            </span>
            {f.facility_type && (
              <span
                className="rounded px-1.5 py-0.5 text-[9px] font-semibold"
                style={{ background: "rgba(100,116,139,0.10)", color: "#475569" }}
              >
                {String(f.facility_type).replace(/_/g, " ")}
              </span>
            )}
          </div>
          <div className="text-[11px] mt-0.5" style={{ color: "var(--text-muted)" }}>
            {[f.city, f.state_province, f.country].filter(Boolean).join(", ")}
          </div>
          {f.gmp_status && (
            <span
              className="inline-block mt-1 rounded px-1.5 py-0.5 text-[9px] font-semibold"
              style={{ background: "rgba(5,150,105,0.12)", color: "#059669" }}
            >
              {f.gmp_status}
            </span>
          )}
        </div>
      ))}
    </div>
  );
}

function ChemistryList({ edges }: { edges: any[] }) {
  if (edges.length === 0) {
    return (
      <div className="py-3 text-center" style={{ color: "var(--text-muted)" }}>
        No chemistry evidence.
      </div>
    );
  }
  return (
    <div className="space-y-2">
      {edges.map((e: any) => (
        <div
          key={e.id}
          className="rounded border p-2"
          style={{
            borderColor: "var(--border-primary)",
            background: "var(--bg-card)",
          }}
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium" style={{ color: "var(--text-primary)" }}>
              {e.molecule_name || e.family_name || "—"}
            </span>
            {e.confidence && (
              <span
                className="rounded px-1.5 py-0.5 text-[9px] font-semibold"
                style={{
                  background:
                    e.confidence === "confirmed"
                      ? "rgba(5,150,105,0.12)"
                      : e.confidence === "probable"
                      ? "rgba(245,158,11,0.12)"
                      : "rgba(100,116,139,0.10)",
                  color:
                    e.confidence === "confirmed"
                      ? "#059669"
                      : e.confidence === "probable"
                      ? "#b45309"
                      : "#475569",
                }}
              >
                {e.confidence}
              </span>
            )}
          </div>
          {e.family_name && e.molecule_name && (
            <div className="text-[10px] mt-0.5" style={{ color: "var(--text-muted)" }}>
              Family: {e.family_name}
              {e.molecule_cas && ` · CAS ${e.molecule_cas}`}
            </div>
          )}
          {e.usage_context && (
            <div className="text-[10px] mt-0.5 italic" style={{ color: "var(--text-muted)" }}>
              {e.usage_context}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

function LicensesList({ licenses }: { licenses: any[] }) {
  if (licenses.length === 0) {
    return (
      <div className="py-3 text-center" style={{ color: "var(--text-muted)" }}>
        No licenses on file.
      </div>
    );
  }
  return (
    <div className="space-y-2">
      {licenses.map((l: any) => (
        <div
          key={l.id}
          className="rounded border p-2"
          style={{ borderColor: "var(--border-primary)", background: "var(--bg-card)" }}
        >
          <div className="text-xs font-medium" style={{ color: "var(--text-primary)" }}>
            {l.license_type || "License"} {l.license_number ? `· ${l.license_number}` : ""}
          </div>
          {l.issuing_authority && (
            <div className="text-[10px] mt-0.5" style={{ color: "var(--text-muted)" }}>
              {l.issuing_authority}
            </div>
          )}
          {(l.issue_date || l.expiry_date) && (
            <div className="text-[10px]" style={{ color: "var(--text-muted)" }}>
              {l.issue_date ? `Issued ${l.issue_date}` : ""}
              {l.expiry_date ? ` · Expires ${l.expiry_date}` : ""}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

function RaPanel({
  rep,
  radiusMiles,
  setRadiusMiles,
  onOpen,
}: {
  rep: any;
  radiusMiles: number;
  setRadiusMiles: (n: number) => void;
  onOpen: () => void;
}) {
  return (
    <div className="space-y-3">
      <div>
        <div className="text-base font-semibold" style={{ color: "var(--text-primary)" }}>
          {rep.full_name}
        </div>
        <div style={{ color: "var(--text-muted)" }}>{rep.job_title}</div>
        <div style={{ color: "var(--text-muted)" }}>{rep.company_name}</div>
      </div>

      <KV label="Score" value={String(rep.final_score ?? "—")} />
      <KV label="Location" value={[rep.city, rep.state].filter(Boolean).join(", ") || "—"} />
      <KV label="Type" value={rep.company_type || "—"} />

      <div>
        <label className="block uppercase tracking-wider mb-1" style={{ color: "var(--text-muted)" }}>
          Service Radius: {radiusMiles} mi
        </label>
        <input
          type="range"
          min={25}
          max={300}
          step={25}
          value={radiusMiles}
          onChange={(e) => setRadiusMiles(Number(e.target.value))}
          className="w-full"
        />
        <div className="flex justify-between mt-1" style={{ color: "var(--text-faint)" }}>
          <span>25</span>
          <span>100</span>
          <span>200</span>
          <span>300</span>
        </div>
      </div>

      {rep.linkedin_url && (
        <a
          href={rep.linkedin_url}
          target="_blank"
          rel="noopener noreferrer"
          className="block w-full rounded-lg px-3 py-2 text-xs font-medium text-center"
          style={{ background: "#0A66C2", color: "#fff" }}
        >
          LinkedIn Profile
        </a>
      )}
      <button
        onClick={onOpen}
        className="w-full rounded-lg px-3 py-2 text-xs font-medium border"
        style={{
          borderColor: "var(--border-primary)",
          color: "var(--text-primary)",
        }}
      >
        Open in Market Master
      </button>
    </div>
  );
}

function CoveragePlanPanel({
  loading,
  plan,
  radiusMiles,
  setRadiusMiles,
  country,
  setCountry,
}: {
  loading: boolean;
  plan: any;
  radiusMiles: number;
  setRadiusMiles: (n: number) => void;
  country: string;
  setCountry: (s: string) => void;
}) {
  return (
    <div className="space-y-3">
      <div className="space-y-2">
        <label className="block uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
          Region
        </label>
        <select
          value={country}
          onChange={(e) => setCountry(e.target.value)}
          className="w-full rounded border px-2 py-1.5 text-xs"
          style={{
            background: "var(--bg-input)",
            borderColor: "var(--border-primary)",
            color: "var(--text-primary)",
          }}
        >
          <option value="USA">USA</option>
          <option value="IND">India</option>
          <option value="GBR">United Kingdom</option>
          <option value="DEU">Germany</option>
          <option value="FRA">France</option>
          <option value="">Worldwide</option>
        </select>
      </div>

      <div>
        <label className="block uppercase tracking-wider mb-1" style={{ color: "var(--text-muted)" }}>
          Service Radius: {radiusMiles} mi
        </label>
        <input
          type="range"
          min={25}
          max={300}
          step={25}
          value={radiusMiles}
          onChange={(e) => setRadiusMiles(Number(e.target.value))}
          className="w-full"
        />
      </div>

      {loading ? (
        <div className="flex items-center gap-2" style={{ color: "var(--text-muted)" }}>
          <Loader2 size={14} className="animate-spin" /> Computing optimal hubs...
        </div>
      ) : plan ? (
        <>
          <div
            className="grid grid-cols-3 gap-2 rounded-lg p-3"
            style={{ background: "var(--bg-card)" }}
          >
            <Stat label="Customers" value={plan.facilities_total.toLocaleString()} />
            <Stat label="Min RAs" value={plan.minimum_ras.toLocaleString()} accent="#F97316" />
            <Stat
              label="Have"
              value={plan.current_ras.toLocaleString()}
              accent={plan.gap > 0 ? "#dc2626" : "#16a34a"}
            />
          </div>
          {plan.gap > 0 && (
            <div
              className="rounded-lg p-2.5 text-[11px]"
              style={{ background: "rgba(220,38,38,0.10)", color: "#dc2626" }}
            >
              <b>Gap: {plan.gap}.</b> Hire RAs at the orange hub markers below.
            </div>
          )}

          <div>
            <div
              className="text-[10px] font-semibold uppercase tracking-wider mb-1.5"
              style={{ color: "var(--text-muted)" }}
            >
              Top Hubs (by coverage)
            </div>
            <div className="space-y-1">
              {plan.hubs.slice(0, 25).map((h: any, i: number) => {
                const label =
                  [h.city, h.state_province].filter(Boolean).join(", ") ||
                  `${h.lat.toFixed(2)}, ${h.lng.toFixed(2)}`;
                return (
                  <div
                    key={i}
                    className="flex items-center justify-between rounded px-2 py-1"
                    style={{ background: "var(--bg-card)" }}
                  >
                    <span style={{ color: "var(--text-secondary)" }}>
                      #{i + 1} {label}
                    </span>
                    <span className="font-semibold" style={{ color: "#F97316" }}>
                      {h.covered_count}
                    </span>
                  </div>
                );
              })}
              {plan.hubs.length > 25 && (
                <div
                  className="text-center pt-1"
                  style={{ color: "var(--text-muted)" }}
                >
                  + {plan.hubs.length - 25} more
                </div>
              )}
            </div>
          </div>
        </>
      ) : null}
    </div>
  );
}

function KV({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <div className="uppercase tracking-wider" style={{ color: "var(--text-muted)", fontSize: 10 }}>
        {label}
      </div>
      <div style={{ color: "var(--text-primary)" }}>{value}</div>
    </div>
  );
}

function Stat({ label, value, accent }: { label: string; value: string; accent?: string }) {
  return (
    <div>
      <div
        className="uppercase tracking-wider"
        style={{ color: "var(--text-muted)", fontSize: 9 }}
      >
        {label}
      </div>
      <div className="text-base font-semibold" style={{ color: accent || "var(--text-primary)" }}>
        {value}
      </div>
    </div>
  );
}
