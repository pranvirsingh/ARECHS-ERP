"use client";

import React, { useEffect, useState, useCallback, useRef, useMemo } from "react";
import { useSearchParams } from "next/navigation";
import dynamic from "next/dynamic";
import { api, unwrapList } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { DataTable, Column } from "@/components/ui/data-table";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/loading";
import { EmptyState } from "@/components/ui/empty-state";
import { humanize } from "@/lib/utils";
import { useAuth } from "@/components/auth/AuthProvider";
import {
  Building2,
  Factory,
  FlaskConical,
  FileText,
  ExternalLink,
  ArrowUpRight,
  X,
  MapIcon,
  Search,
  Shield,
  Globe,
  Users,
  Phone,
  MapPin,
} from "lucide-react";
import {
  MarketCompany,
  MarketFacility,
  MarketChemistryEdge,
  MarketLicense,
  VERTICALS,
  TIERS,
  VERTICAL_LABELS,
  TIER_LABELS,
  CONFIDENCE_VARIANTS,
  BU_PILL_COLORS,
  RELATIONSHIP_LABELS,
  MarketRepCandidate,
  MarketRepCompanyLink,
  MarketRepOutreach,
  REP_STATUS_VARIANTS,
} from "@/lib/market-types";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------
type DetailTab = "facilities" | "chemistry" | "licenses";
type MasterTab = "targets" | "ras" | "chemistry";

// Chemistry autocomplete suggestion
interface ChemSuggestion {
  kind: "family" | "molecule";
  id: string;
  name: string;
  // family fields
  molecules?: number;
  // molecule fields
  cas?: string;
  family?: string;
}

interface ChemNearbyRep {
  id: string;
  name: string;
  title: string | null;
  company: string | null;
  score: number;
  distance_km: number;
}

interface ChemFacilityResult {
  facility_id: string;
  facility_name: string;
  city: string | null;
  state_province: string | null;
  country: string | null;
  latitude: number | null;
  longitude: number | null;
  company_id: string;
  company_name: string;
  company_vertical: string | null;
  confidence: string;
  nearby_reps: ChemNearbyRep[];
}

interface ChemUsageResult {
  chemistry: { kind: string; id: string; name: string };
  facility_count: number;
  facilities: ChemFacilityResult[];
}

// ---------------------------------------------------------------------------
// BU Pill renderer (reused in table, detail panel, map popup)
// ---------------------------------------------------------------------------
function BUPills({ verticals }: { verticals: string[] | null }) {
  return (
    <span className="inline-flex flex-wrap gap-1">
      {(verticals || []).map((v) => {
        const c = BU_PILL_COLORS[v];
        return c ? (
          <span
            key={v}
            style={{
              backgroundColor: c.bg,
              color: c.text,
              padding: "2px 8px",
              borderRadius: "9999px",
              fontSize: "11px",
              fontWeight: 600,
              marginRight: "4px",
              whiteSpace: "nowrap",
            }}
          >
            {c.label}
          </span>
        ) : null;
      })}
    </span>
  );
}

// ---------------------------------------------------------------------------
// Relationship badge
// ---------------------------------------------------------------------------
function RelBadge({ type }: { type: string | null }) {
  if (!type) return null;
  const cfg = RELATIONSHIP_LABELS[type];
  if (!cfg) return <Badge variant="default">{humanize(type)}</Badge>;
  return <Badge variant={cfg.variant}>{cfg.label}</Badge>;
}

// ---------------------------------------------------------------------------
// Leaflet map (separate file, dynamic import — SSR disabled)
// ---------------------------------------------------------------------------
const LeafletMap = dynamic(
  () => import("@/components/market/LeafletMap"),
  { ssr: false, loading: () => <div className="flex items-center justify-center h-full" style={{ color: "var(--text-muted)" }}>Loading map...</div> }
);

// ---------------------------------------------------------------------------
// Main page
// ---------------------------------------------------------------------------
export default function CompanyExplorerPage() {
  // -- List state --
  const [companies, setCompanies] = useState<MarketCompany[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const pageSize = 25;

  // -- Filters --
  const { getScopes } = useAuth();
  const marketScopes = getScopes("market", "view");
  const isAdmin = marketScopes === null;
  const allowedVerticals = isAdmin
    ? ([...VERTICALS] as string[])
    : (marketScopes ?? []);
  const lockedVertical =
    !isAdmin && allowedVerticals.length === 1 ? allowedVerticals[0] : null;

  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [verticalFilter, setVerticalFilter] = useState(lockedVertical ?? "");

  // If the user's scope changes (re-login under different account), clamp the
  // filter to the allowed set.
  useEffect(() => {
    if (!isAdmin && verticalFilter && !allowedVerticals.includes(verticalFilter)) {
      setVerticalFilter(allowedVerticals[0] ?? "");
    }
    if (lockedVertical && verticalFilter !== lockedVertical) {
      setVerticalFilter(lockedVertical);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isAdmin, allowedVerticals.join(","), lockedVertical]);
  const [tierFilter, setTierFilter] = useState("");
  const [countryFilter, setCountryFilter] = useState("");
  const [typesFilter, setTypesFilter] = useState<string[]>([]);
  const [typesOpen, setTypesOpen] = useState(false);
  const [contactedFilter, setContactedFilter] = useState<"all" | "contacted" | "not_contacted">("all");

  // Debounce search
  const searchTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    if (searchTimer.current) clearTimeout(searchTimer.current);
    searchTimer.current = setTimeout(() => {
      setDebouncedSearch(search);
      setPage(1);
    }, 300);
    return () => {
      if (searchTimer.current) clearTimeout(searchTimer.current);
    };
  }, [search]);

  // -- Active tab --
  const [activeTab, setActiveTab] = useState<MasterTab>("targets");

  // -- Detail panel state --
  const [selectedCompany, setSelectedCompany] = useState<MarketCompany | null>(
    null
  );
  const [detailTab, setDetailTab] = useState<DetailTab>("facilities");
  const [facilities, setFacilities] = useState<MarketFacility[]>([]);
  const [chemEdges, setChemEdges] = useState<MarketChemistryEdge[]>([]);
  const [licenses, setLicenses] = useState<MarketLicense[]>([]);
  const [detailLoading, setDetailLoading] = useState(false);

  // -- All facilities for map view (with company reference) --
  const [allFacilities, setAllFacilities] = useState<
    (MarketFacility & { _company: MarketCompany })[]
  >([]);

  // -- RA table state --
  const [raList, setRaList] = useState<MarketRepCandidate[]>([]);
  const [raTotal, setRaTotal] = useState(0);
  const [raLoading, setRaLoading] = useState(false);
  const [raPage, setRaPage] = useState(1);
  const [selectedRA, setSelectedRA] = useState<MarketRepCandidate | null>(null);
  const [raCompanyLinks, setRaCompanyLinks] = useState<MarketRepCompanyLink[]>([]);
  const [raOutreach, setRaOutreach] = useState<MarketRepOutreach[]>([]);
  const [raDetailLoading, setRaDetailLoading] = useState(false);

  // -- Chemistry search tab state --
  const [chemInput, setChemInput] = useState("");
  const [chemDebouncedQuery, setChemDebouncedQuery] = useState("");
  const [chemSuggestions, setChemSuggestions] = useState<ChemSuggestion[]>([]);
  const [chemSuggestionsOpen, setChemSuggestionsOpen] = useState(false);
  const [chemSelected, setChemSelected] = useState<ChemSuggestion | null>(null);
  const [chemUsage, setChemUsage] = useState<ChemUsageResult | null>(null);
  const [chemLoading, setChemLoading] = useState(false);
  const [chemSugLoading, setChemSugLoading] = useState(false);
  const chemInputRef = useRef<HTMLInputElement>(null);
  const chemDebounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Debounce chem input
  useEffect(() => {
    if (chemDebounceRef.current) clearTimeout(chemDebounceRef.current);
    if (!chemInput.trim()) {
      setChemSuggestions([]);
      setChemDebouncedQuery("");
      return;
    }
    chemDebounceRef.current = setTimeout(() => setChemDebouncedQuery(chemInput), 250);
    return () => { if (chemDebounceRef.current) clearTimeout(chemDebounceRef.current); };
  }, [chemInput]);

  // Fetch autocomplete suggestions
  useEffect(() => {
    if (!chemDebouncedQuery) return;
    setChemSugLoading(true);
    api.get(`/api/market/chemistry/autocomplete?q=${encodeURIComponent(chemDebouncedQuery)}`)
      .then(async (resp) => {
        if (resp.ok) {
          const data = await resp.json();
          setChemSuggestions(data);
          setChemSuggestionsOpen(true);
        }
      })
      .catch(() => {})
      .finally(() => setChemSugLoading(false));
  }, [chemDebouncedQuery]);

  // Fetch usage when a suggestion is selected
  const handleChemSelect = useCallback((sug: ChemSuggestion) => {
    setChemSelected(sug);
    setChemInput(sug.name);
    setChemSuggestionsOpen(false);
    setChemUsage(null);
    setChemLoading(true);
    api.get(`/api/market/chemistry/${sug.kind}/${sug.id}/usage`)
      .then(async (resp) => {
        if (resp.ok) setChemUsage(await resp.json());
      })
      .catch(() => {})
      .finally(() => setChemLoading(false));
  }, []);

  // -- RA map state --
  const [mapReps, setMapReps] = useState<any[]>([]);
  const [showHeatmap, setShowHeatmap] = useState(true);
  const [showDots, setShowDots] = useState(false);
  const [showReps, setShowReps] = useState(true);
  const [showRaHeatmap, setShowRaHeatmap] = useState(false);
  const [selectedRep, setSelectedRep] = useState<any>(null);
  const [radiusData, setRadiusData] = useState<any>(null);

  // Fetch ALL geocoded facilities + reps for map view
  useEffect(() => {
    if (activeTab !== "map") return;
    const fetchMapData = async () => {
      try {
        const params = new URLSearchParams();
        if (verticalFilter) params.set("vertical", verticalFilter);
        if (countryFilter) params.set("country", countryFilter);
        if (typesFilter.length > 0) params.set("types", typesFilter.join(","));
        if (contactedFilter === "contacted") params.set("contacted", "true");
        else if (contactedFilter === "not_contacted") params.set("contacted", "false");

        const [facResp, repResp] = await Promise.all([
          api.get(`/api/market/facilities/map?${params.toString()}`),
          api.get(`/api/market/reps/map?${verticalFilter ? `vertical=${verticalFilter}` : ""}`),
        ]);
        if (facResp.ok) setAllFacilities(await facResp.json());
        if (repResp.ok) setMapReps(await repResp.json());
      } catch {}
    };
    fetchMapData();
  }, [activeTab, verticalFilter, countryFilter, typesFilter, contactedFilter]);

  // Fetch radius data when an RA is selected — opens in the same side panel
  const handleRepClick = useCallback(async (rep: any) => {
    setSelectedRep(rep);
    setRadiusData(null);
    setSelectedCompany(null); // Close company detail if open
    try {
      const resp = await api.get(`/api/market/reps/${rep.id}/radius`);
      if (resp.ok) setRadiusData(await resp.json());
    } catch {}
  }, []);

  const closeRepDetail = () => {
    setSelectedRep(null);
    setRadiusData(null);
  };

  // (old per-company map fetch removed — now uses /facilities/map bulk endpoint above)

  // -- Fetch company list --
  const fetchCompanies = useCallback(() => {
    setLoading(true);
    const params = new URLSearchParams();
    if (debouncedSearch) params.set("search", debouncedSearch);
    if (verticalFilter) params.set("vertical", verticalFilter);
    if (tierFilter) params.set("tier", tierFilter);
    if (countryFilter) params.set("country", countryFilter);
    if (typesFilter.length > 0) params.set("types", typesFilter.join(","));
    if (contactedFilter === "contacted") params.set("contacted", "true");
    else if (contactedFilter === "not_contacted") params.set("contacted", "false");
    params.set("page", String(page));
    params.set("page_size", String(pageSize));

    api
      .get(`/api/market/companies?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) {
          const json = await resp.json();
          setCompanies(unwrapList<MarketCompany>(json));
          setTotal(json?.total ?? 0);
        }
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [debouncedSearch, verticalFilter, tierFilter, countryFilter, typesFilter, contactedFilter, page]);

  useEffect(() => {
    fetchCompanies();
  }, [fetchCompanies]);

  // Auto-open company detail from URL query param (?company=UUID)
  // Used when navigating from /market/map marker click
  const searchParams = useSearchParams();
  useEffect(() => {
    const companyId = searchParams.get("company");
    if (!companyId) return;
    api.get(`/api/market/companies/${companyId}`).then(async (r) => {
      if (r.ok) {
        const company = await r.json();
        loadCompanyDetail(company);
      }
    }).catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams]);

  // -- Load company detail --
  const loadCompanyDetail = useCallback((company: MarketCompany) => {
    setSelectedCompany(company);
    setDetailTab("facilities");
    setDetailLoading(true);

    Promise.all([
      api.get(`/api/market/companies/${company.id}/facilities`),
      api.get(`/api/market/companies/${company.id}/chemistry-edges`),
      api.get(`/api/market/companies/${company.id}/licenses`),
    ])
      .then(async ([fResp, cResp, lResp]) => {
        if (fResp.ok) setFacilities(await fResp.json());
        if (cResp.ok) setChemEdges(await cResp.json());
        if (lResp.ok) setLicenses(await lResp.json());
      })
      .catch(() => {})
      .finally(() => setDetailLoading(false));
  }, []);

  const closeDetail = () => {
    setSelectedCompany(null);
    setFacilities([]);
    setChemEdges([]);
    setLicenses([]);
  };

  // -- Fetch RA list --
  const fetchRAs = useCallback(() => {
    setRaLoading(true);
    const params = new URLSearchParams();
    if (debouncedSearch) params.set("search", debouncedSearch);
    if (verticalFilter) params.set("vertical", verticalFilter);
    if (contactedFilter === "contacted") params.set("status", "contacted");
    else if (contactedFilter === "not_contacted") params.set("status", "new");
    params.set("page", String(raPage));
    params.set("page_size", "25");
    api.get(`/api/market/reps/search?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) {
          const json = await resp.json();
          setRaList(unwrapList<MarketRepCandidate>(json));
          setRaTotal(json?.total ?? 0);
        }
      })
      .catch(() => {})
      .finally(() => setRaLoading(false));
  }, [debouncedSearch, verticalFilter, contactedFilter, raPage]);

  useEffect(() => {
    if (activeTab === "ras") fetchRAs();
  }, [activeTab, fetchRAs]);

  // -- Load RA detail --
  const loadRADetail = useCallback((ra: MarketRepCandidate) => {
    setSelectedRA(ra);
    setSelectedCompany(null);
    setSelectedRep(null);
    setRaDetailLoading(true);
    api.get(`/api/market/reps/${ra.id}/detail`)
      .then(async (resp) => {
        if (resp.ok) {
          const data = await resp.json();
          setRaCompanyLinks(data.companies || []);
          setRaOutreach(data.outreach || []);
        }
      })
      .catch(() => {})
      .finally(() => setRaDetailLoading(false));
  }, []);

  const closeRADetail = () => {
    setSelectedRA(null);
    setRaCompanyLinks([]);
    setRaOutreach([]);
  };

  // -- Promote handler --
  const handlePromote = async (companyId: string) => {
    const resp = await api.post("/api/market/promote", {
      company_ids: [companyId],
    });
    if (resp.ok) {
      fetchCompanies();
      closeDetail();
    }
  };

  // -- Active filter count for badge --
  const activeFilterCount = [
    debouncedSearch,
    verticalFilter,
    tierFilter,
    countryFilter,
  ].filter(Boolean).length + (typesFilter.length > 0 ? 1 : 0);

  const detailOpen = selectedCompany !== null;

  // -- Table columns --
  const columns: Column[] = useMemo(() => {
    const base: Column[] = [
      {
        key: "name",
        label: "Company",
        sortable: true,
        render: (row: MarketCompany) => (
          <div>
            <div className="flex items-center gap-2">
              {row.logo_url ? (
                <img
                  src={row.logo_url}
                  alt=""
                  className="w-6 h-6 rounded object-contain shrink-0"
                  style={{
                    background: "#fff",
                    padding: "1px",
                    boxShadow: "0 0 0 1px rgba(0,0,0,0.08)",
                  }}
                />
              ) : (
                <div
                  className="w-6 h-6 rounded flex items-center justify-center shrink-0"
                  style={{ background: "var(--bg-elevated)" }}
                >
                  <Building2 size={12} style={{ color: "var(--text-muted)" }} />
                </div>
              )}
              <span
                className="font-medium"
                style={{ color: "var(--text-primary)" }}
              >
                {row.name}
              </span>
            </div>
            <div className="mt-1 ml-8">
              <BUPills verticals={row.verticals} />
            </div>
          </div>
        ),
      },
      {
        key: "country",
        label: "Location",
        sortable: true,
        render: (row: any) => {
          const loc = row.primary_location;
          if (loc) {
            return (
              <span className="text-xs" style={{ color: "var(--text-secondary)" }}>
                {loc}
              </span>
            );
          }
          // Fallback to country name
          const COUNTRY_NAMES: Record<string, string> = {
            USA: "United States", DEU: "Germany", GBR: "United Kingdom", FRA: "France",
            ITA: "Italy", ESP: "Spain", NLD: "Netherlands", IND: "India", CHN: "China",
            JPN: "Japan", KOR: "South Korea", BRA: "Brazil", AUS: "Australia",
          };
          return (
            <span className="text-xs" style={{ color: "var(--text-muted)" }}>
              {COUNTRY_NAMES[row.country || ""] || row.country || "\u2014"}
            </span>
          );
        },
      },
      {
        key: "relationship_type",
        label: "Type",
        render: (row: MarketCompany) => <RelBadge type={row.relationship_type} />,
      },
      {
        key: "facilities_count",
        label: "Sites",
        sortable: true,
        render: (row: MarketCompany) => (
          <span style={{ color: "var(--text-secondary)" }}>
            {row.facilities_count ?? 0}
          </span>
        ),
      },
      {
        key: "best_confidence",
        label: "Confidence",
        sortable: true,
        render: (row: MarketCompany) =>
          row.best_confidence ? (
            <Badge variant={CONFIDENCE_VARIANTS[row.best_confidence] || "default"}>
              {humanize(row.best_confidence)}
            </Badge>
          ) : (
            <span style={{ color: "var(--text-muted)" }}>{"\u2014"}</span>
          ),
      },
    ];

    // When detail is open, show fewer columns
    if (detailOpen) {
      return base.filter((c) =>
        ["name", "country", "facilities_count", "best_confidence"].includes(c.key)
      );
    }
    return base;
  }, [detailOpen]);

  // -- RA table columns --
  const raColumns: Column[] = [
    {
      key: "full_name",
      label: "Name",
      sortable: true,
      render: (row: MarketRepCandidate) => (
        <div>
          <div className="font-medium" style={{ color: "var(--text-primary)" }}>{row.full_name}</div>
          <div className="text-xs" style={{ color: "var(--text-muted)" }}>{row.job_title}</div>
        </div>
      ),
    },
    {
      key: "company_name",
      label: "Company",
      sortable: true,
      render: (row: MarketRepCandidate) => (
        <span className="text-xs" style={{ color: "var(--text-secondary)" }}>{row.company_name}</span>
      ),
    },
    {
      key: "city",
      label: "Location",
      render: (row: MarketRepCandidate) => (
        <span className="text-xs" style={{ color: "var(--text-muted)" }}>
          {[row.city, row.state_province].filter(Boolean).join(", ")}
        </span>
      ),
    },
    {
      key: "status",
      label: "Status",
      render: (row: MarketRepCandidate) => {
        const v = REP_STATUS_VARIANTS[row.status] || "default";
        return <Badge variant={v}>{humanize(row.status)}</Badge>;
      },
    },
  ];

  // ---------------------------------------------------------------------------
  // Filter select helper
  // ---------------------------------------------------------------------------
  const FilterSelect = ({
    value,
    onChange,
    placeholder,
    options,
  }: {
    value: string;
    onChange: (v: string) => void;
    placeholder: string;
    options: { value: string; label: string }[];
  }) => (
    <select
      value={value}
      onChange={(e) => {
        onChange(e.target.value);
        setPage(1);
      }}
      className="px-2.5 py-1.5 rounded-lg border text-xs outline-none"
      style={{
        borderColor: "var(--border-primary)",
        background: "var(--bg-card)",
        color: "var(--text-primary)",
        minWidth: 100,
      }}
    >
      <option value="">{placeholder}</option>
      {options.map((o) => (
        <option key={o.value} value={o.value}>
          {o.label}
        </option>
      ))}
    </select>
  );

  // ---------------------------------------------------------------------------
  // Tab button helper
  // ---------------------------------------------------------------------------
  const TabButton = ({
    tab,
    label,
    icon: Icon,
  }: {
    tab: DetailTab;
    label: string;
    icon: typeof Factory;
  }) => (
    <button
      onClick={() => setDetailTab(tab)}
      className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg transition-colors"
      style={{
        background: detailTab === tab ? "var(--accent)" : "var(--bg-card)",
        color: detailTab === tab ? "#fff" : "var(--text-secondary)",
        border:
          detailTab === tab
            ? "1px solid var(--accent)"
            : "1px solid var(--border-primary)",
      }}
    >
      <Icon size={13} />
      {label}
    </button>
  );

  // ---------------------------------------------------------------------------
  // Render
  // ---------------------------------------------------------------------------
  return (
    <div className="h-[calc(100vh-96px)] flex flex-col overflow-hidden">
      <PageHeader
        title="Market Master"
        subtitle={`${total.toLocaleString()} companies mapped`}
        breadcrumbs={[
          { label: "Market Map", href: "/market" },
          { label: "Market Master" },
        ]}
      />

      {/* ---- Top bar: search + BU pills + filters + view toggle ---- */}
      <div
        className="flex flex-wrap items-center gap-3 mb-4 p-3 rounded-lg border"
        style={{
          borderColor: "var(--border-primary)",
          background: "var(--bg-card)",
        }}
      >
        {/* Search */}
        <div
          className="flex items-center gap-2 flex-1 min-w-[200px] px-2.5 py-1.5 rounded-lg border"
          style={{
            borderColor: "var(--border-primary)",
            background: "var(--bg-elevated)",
          }}
        >
          <Search size={13} style={{ color: "var(--text-muted)" }} />
          <input
            type="text"
            placeholder="Search companies..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="flex-1 bg-transparent text-xs outline-none"
            style={{ color: "var(--text-primary)" }}
          />
        </div>

        {/* BU toggle pills — gated by user scope */}
        <div className="flex items-center gap-1.5">
          {VERTICALS.map((v) => {
            const c = BU_PILL_COLORS[v];
            if (!c) return null;
            const allowed = isAdmin || allowedVerticals.includes(v);
            if (!allowed) return null;
            const active = verticalFilter === v;
            const disabled = !!lockedVertical && lockedVertical !== v;
            return (
              <button
                key={v}
                disabled={disabled}
                onClick={() => {
                  if (disabled) return;
                  // Lock-mode: cannot deselect the only granted vertical
                  if (lockedVertical && active) return;
                  setVerticalFilter(active ? "" : v);
                  setPage(1);
                }}
                style={{
                  backgroundColor: active ? c.bg : "transparent",
                  color: active ? c.text : "var(--text-muted)",
                  border: active
                    ? `1.5px solid ${c.text}`
                    : "1.5px solid var(--border-primary)",
                  padding: "3px 10px",
                  borderRadius: "9999px",
                  fontSize: "11px",
                  fontWeight: 600,
                  cursor: disabled ? "not-allowed" : "pointer",
                  opacity: disabled ? 0.4 : 1,
                  transition: "all 150ms",
                }}
              >
                {c.label}
              </button>
            );
          })}
        </div>

        {/* Country */}
        <input
          type="text"
          placeholder="Country"
          value={countryFilter}
          onChange={(e) => {
            setCountryFilter(e.target.value.toUpperCase());
            setPage(1);
          }}
          className="w-20 px-2.5 py-1.5 rounded-lg border text-xs outline-none"
          style={{
            borderColor: "var(--border-primary)",
            background: "var(--bg-elevated)",
            color: "var(--text-primary)",
          }}
        />

        {/* Type — multi-select checkbox dropdown */}
        <div className="relative">
          <button
            onClick={() => setTypesOpen((v) => !v)}
            className="px-3 py-2 rounded-lg text-sm border flex items-center gap-2 min-w-[140px] justify-between"
            style={{
              borderColor: "var(--border-primary)",
              background: "var(--bg-elevated)",
              color: typesFilter.length > 0 ? "var(--text-primary)" : "var(--text-muted)",
            }}
          >
            <span>
              {typesFilter.length === 0
                ? "All Types"
                : `${typesFilter.length} selected`}
            </span>
            <span style={{ fontSize: 10 }}>▾</span>
          </button>
          {typesOpen && (
            <>
              {/* Click-away backdrop */}
              <div
                onClick={() => setTypesOpen(false)}
                style={{ position: "fixed", inset: 0, zIndex: 9998 }}
              />
              <div
                className="absolute mt-1 rounded-lg border shadow-lg p-2"
                style={{
                  background: "#ffffff",
                  borderColor: "#e5e7eb",
                  minWidth: 200,
                  zIndex: 9999,
                }}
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
                      className="flex items-center gap-2 px-2 py-1.5 rounded cursor-pointer hover:bg-gray-100 text-sm"
                      style={{ color: "#111827" }}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => {
                          setTypesFilter((curr) =>
                            checked
                              ? curr.filter((v) => v !== opt.value)
                              : [...curr, opt.value]
                          );
                          setPage(1);
                        }}
                      />
                      <span>{opt.label}</span>
                    </label>
                  );
                })}
                {typesFilter.length > 0 && (
                  <button
                    onClick={() => {
                      setTypesFilter([]);
                      setPage(1);
                    }}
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

        {/* Tier */}
        <FilterSelect
          value={tierFilter}
          onChange={setTierFilter}
          placeholder="All Tiers"
          options={TIERS.map((t) => ({
            value: t,
            label: TIER_LABELS[t],
          }))}
        />

        {/* Active filter count */}
        {activeFilterCount > 0 && (
          <button
            onClick={() => {
              setSearch("");
              setDebouncedSearch("");
              setVerticalFilter("");
              setTierFilter("");
              setCountryFilter("");
              setTypesFilter([]);
              setPage(1);
            }}
            className="text-xs px-2 py-1 rounded-lg transition-colors"
            style={{
              color: "var(--accent)",
              background: "var(--bg-elevated)",
            }}
          >
            Clear ({activeFilterCount})
          </button>
        )}

        {/* Contacted status filter */}
        <div className="flex items-center gap-1 ml-auto">
          {(["all", "contacted", "not_contacted"] as const).map((opt) => (
            <button
              key={opt}
              onClick={() => { setContactedFilter(opt); setPage(1); setRaPage(1); }}
              className="px-2.5 py-1 rounded text-xs font-medium transition-colors"
              style={{
                backgroundColor: contactedFilter === opt ? "var(--accent)" : "var(--bg-elevated)",
                color: contactedFilter === opt ? "#fff" : "var(--text-muted)",
              }}
            >
              {opt === "all" ? "All" : opt === "contacted" ? "Contacted" : "Not Contacted"}
            </button>
          ))}
        </div>

      </div>

      {/* ---- Tab bar (Map moved to its own page at /market/map) ---- */}
      <div className="flex items-center gap-1 mt-3 border-b" style={{ borderColor: "var(--border-primary)" }}>
        {([
          { key: "targets" as MasterTab, label: "Targets", icon: Building2 },
          { key: "ras" as MasterTab, label: "RAs", icon: Users },
          { key: "chemistry" as MasterTab, label: "Chemistry", icon: FlaskConical },
        ]).map((tab) => (
          <button
            key={tab.key}
            onClick={() => setActiveTab(tab.key)}
            className="flex items-center gap-1.5 px-4 py-2 text-xs font-semibold border-b-2 transition-colors"
            style={{
              borderColor: activeTab === tab.key ? "var(--accent)" : "transparent",
              color: activeTab === tab.key ? "var(--accent)" : "var(--text-muted)",
            }}
          >
            <tab.icon size={14} />
            {tab.label}
          </button>
        ))}
      </div>

      {/* ---- Main content: list/map + detail panel ---- */}
      <div className="flex-1 min-h-0 overflow-hidden">
      <div className="flex gap-4 h-full">
        {/* Left: company list or map */}
        <div
          className={
            (detailOpen || selectedRA || selectedRep)
              ? "w-1/2 min-w-0 transition-all duration-300 overflow-y-auto"
              : "w-full transition-all duration-300 overflow-y-auto"
          }
        >
          {activeTab === "targets" ? (
            <DataTable
              columns={columns}
              data={companies}
              loading={loading}
              emptyMessage="No companies found"
              emptyIcon={Building2}
              onRowClick={(row) => loadCompanyDetail(row)}
              pagination={{
                page,
                pageSize,
                total,
                onPageChange: setPage,
              }}
            />
          ) : activeTab === "ras" ? (
            <DataTable
              columns={raColumns}
              data={raList}
              loading={raLoading}
              emptyMessage="No RA contacts found"
              emptyIcon={Users}
              onRowClick={(row) => loadRADetail(row)}
              pagination={{ page: raPage, pageSize: 25, total: raTotal, onPageChange: setRaPage }}
            />
          ) : activeTab === "chemistry" ? (
            <ChemistrySearchTab
              input={chemInput}
              setInput={setChemInput}
              suggestionsOpen={chemSuggestionsOpen}
              setSuggestionsOpen={setChemSuggestionsOpen}
              suggestions={chemSuggestions}
              sugLoading={chemSugLoading}
              onSelect={handleChemSelect}
              selected={chemSelected}
              usage={chemUsage}
              loading={chemLoading}
              inputRef={chemInputRef}
              onCompanyClick={(id, name) =>
                loadCompanyDetail({ id, name } as any)
              }
            />
          ) : (
            <>
            <Card>
              <CardContent className="p-0">
                {/* Layer toggles */}
                <div className="flex items-center gap-3 px-4 py-2 border-b" style={{ borderColor: "var(--border-primary)" }}>
                  <span className="text-xs font-semibold" style={{ color: "var(--text-muted)" }}>Layers:</span>
                  {[
                    { key: "heatmap", label: "Heatmap", state: showHeatmap, set: setShowHeatmap, color: "#EF4444" },
                    { key: "dots", label: "Facilities", state: showDots, set: setShowDots, color: "#3B82F6" },
                    { key: "reps", label: "RA Contacts", state: showReps, set: setShowReps, color: "#059669" },
                    { key: "ra_heatmap", label: "RA Heatmap", state: showRaHeatmap, set: setShowRaHeatmap, color: "#0e7490" },
                  ].map((t) => (
                    <button
                      key={t.key}
                      onClick={() => t.set(!t.state)}
                      className="flex items-center gap-1.5 px-2.5 py-1 rounded text-xs font-medium transition-colors"
                      style={{
                        backgroundColor: t.state ? t.color + "18" : "var(--bg-elevated)",
                        color: t.state ? t.color : "var(--text-muted)",
                        border: `1px solid ${t.state ? t.color + "44" : "var(--border-primary)"}`,
                      }}
                    >
                      <span style={{
                        width: 8, height: 8, borderRadius: "50%",
                        backgroundColor: t.state ? t.color : "var(--text-muted)",
                        opacity: t.state ? 1 : 0.3,
                      }} />
                      {t.label}
                      {t.key === "reps" && mapReps.length > 0 && (
                        <span style={{ opacity: 0.6 }}>({mapReps.length})</span>
                      )}
                    </button>
                  ))}
                  {selectedRep && (
                    <button
                      onClick={closeRepDetail}
                      className="ml-auto flex items-center gap-1 px-2 py-1 rounded text-xs"
                      style={{ color: "var(--text-muted)" }}
                    >
                      <X size={12} /> Clear selection
                    </button>
                  )}
                </div>
                <div
                  className="rounded-b-lg overflow-hidden"
                  style={{ height: "calc(100vh - 290px)", minHeight: 400 }}
                >
                  <link
                    rel="stylesheet"
                    href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
                  />
                  <LeafletMap
                    facilities={allFacilities}
                    reps={mapReps}
                    onMarkerClick={loadCompanyDetail}
                    onRepClick={handleRepClick}
                    showHeatmap={showHeatmap}
                    showDots={showDots}
                    showReps={showReps}
                    selectedRepId={selectedRep?.id}
                    radiusCenter={
                      selectedRep?.latitude && selectedRep?.longitude
                        ? [selectedRep.latitude, selectedRep.longitude]
                        : null
                    }
                    raPoints={(mapReps || [])
                      .filter((r) => r.latitude && r.longitude)
                      .map((r): [number, number, number] => [Number(r.latitude), Number(r.longitude), 1])}
                    showRaHeatmap={showRaHeatmap}
                  />
                </div>
              </CardContent>
            </Card>

            {/* RA Dossier Panel */}
            </>
          )}
        </div>

        {/* Right: RA table detail panel (slides in) */}
        {selectedRA && !detailOpen && !selectedRep && (
          <div className="w-1/2 min-w-0 transition-all duration-300 overflow-y-auto"
            style={{ animation: "slideInRight 200ms ease-out" }}>
            <Card>
              <div className="p-4">
                <div className="flex items-start justify-between mb-3">
                  <div>
                    <h3 className="text-base font-bold" style={{ color: "var(--text-primary)" }}>{selectedRA.full_name}</h3>
                    <p className="text-sm" style={{ color: "var(--text-secondary)" }}>{selectedRA.job_title}</p>
                    <p className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
                      <MapPin size={11} className="inline mr-1" />
                      {[selectedRA.city, selectedRA.state_province, selectedRA.country].filter(Boolean).join(", ")}
                    </p>
                  </div>
                  <button onClick={closeRADetail} className="p-1.5 rounded-lg" style={{ color: "var(--text-muted)" }}>
                    <X size={16} />
                  </button>
                </div>

                {/* Contact info */}
                <div className="flex flex-col gap-1 mb-3 p-2 rounded" style={{ backgroundColor: "var(--bg-elevated)" }}>
                  {selectedRA.mobile_number && (
                    <div className="flex items-center gap-2 text-xs">
                      <Phone size={11} style={{ color: "var(--text-muted)" }} />
                      <a href={`tel:${selectedRA.mobile_number}`} style={{ color: "var(--text-primary)" }}>
                        {(() => {
                          const digits = selectedRA.mobile_number.replace(/\D/g, "");
                          if (digits.length === 10) return `+1 (${digits.slice(0,3)}) ${digits.slice(3,6)}-${digits.slice(6)}`;
                          if (digits.length === 11 && digits.startsWith("1")) return `+1 (${digits.slice(1,4)}) ${digits.slice(4,7)}-${digits.slice(7)}`;
                          return selectedRA.mobile_number;
                        })()}
                      </a>
                    </div>
                  )}
                  {selectedRA.linkedin_url && (
                    <div className="flex items-center gap-2 text-xs">
                      <ExternalLink size={11} style={{ color: "var(--text-muted)" }} />
                      <a href={selectedRA.linkedin_url} target="_blank" rel="noopener noreferrer" style={{ color: "#0A66C2" }}>LinkedIn Profile</a>
                    </div>
                  )}
                </div>

                {/* BU + status + actions */}
                <div className="flex items-center gap-2 mb-3">
                  <BUPills verticals={selectedRA.vertical_fit} />
                  <Badge variant={REP_STATUS_VARIANTS[selectedRA.status] || "default"}>{humanize(selectedRA.status)}</Badge>
                </div>

                {/* Action buttons */}
                <div className="flex items-center gap-2 mb-4">
                  {selectedRA.linkedin_url && (
                    <a href={selectedRA.linkedin_url} target="_blank" rel="noopener noreferrer"
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-semibold"
                      style={{ backgroundColor: "#0A66C2", color: "#fff" }}>
                      <ExternalLink size={12} /> Connect on LinkedIn
                    </a>
                  )}
                  {selectedRA.status !== "contacted" ? (
                    <button
                      onClick={async () => {
                        await api.post(`/api/market/reps/${selectedRA.id}/outreach`, {
                          channel: "linkedin", action: "contacted", details: "Marked as contacted"
                        });
                        setSelectedRA({ ...selectedRA, status: "contacted" });
                        fetchRAs();
                      }}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-semibold"
                      style={{ backgroundColor: "#059669", color: "#fff" }}>
                      <Shield size={12} /> Already Contacted
                    </button>
                  ) : (
                    <button
                      onClick={async () => {
                        await api.post(`/api/market/reps/${selectedRA.id}/outreach`, {
                          channel: "system", action: "reverted", details: "Reverted to not contacted"
                        });
                        setSelectedRA({ ...selectedRA, status: "new" });
                        fetchRAs();
                      }}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-semibold"
                      style={{ backgroundColor: "var(--bg-elevated)", color: "var(--text-secondary)", border: "1px solid var(--border-primary)" }}>
                      <X size={12} /> Revert to Not Contacted
                    </button>
                  )}
                </div>

                {/* Score breakdown — collapsed by default, not prominent */}
                <details className="mb-4">
                  <summary className="text-xs cursor-pointer" style={{ color: "var(--text-muted)" }}>Score details</summary>
                  <div className="mt-2 p-2 rounded" style={{ backgroundColor: "var(--bg-elevated)" }}>
                  {[
                    { label: "Title", value: selectedRA.title_score, max: 15, color: "#3B82F6" },
                    { label: "Contact", value: selectedRA.contact_score, max: 15, color: "#10B981" },
                    { label: "Source", value: selectedRA.source_score, max: 10, color: "#F59E0B" },
                    { label: "Geo", value: selectedRA.geo_score, max: 5, color: "#EF4444" },
                    { label: "Retirement", value: selectedRA.retirement_bonus, max: 30, color: "#8B5CF6" },
                  ].map((s) => (
                    <div key={s.label} className="flex items-center gap-2 mb-1 text-xs">
                      <span className="w-16" style={{ color: "var(--text-muted)" }}>{s.label}</span>
                      <div className="flex-1 h-2 rounded-full" style={{ backgroundColor: "var(--bg-card)" }}>
                        <div className="h-2 rounded-full" style={{ width: `${(s.value / s.max) * 100}%`, backgroundColor: s.color }} />
                      </div>
                      <span style={{ color: "var(--text-muted)", minWidth: 30, textAlign: "right" }}>{s.value}/{s.max}</span>
                    </div>
                  ))}
                  </div>
                </details>

                {/* Companies covered */}
                {raCompanyLinks.length > 0 && (
                  <div className="mb-4">
                    <div className="text-xs font-semibold mb-2" style={{ color: "var(--text-primary)" }}>
                      Companies Covered ({raCompanyLinks.length})
                    </div>
                    <div className="space-y-1">
                      {raCompanyLinks.map((link) => (
                        <div key={link.id} className="flex items-center justify-between text-xs py-1 border-b" style={{ borderColor: "var(--border-primary)" }}>
                          <span style={{ color: "var(--text-primary)" }}>{link.company_name}</span>
                          <span style={{ color: "var(--text-muted)" }}>{link.distance_km ? `${Math.round(link.distance_km)}km` : ""}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Outreach history */}
                {raOutreach.length > 0 && (
                  <div>
                    <div className="text-xs font-semibold mb-2" style={{ color: "var(--text-primary)" }}>
                      Outreach History ({raOutreach.length})
                    </div>
                    <div className="space-y-1">
                      {raOutreach.map((o) => (
                        <div key={o.id} className="text-xs py-1 border-b" style={{ borderColor: "var(--border-primary)" }}>
                          <div style={{ color: "var(--text-primary)" }}>{humanize(o.action)} via {humanize(o.channel)}</div>
                          {o.details && <div style={{ color: "var(--text-muted)" }}>{o.details}</div>}
                          <div style={{ color: "var(--text-muted)", fontSize: 10 }}>{new Date(o.performed_at).toLocaleDateString()}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </Card>
          </div>
        )}

        {/* Right: RA map detail panel (slides in) */}
        {selectedRep && !detailOpen && (
          <div
            className="w-1/2 min-w-0 transition-all duration-300 overflow-y-auto"
            style={{ animation: "slideInRight 200ms ease-out" }}
          >
            <Card>
              <div className="p-4">
                <div className="flex items-start justify-between mb-3">
                  <div>
                    <h3 className="text-base font-bold" style={{ color: "var(--text-primary)" }}>
                      {selectedRep.full_name}
                    </h3>
                    <p className="text-sm mt-0.5" style={{ color: "var(--text-secondary)" }}>
                      {selectedRep.job_title}
                    </p>
                    <p className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
                      {selectedRep.company_name} &middot; {selectedRep.city}, {selectedRep.state}
                    </p>
                  </div>
                  <button onClick={closeRepDetail} className="p-1.5 rounded-lg" style={{ color: "var(--text-muted)" }}>
                    <X size={16} />
                  </button>
                </div>

                {/* Contact info */}
                <div className="flex flex-col gap-1 mb-3 p-2 rounded" style={{ backgroundColor: "var(--bg-elevated)" }}>
                  {selectedRep.mobile_number && (
                    <div className="flex items-center gap-2 text-xs">
                      <span style={{ color: "var(--text-muted)" }}>Phone:</span>
                      <a href={`tel:${selectedRep.mobile_number}`} style={{ color: "var(--text-primary)", fontWeight: 500 }}>
                        {selectedRep.mobile_number}
                      </a>
                    </div>
                  )}
                  {selectedRep.linkedin_url && (
                    <div className="flex items-center gap-2 text-xs">
                      <span style={{ color: "var(--text-muted)" }}>LinkedIn:</span>
                      <a href={selectedRep.linkedin_url} target="_blank" rel="noopener noreferrer" style={{ color: "#0A66C2", fontWeight: 500 }}>
                        View Profile
                      </a>
                    </div>
                  )}
                </div>

                {/* BU pills + company type */}
                <div className="flex items-center gap-2 mb-3">
                  <BUPills verticals={selectedRep.verticals} />
                  <span className="text-xs px-2 py-0.5 rounded" style={{
                    backgroundColor: "var(--bg-elevated)", color: "var(--text-secondary)",
                  }}>
                    {selectedRep.company_type}
                  </span>
                  <span className="text-xs" style={{ color: "var(--text-muted)" }}>
                    Score: {selectedRep.final_score}
                  </span>
                </div>

                {/* LinkedIn connect button */}
                {selectedRep.linkedin_url && (
                  <a
                    href={selectedRep.linkedin_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-semibold mb-4"
                    style={{ backgroundColor: "#0A66C2", color: "#fff" }}
                  >
                    <ExternalLink size={12} />
                    Connect on LinkedIn
                  </a>
                )}

                {/* Territory - radius data */}
                {radiusData ? (
                  <div>
                    <div className="text-xs font-semibold mb-2 pb-2 border-b" style={{ color: "var(--text-primary)", borderColor: "var(--border-primary)" }}>
                      Territory (200mi): {radiusData.total_customers} customers, {radiusData.total_facilities} facilities
                    </div>
                    <div className="space-y-0.5">
                      {radiusData.facilities.map((f: any) => (
                        <div
                          key={f.id}
                          className="flex items-center justify-between text-xs py-1.5 border-b cursor-pointer hover:bg-opacity-50"
                          style={{ borderColor: "var(--border-primary)" }}
                          onClick={() => {
                            closeRepDetail();
                            loadCompanyDetail({ id: f.company_id, name: f.company_name } as any);
                          }}
                        >
                          <div className="min-w-0 flex-1">
                            <span className="font-medium hover:underline" style={{ color: "var(--text-primary)" }}>{f.company_name}</span>
                            <span className="ml-2" style={{ color: "var(--text-muted)" }}>
                              {f.city}{f.state ? `, ${f.state}` : ""}
                            </span>
                          </div>
                          <div className="flex items-center gap-2 shrink-0 ml-2">
                            <BUPills verticals={f.verticals} />
                            <span style={{ color: "var(--text-muted)", fontSize: 10 }}>
                              {f.distance_km}km
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                    {radiusData.facilities.length > 0 && (
                      <div className="mt-3 pt-2 border-t" style={{ borderColor: "var(--border-primary)" }}>
                        <div className="text-xs font-semibold mb-1" style={{ color: "var(--text-primary)" }}>Chemistry families nearby:</div>
                        <div className="flex flex-wrap gap-1">
                          {[...new Set(radiusData.facilities.flatMap((f: any) => f.chemistry_families || []))].map((fam: string) => (
                            <span key={fam} className="text-xs px-2 py-0.5 rounded" style={{ backgroundColor: "var(--bg-elevated)", color: "var(--text-secondary)" }}>
                              {fam}
                            </span>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                ) : (
                  <p className="text-xs" style={{ color: "var(--text-muted)" }}>Loading territory data...</p>
                )}
              </div>
            </Card>
          </div>
        )}

        {/* Right: company detail panel (slides in) */}
        {detailOpen && (
          <div
            className="w-1/2 min-w-0 transition-all duration-300 overflow-y-auto"
            style={{ animation: "slideInRight 200ms ease-out" }}
          >
            <Card>
              {/* Header */}
              <div
                className="flex items-start justify-between p-4 border-b"
                style={{ borderColor: "var(--border-primary)" }}
              >
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-1">
                    {selectedCompany.logo_url ? (
                      <img
                        src={selectedCompany.logo_url}
                        alt=""
                        className="w-8 h-8 rounded object-contain shrink-0"
                        style={{
                          background: "#fff",
                          padding: "2px",
                          boxShadow: "0 0 0 1px rgba(0,0,0,0.08)",
                        }}
                      />
                    ) : null}
                    <h2
                      className="text-base font-semibold truncate"
                      style={{ color: "var(--text-primary)" }}
                    >
                      {selectedCompany.name}
                    </h2>
                  </div>

                  {/* Meta row: country, employees, website */}
                  <div className="flex flex-wrap items-center gap-2 text-xs mt-1">
                    {selectedCompany.country && (
                      <span style={{ color: "var(--text-muted)" }}>
                        {selectedCompany.country}
                      </span>
                    )}
                    {selectedCompany.employee_count_range && (
                      <span style={{ color: "var(--text-muted)" }}>
                        {selectedCompany.employee_count_range} employees
                      </span>
                    )}
                    {selectedCompany.website && (
                      <a
                        href={
                          selectedCompany.website.startsWith("http")
                            ? selectedCompany.website
                            : `https://${selectedCompany.website}`
                        }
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

                  {/* BU pills + relationship badge */}
                  <div className="flex flex-wrap items-center gap-2 mt-2">
                    <BUPills verticals={selectedCompany.verticals} />
                    <RelBadge type={selectedCompany.relationship_type} />
                  </div>
                </div>

                <div className="flex items-center gap-2 shrink-0 ml-2">
                  {!selectedCompany.promoted_to_sales_at ? (
                    <button
                      onClick={() => handlePromote(selectedCompany.id)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg transition-colors"
                      style={{ background: "#059669", color: "#fff" }}
                    >
                      <Shield size={13} />
                      Already Contacted
                    </button>
                  ) : (
                    <Badge variant="success">Contacted</Badge>
                  )}
                  <button
                    onClick={closeDetail}
                    className="p-1.5 rounded-lg transition-colors"
                    style={{ color: "var(--text-muted)" }}
                  >
                    <X size={16} />
                  </button>
                </div>
              </div>

              {/* Tabs */}
              <div
                className="flex gap-2 p-3 border-b"
                style={{ borderColor: "var(--border-primary)" }}
              >
                <TabButton tab="facilities" label="Facilities" icon={Factory} />
                <TabButton
                  tab="chemistry"
                  label="Chemistry"
                  icon={FlaskConical}
                />
                <TabButton tab="licenses" label="Licenses" icon={Shield} />
              </div>

              {/* Tab content */}
              <CardContent className="p-4 max-h-[calc(100vh-340px)] overflow-y-auto">
                {detailLoading ? (
                  <div className="space-y-3">
                    <Skeleton className="h-16 w-full" />
                    <Skeleton className="h-16 w-full" />
                    <Skeleton className="h-16 w-full" />
                  </div>
                ) : detailTab === "facilities" ? (
                  <FacilitiesPanel facilities={facilities} />
                ) : detailTab === "chemistry" ? (
                  <ChemistryPanel edges={chemEdges} />
                ) : (
                  <LicensesPanel licenses={licenses} />
                )}
              </CardContent>
            </Card>
          </div>
        )}
      </div>
      </div>

      {/* Slide-in animation */}
      <style jsx>{`
        @keyframes slideInRight {
          from {
            opacity: 0;
            transform: translateX(20px);
          }
          to {
            opacity: 1;
            transform: translateX(0);
          }
        }
      `}</style>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Detail sub-panels
// ---------------------------------------------------------------------------

function FacilitiesPanel({ facilities }: { facilities: MarketFacility[] }) {
  if (facilities.length === 0) {
    return (
      <EmptyState
        icon={Factory}
        title="No facilities found"
        className="py-6"
      />
    );
  }
  return (
    <div className="space-y-3">
      {facilities.map((f) => (
        <div
          key={f.id}
          className="p-3 rounded-lg border"
          style={{
            borderColor: "var(--border-primary)",
            background: "var(--bg-elevated)",
          }}
        >
          <div className="flex items-start justify-between mb-1">
            <span
              className="text-sm font-medium"
              style={{ color: "var(--text-primary)" }}
            >
              {f.name}
            </span>
            {f.facility_type && (
              <Badge variant="outline">{humanize(f.facility_type)}</Badge>
            )}
          </div>
          <p className="text-xs" style={{ color: "var(--text-muted)" }}>
            {[f.city, f.state_province, f.country].filter(Boolean).join(", ")}
          </p>
          <div className="flex gap-2 mt-1.5">
            {f.gmp_status && <Badge variant="success">{f.gmp_status}</Badge>}
            {f.latitude != null && f.longitude != null && (
              <span className="text-xs" style={{ color: "var(--text-muted)" }}>
                {Number(f.latitude).toFixed(2)}, {Number(f.longitude).toFixed(2)}
              </span>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}

function ChemistryPanel({ edges }: { edges: MarketChemistryEdge[] }) {
  if (edges.length === 0) {
    return (
      <EmptyState
        icon={FlaskConical}
        title="No chemistry evidence found"
        className="py-6"
      />
    );
  }
  return (
    <div className="space-y-3">
      {edges.map((e) => (
        <div
          key={e.id}
          className="p-3 rounded-lg border"
          style={{
            borderColor: "var(--border-primary)",
            background: "var(--bg-elevated)",
          }}
        >
          <div className="flex items-start justify-between mb-1">
            <div>
              <span
                className="text-sm font-medium"
                style={{ color: "var(--text-primary)" }}
              >
                {e.molecule_name || e.family_name || "Unknown"}
              </span>
              {e.family_name && e.molecule_name && (
                <span
                  className="text-xs ml-2"
                  style={{ color: "var(--text-muted)" }}
                >
                  ({e.family_name})
                </span>
              )}
            </div>
            <Badge variant={CONFIDENCE_VARIANTS[e.confidence] || "default"}>
              {humanize(e.confidence)}
            </Badge>
          </div>
          {e.usage_context && (
            <p
              className="text-xs mb-1.5"
              style={{ color: "var(--text-secondary)" }}
            >
              Usage: {humanize(e.usage_context)}
            </p>
          )}
          {e.evidence && e.evidence.length > 0 && (
            <div className="mt-2 space-y-1.5">
              {e.evidence.map((ev) => (
                <div
                  key={ev.id}
                  className="flex items-start gap-2 p-2 rounded"
                  style={{ background: "var(--bg-card)" }}
                >
                  <FileText
                    size={12}
                    className="mt-0.5 shrink-0"
                    style={{ color: "var(--text-muted)" }}
                  />
                  <div className="min-w-0">
                    <span
                      className="text-xs font-medium"
                      style={{ color: "var(--text-secondary)" }}
                    >
                      {humanize(ev.source_type)}
                    </span>
                    {ev.excerpt && (
                      <p
                        className="text-xs mt-0.5 line-clamp-2"
                        style={{ color: "var(--text-muted)" }}
                      >
                        {ev.excerpt}
                      </p>
                    )}
                    {ev.source_url && (
                      <a
                        href={ev.source_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-xs mt-0.5"
                        style={{ color: "var(--accent)" }}
                      >
                        <ExternalLink size={10} />
                        Source
                      </a>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Chemistry Search Tab
// ---------------------------------------------------------------------------
function ChemistrySearchTab({
  input,
  setInput,
  suggestionsOpen,
  setSuggestionsOpen,
  suggestions,
  sugLoading,
  onSelect,
  selected,
  usage,
  loading,
  inputRef,
  onCompanyClick,
}: {
  input: string;
  setInput: (v: string) => void;
  suggestionsOpen: boolean;
  setSuggestionsOpen: (v: boolean) => void;
  suggestions: ChemSuggestion[];
  sugLoading: boolean;
  onSelect: (s: ChemSuggestion) => void;
  selected: ChemSuggestion | null;
  usage: ChemUsageResult | null;
  loading: boolean;
  inputRef: React.RefObject<HTMLInputElement>;
  onCompanyClick: (companyId: string, companyName?: string) => void;
}) {
  return (
    <div className="flex flex-col gap-4">
      {/* Search bar with autocomplete */}
      <div className="relative">
        <div
          className="flex items-center gap-2 px-3 py-2 rounded-lg border"
          style={{
            borderColor: "var(--border-primary)",
            background: "var(--bg-elevated)",
          }}
        >
          <FlaskConical size={15} style={{ color: "var(--text-muted)", flexShrink: 0 }} />
          <input
            ref={inputRef}
            type="text"
            placeholder="Search by molecule or family (e.g. phenoxyethanol, salicylates)..."
            value={input}
            onChange={(e) => {
              setInput(e.target.value);
              if (!e.target.value.trim()) setSuggestionsOpen(false);
            }}
            onFocus={() => { if (suggestions.length > 0) setSuggestionsOpen(true); }}
            className="flex-1 bg-transparent text-sm outline-none"
            style={{ color: "var(--text-primary)" }}
            autoComplete="off"
          />
          {sugLoading && (
            <span className="text-xs" style={{ color: "var(--text-muted)" }}>...</span>
          )}
          {input && (
            <button
              onClick={() => {
                setInput("");
                setSuggestionsOpen(false);
              }}
              style={{ color: "var(--text-muted)" }}
            >
              <X size={13} />
            </button>
          )}
        </div>

        {/* Dropdown */}
        {suggestionsOpen && suggestions.length > 0 && (
          <>
            <div
              onClick={() => setSuggestionsOpen(false)}
              style={{ position: "fixed", inset: 0, zIndex: 9998 }}
            />
            <div
              className="absolute mt-1 rounded-lg border shadow-lg overflow-hidden"
              style={{
                background: "#ffffff",
                borderColor: "#e5e7eb",
                zIndex: 9999,
                width: "100%",
                maxHeight: 280,
                overflowY: "auto",
              }}
            >
              {suggestions.map((sug) => (
                <button
                  key={`${sug.kind}-${sug.id}`}
                  onClick={() => onSelect(sug)}
                  className="w-full flex items-center gap-3 px-4 py-2.5 text-left hover:bg-gray-50 border-b"
                  style={{ borderColor: "#f3f4f6" }}
                >
                  <span
                    className="text-xs font-semibold px-1.5 py-0.5 rounded"
                    style={{
                      backgroundColor: sug.kind === "family" ? "#dbeafe" : "#d1fae5",
                      color: sug.kind === "family" ? "#1d4ed8" : "#065f46",
                      flexShrink: 0,
                    }}
                  >
                    {sug.kind === "family" ? "Family" : "Molecule"}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="text-sm font-medium" style={{ color: "#111827" }}>{sug.name}</div>
                    <div className="text-xs" style={{ color: "#6b7280" }}>
                      {sug.kind === "family"
                        ? `${sug.molecules ?? 0} molecule${sug.molecules !== 1 ? "s" : ""}`
                        : [sug.cas && `CAS ${sug.cas}`, sug.family].filter(Boolean).join(" · ")
                      }
                    </div>
                  </div>
                </button>
              ))}
            </div>
          </>
        )}
      </div>

      {/* Empty state when nothing typed */}
      {!selected && !loading && (
        <div className="flex flex-col items-center justify-center py-16 gap-3">
          <FlaskConical size={36} style={{ color: "var(--text-muted)", opacity: 0.4 }} />
          <p className="text-sm" style={{ color: "var(--text-muted)" }}>
            Type a chemistry name to search facilities
          </p>
          <p className="text-xs" style={{ color: "var(--text-muted)", opacity: 0.7 }}>
            Try: phenoxyethanol, salicylates, octocrylene, UV filters
          </p>
        </div>
      )}

      {/* Loading state */}
      {loading && (
        <div className="space-y-3">
          <div className="h-20 rounded-lg animate-pulse" style={{ background: "var(--bg-elevated)" }} />
          <div className="h-20 rounded-lg animate-pulse" style={{ background: "var(--bg-elevated)" }} />
          <div className="h-20 rounded-lg animate-pulse" style={{ background: "var(--bg-elevated)" }} />
        </div>
      )}

      {/* Results */}
      {!loading && usage && (
        <div>
          {/* Summary header */}
          <div className="flex items-center gap-3 mb-4 pb-3 border-b" style={{ borderColor: "var(--border-primary)" }}>
            <FlaskConical size={18} style={{ color: "var(--accent)" }} />
            <div>
              <h3 className="text-base font-semibold" style={{ color: "var(--text-primary)" }}>
                {usage.chemistry.name}
              </h3>
              <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                {usage.facility_count} facilit{usage.facility_count !== 1 ? "ies" : "y"} using this chemistry
                {usage.facilities.length < usage.facility_count && ` (showing ${usage.facilities.length})`}
              </p>
            </div>
            <Badge
              variant="outline"
              style={{ marginLeft: "auto" }}
            >
              {usage.chemistry.kind === "family" ? "Family" : "Molecule"}
            </Badge>
          </div>

          {usage.facilities.length === 0 ? (
            <EmptyState
              icon={FlaskConical}
              title="No facilities found"
              description="No facilities in the database use this chemistry yet."
              className="py-8"
            />
          ) : (
            <div className="space-y-3">
              {usage.facilities.map((fac) => (
                <div
                  key={fac.facility_id}
                  onClick={() =>
                    fac.company_id && onCompanyClick(fac.company_id, fac.company_name)
                  }
                  className="p-4 rounded-lg border cursor-pointer transition-colors duration-150"
                  style={{
                    borderColor: "var(--border-primary)",
                    background: "var(--bg-elevated)",
                  }}
                  onMouseEnter={(e) => {
                    e.currentTarget.style.background = "var(--bg-card-hover)";
                  }}
                  onMouseLeave={(e) => {
                    e.currentTarget.style.background = "var(--bg-elevated)";
                  }}
                >
                  {/* Facility header */}
                  <div className="flex items-start justify-between mb-2">
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span
                          className="text-sm font-semibold hover:underline"
                          style={{ color: "var(--text-primary)" }}
                        >
                          {fac.company_name}
                        </span>
                        {fac.company_vertical && (
                          <BUPills verticals={[fac.company_vertical]} />
                        )}
                      </div>
                      <div className="text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
                        {fac.facility_name}
                        {(fac.city || fac.country) && (
                          <span style={{ color: "var(--text-muted)" }}>
                            {" · "}
                            {[fac.city, fac.state_province, fac.country].filter(Boolean).join(", ")}
                          </span>
                        )}
                      </div>
                    </div>
                    <Badge
                      variant={CONFIDENCE_VARIANTS[fac.confidence] || "default"}
                      style={{ flexShrink: 0, marginLeft: 8 }}
                    >
                      {humanize(fac.confidence)}
                    </Badge>
                  </div>

                  {/* Nearby reps */}
                  {fac.nearby_reps.length > 0 && (
                    <div className="mt-2 pt-2 border-t" style={{ borderColor: "var(--border-primary)" }}>
                      <p className="text-xs mb-1.5" style={{ color: "var(--text-muted)" }}>
                        Nearby RAs
                      </p>
                      <div className="flex flex-wrap gap-2">
                        {fac.nearby_reps.map((rep) => (
                          <div
                            key={rep.id}
                            className="flex items-center gap-1.5 px-2 py-1 rounded text-xs"
                            style={{
                              background: "var(--bg-card)",
                              border: "1px solid var(--border-primary)",
                            }}
                          >
                            <Users size={10} style={{ color: "var(--text-muted)", flexShrink: 0 }} />
                            <span style={{ color: "var(--text-primary)", fontWeight: 500 }}>{rep.name}</span>
                            {rep.title && (
                              <span style={{ color: "var(--text-muted)" }}>{rep.title}</span>
                            )}
                            <span
                              className="px-1 rounded"
                              style={{
                                backgroundColor: "var(--bg-elevated)",
                                color: "var(--text-muted)",
                                fontSize: 10,
                              }}
                            >
                              {rep.distance_km}km
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function LicensesPanel({ licenses }: { licenses: MarketLicense[] }) {
  if (licenses.length === 0) {
    return (
      <EmptyState
        icon={Shield}
        title="No licenses found"
        className="py-6"
      />
    );
  }

  const licColumns: Column[] = [
    {
      key: "license_type",
      label: "Type",
      render: (row: MarketLicense) => (
        <span className="text-xs font-medium">{humanize(row.license_type)}</span>
      ),
    },
    { key: "license_number", label: "Number" },
    {
      key: "status",
      label: "Status",
      render: (row: MarketLicense) => (
        <Badge
          variant={
            row.status === "active"
              ? "success"
              : row.status === "expired"
                ? "error"
                : "warning"
          }
        >
          {humanize(row.status)}
        </Badge>
      ),
    },
    {
      key: "expiry_date",
      label: "Expires",
      render: (row: MarketLicense) =>
        row.expiry_date
          ? new Date(row.expiry_date).toLocaleDateString()
          : "\u2014",
    },
    {
      key: "regulator_url",
      label: "Source",
      render: (row: MarketLicense) => {
        if (!row.regulator_url) return <span style={{ color: "var(--text-muted)" }}>{"\u2014"}</span>;
        // Don't show generic URLs that go to a landing page
        const isGeneric = row.regulator_url.endsWith("/medicines") || row.regulator_url.endsWith("/inspections/");
        if (isGeneric) return <span className="text-xs" style={{ color: "var(--text-muted)" }}>{humanize(row.license_type)}</span>;
        return (
          <a href={row.regulator_url} target="_blank" rel="noopener noreferrer"
            className="text-xs flex items-center gap-1" style={{ color: "var(--accent)" }}>
            View <ExternalLink size={11} />
          </a>
        );
      },
    },
  ];

  return <DataTable columns={licColumns} data={licenses} />;
}
