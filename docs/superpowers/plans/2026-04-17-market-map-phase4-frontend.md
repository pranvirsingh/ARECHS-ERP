# Market Map Phase 4: Frontend Screens

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build all 7 Market Map frontend screens (6 routes, screens 6+7 share `/market/reps`). Master-detail single-page patterns for Company Explorer and Rep Finder. No page-hopping -- every workflow completes in one screen.

**Architecture:** Next.js 14 App Router, `"use client"` pages, `fetchWithAuth` via `@/lib/api`, existing component library (`DataTable`, `Badge`, `PageHeader`, `KpiCard`, `Card`). Leaflet for map views. CSS variables for theming (dark-mode compatible).

**Tech Stack:** TypeScript, React 18, Next.js 14, TailwindCSS, lucide-react, Leaflet (react-leaflet), recharts (optional for heatmap)

**Spec:** `docs/superpowers/specs/2026-04-17-market-map-design.md` -- Frontend screens section

**Depends on:** Phase 0 (schema + module scaffold) must be complete. Backend API endpoints at `/api/market/*` must exist. If backend endpoints are not yet wired, pages should still render with empty states and loading skeletons.

**Subsequent plans:**
- Phase 5: Playwright LinkedIn integration (real browser streaming into Rep Finder center panel)
- Phase 6: Promotion + outreach wiring (events, email sequence enrollment)

---

## File Map

| Action | File | Responsibility |
|---|---|---|
| Create | `frontend/app/(app)/market/page.tsx` | Coverage Dashboard |
| Create | `frontend/app/(app)/market/companies/page.tsx` | Company Explorer (master-detail single page) |
| Create | `frontend/app/(app)/market/chemistry/page.tsx` | Chemistry Explorer |
| Create | `frontend/app/(app)/market/promote/page.tsx` | Promotion Queue |
| Create | `frontend/app/(app)/market/reps/page.tsx` | Rep Finder (2-panel + LinkedIn sub-page placeholder) |
| Create | `frontend/app/(app)/market/pipeline/page.tsx` | Pipeline Admin |
| Create | `frontend/lib/market-types.ts` | Shared TypeScript interfaces for all market screens |
| Modify | `frontend/components/layout/Sidebar.tsx` | Add Market Map nav group with all 6 sub-items |

---

### Task 1: Shared TypeScript interfaces

**Files:**
- Create: `frontend/lib/market-types.ts`

- [ ] **Step 1: Write all shared interfaces**

Create `frontend/lib/market-types.ts`:

```typescript
// ── Market Map shared types ──────────────────────────────────────────

export interface MarketCompany {
  id: string;
  name: string;
  name_aliases: string[] | null;
  country: string;
  website: string | null;
  verticals: string[];
  company_type: string;
  tier: string;
  employee_count_range: string | null;
  revenue_range: string | null;
  linkedin_url: string | null;
  description: string | null;
  tags: string[] | null;
  logo_url: string | null;
  is_existing_customer: boolean;
  promoted_to_sales_at: string | null;
  sales_distributor_id: string | null;
  facilities_count?: number;
  chemistry_edges_count?: number;
  best_confidence?: string;
  created_at: string;
  updated_at: string;
}

export interface MarketFacility {
  id: string;
  company_id: string;
  name: string;
  address: string | null;
  city: string | null;
  state_province: string | null;
  country: string;
  latitude: number | null;
  longitude: number | null;
  facility_type: string;
  gmp_status: string | null;
  chemistry_edges_count?: number;
}

export interface MarketLicense {
  id: string;
  facility_id: string;
  license_type: string;
  license_number: string | null;
  regulator_url: string | null;
  issued_date: string | null;
  expiry_date: string | null;
  status: string;
}

export interface MarketChemistryEdge {
  id: string;
  facility_id: string;
  molecule_id: string | null;
  family_id: string;
  confidence: string;
  usage_context: string | null;
  estimated_volume_kg: number | null;
  first_seen_at: string;
  last_confirmed_at: string;
  molecule_name?: string;
  family_name?: string;
  evidence?: MarketEvidence[];
}

export interface MarketEvidence {
  id: string;
  chemistry_edge_id: string;
  source_type: string;
  source_id: string | null;
  source_url: string | null;
  excerpt: string | null;
  extracted_at: string;
}

export interface MarketChemistryFamily {
  id: string;
  name: string;
  description: string | null;
  hs_codes: string[] | null;
  molecule_count?: number;
  edge_count?: number;
}

export interface MarketChemistryMolecule {
  id: string;
  family_id: string;
  cas_number: string;
  iupac_name: string | null;
  common_names: string[] | null;
  molecular_formula: string | null;
  family_name?: string;
  edge_count?: number;
}

export interface MarketRepCandidate {
  id: string;
  full_name: string;
  first_name: string | null;
  last_name: string | null;
  job_title: string | null;
  headline: string | null;
  company_name: string | null;
  company_domain: string | null;
  email: string | null;
  personal_email: string | null;
  linkedin_url: string | null;
  mobile_number: string | null;
  city: string | null;
  state_province: string | null;
  country: string | null;
  vertical_fit: string[] | null;
  source_type: string;
  graduation_year: number | null;
  estimated_age: number | null;
  retirement_tier: string | null;
  contact_score: number;
  title_score: number;
  source_score: number;
  geo_score: number;
  retirement_bonus: number;
  final_score: number;
  status: string;
  converted_contact_id: string | null;
  found_at: string;
  last_contacted_at: string | null;
}

export interface MarketRepCompanyLink {
  id: string;
  rep_id: string;
  company_id: string;
  facility_id: string | null;
  distance_km: number;
  match_score: number;
  is_primary: boolean;
  company_name?: string;
  company_country?: string;
  chemistry_summary?: string;
  best_confidence?: string;
}

export interface MarketRepOutreach {
  id: string;
  rep_id: string;
  channel: string;
  action: string;
  details: string | null;
  performed_by: string | null;
  performed_at: string;
  performer_name?: string;
}

export interface MarketSourceRun {
  id: string;
  source_type: string;
  started_at: string;
  completed_at: string | null;
  status: string;
  rows_fetched: number;
  rows_new: number;
  rows_updated: number;
  error_message: string | null;
}

export interface MarketCandidate {
  id: string;
  source_run_id: string;
  source_type: string;
  raw_name: string;
  raw_address: string | null;
  raw_country: string | null;
  resolved_company_id: string | null;
  resolved_facility_id: string | null;
  resolution_method: string | null;
  resolution_score: number | null;
}

export interface MarketCoverageSnapshot {
  id: string;
  snapshot_date: string;
  vertical: string;
  tier: string;
  country: string;
  companies_count: number;
  facilities_count: number;
  chemistry_edges_count: number;
  confirmed_edges_count: number;
  source_types_active: string[] | null;
}

export interface MarketDashboardStats {
  total_companies: number;
  total_facilities: number;
  total_chemistry_edges: number;
  companies_mtd_delta: number;
  facilities_mtd_delta: number;
  edges_mtd_delta: number;
  coverage_by_vertical_tier: CoverageCell[];
  country_breakdown: CountryRow[];
  recent_source_runs: MarketSourceRun[];
}

export interface CoverageCell {
  vertical: string;
  tier: string;
  companies_count: number;
  target_pct: number;
}

export interface CountryRow {
  country: string;
  companies: number;
  facilities: number;
  confirmed_edges: number;
  probable_edges: number;
}

export interface PromotionCandidate {
  company: MarketCompany;
  chemistry_families: string[];
  best_confidence: string;
  facilities_count: number;
  rule_match_reasons: string[];
}

export interface ApifyCostSummary {
  month: string;
  leads_enriched: number;
  credits_used: number;
  estimated_cost_usd: number;
}

// ── Constants ──────────────────────────────────────────────────────────

export const VERTICALS = ["pharma", "hpc", "ff"] as const;
export const TIERS = ["tier_1", "tier_2", "tier_3"] as const;
export const CONFIDENCE_LEVELS = ["confirmed", "probable", "possible"] as const;
export const COMPANY_TYPES = ["manufacturer", "distributor", "cmo", "brand_owner", "trader"] as const;
export const REP_STATUSES = ["new", "contacted", "interested", "converted", "rejected"] as const;
export const RETIREMENT_TIERS = ["tier_1", "tier_2", "tier_3", "active"] as const;

export const VERTICAL_LABELS: Record<string, string> = {
  pharma: "Pharma",
  hpc: "HPC",
  ff: "F&F",
};

export const TIER_LABELS: Record<string, string> = {
  tier_1: "Tier 1",
  tier_2: "Tier 2",
  tier_3: "Tier 3",
};

export const CONFIDENCE_VARIANTS: Record<string, "success" | "warning" | "default"> = {
  confirmed: "success",
  probable: "warning",
  possible: "default",
};

export const REP_STATUS_VARIANTS: Record<string, "default" | "info" | "warning" | "success" | "error"> = {
  new: "default",
  contacted: "info",
  interested: "warning",
  converted: "success",
  rejected: "error",
};

export const RETIREMENT_TIER_LABELS: Record<string, string> = {
  tier_1: "60+ (Tier 1)",
  tier_2: "55-59 (Tier 2)",
  tier_3: "50-54 (Tier 3)",
  active: "Active (<50)",
};

export const SOURCE_RUN_STATUS_VARIANTS: Record<string, "success" | "warning" | "error" | "info"> = {
  running: "info",
  completed: "success",
  failed: "error",
};
```

**Commit:** `market frontend: add shared TypeScript interfaces for all market screens`

---

### Task 2: Sidebar navigation entry

**Files:**
- Modify: `frontend/components/layout/Sidebar.tsx`

- [ ] **Step 1: Add Market Map nav group to Sidebar**

In `frontend/components/layout/Sidebar.tsx`, add the `Map` import from lucide-react alongside existing imports:

```typescript
import {
  LayoutDashboard,
  Truck,
  Factory,
  ShoppingCart,
  Package,
  ClipboardCheck,
  FlaskConical,
  Globe,
  Users,
  Send,
  UserCog,
  Landmark,
  FileText,
  BarChart3,
  Settings,
  ChevronDown,
  ChevronRight,
  Map,
  type LucideIcon,
} from "lucide-react";
```

Then add a new nav group after the "Commercial" group (before "Back Office"). Insert this object into the `NAV_GROUPS` array between the "Commercial" group and the "Back Office" group:

```typescript
  {
    label: "Intelligence",
    items: [
      {
        label: "Market Map",
        href: "/market",
        icon: Map,
        subItems: [
          { label: "Dashboard", href: "/market" },
          { label: "Companies", href: "/market/companies" },
          { label: "Chemistry", href: "/market/chemistry" },
          { label: "Promotion Queue", href: "/market/promote" },
          { label: "Rep Finder", href: "/market/reps" },
          { label: "Pipeline Admin", href: "/market/pipeline" },
        ],
      },
    ],
  },
```

**Commit:** `market frontend: add Market Map nav group to sidebar`

---

### Task 3: Coverage Dashboard (`/market/page.tsx`)

**Files:**
- Create: `frontend/app/(app)/market/page.tsx`

- [ ] **Step 1: Create the dashboard page**

Create `frontend/app/(app)/market/page.tsx`:

```tsx
"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { KpiCard } from "@/components/ui/kpi-card";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { DataTable, Column } from "@/components/ui/data-table";
import { Skeleton } from "@/components/ui/loading";
import { humanize } from "@/lib/utils";
import {
  Building2,
  Factory,
  Link2,
  Globe,
  Activity,
  Clock,
  CheckCircle,
  AlertCircle,
} from "lucide-react";
import {
  MarketDashboardStats,
  CoverageCell,
  CountryRow,
  MarketSourceRun,
  VERTICAL_LABELS,
  TIER_LABELS,
  SOURCE_RUN_STATUS_VARIANTS,
} from "@/lib/market-types";

export default function MarketDashboardPage() {
  const [stats, setStats] = useState<MarketDashboardStats | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get("/api/market/dashboard")
      .then(async (resp) => {
        if (resp.ok) setStats(await resp.json());
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div>
        <Skeleton className="h-8 w-64 mb-6" />
        <div className="grid grid-cols-3 gap-4 mb-6">
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
        </div>
        <Skeleton className="h-64 mb-6" />
        <Skeleton className="h-48" />
      </div>
    );
  }

  const s = stats || {
    total_companies: 0,
    total_facilities: 0,
    total_chemistry_edges: 0,
    companies_mtd_delta: 0,
    facilities_mtd_delta: 0,
    edges_mtd_delta: 0,
    coverage_by_vertical_tier: [],
    country_breakdown: [],
    recent_source_runs: [],
  };

  // Build coverage heatmap grid: rows = verticals, cols = tiers
  const coverageMap: Record<string, Record<string, CoverageCell>> = {};
  for (const cell of s.coverage_by_vertical_tier) {
    if (!coverageMap[cell.vertical]) coverageMap[cell.vertical] = {};
    coverageMap[cell.vertical][cell.tier] = cell;
  }

  const sourceRunColumns: Column[] = [
    {
      key: "source_type",
      label: "Source",
      sortable: true,
      render: (row: MarketSourceRun) => (
        <span className="font-medium" style={{ color: "var(--text-primary)" }}>
          {humanize(row.source_type)}
        </span>
      ),
    },
    {
      key: "status",
      label: "Status",
      sortable: true,
      render: (row: MarketSourceRun) => (
        <Badge variant={SOURCE_RUN_STATUS_VARIANTS[row.status] || "default"}>
          {humanize(row.status)}
        </Badge>
      ),
    },
    { key: "rows_fetched", label: "Fetched", sortable: true },
    { key: "rows_new", label: "New", sortable: true },
    { key: "rows_updated", label: "Updated", sortable: true },
    {
      key: "started_at",
      label: "Last Run",
      sortable: true,
      render: (row: MarketSourceRun) =>
        row.started_at
          ? new Date(row.started_at).toLocaleString()
          : "\u2014",
    },
    {
      key: "error_message",
      label: "Error",
      render: (row: MarketSourceRun) =>
        row.error_message ? (
          <span
            className="text-xs truncate max-w-[200px] inline-block"
            style={{ color: "var(--error)" }}
            title={row.error_message}
          >
            {row.error_message.slice(0, 60)}
            {row.error_message.length > 60 ? "..." : ""}
          </span>
        ) : null,
    },
  ];

  const countryColumns: Column[] = [
    {
      key: "country",
      label: "Country",
      sortable: true,
      render: (row: CountryRow) => (
        <span className="font-medium" style={{ color: "var(--text-primary)" }}>
          {row.country}
        </span>
      ),
    },
    { key: "companies", label: "Companies", sortable: true },
    { key: "facilities", label: "Facilities", sortable: true },
    { key: "confirmed_edges", label: "Confirmed", sortable: true },
    { key: "probable_edges", label: "Probable", sortable: true },
  ];

  return (
    <div>
      <PageHeader
        title="Market Map"
        subtitle="Addressable market coverage across Pharma, HPC, and F&F"
        breadcrumbs={[{ label: "Market Map" }]}
      />

      {/* Summary KPIs */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
        <KpiCard
          title="Companies"
          value={s.total_companies.toLocaleString()}
          icon={Building2}
          trend={
            s.companies_mtd_delta !== 0
              ? { value: s.companies_mtd_delta, label: "MTD" }
              : undefined
          }
        />
        <KpiCard
          title="Facilities"
          value={s.total_facilities.toLocaleString()}
          icon={Factory}
          trend={
            s.facilities_mtd_delta !== 0
              ? { value: s.facilities_mtd_delta, label: "MTD" }
              : undefined
          }
        />
        <KpiCard
          title="Chemistry Edges"
          value={s.total_chemistry_edges.toLocaleString()}
          icon={Link2}
          trend={
            s.edges_mtd_delta !== 0
              ? { value: s.edges_mtd_delta, label: "MTD" }
              : undefined
          }
        />
      </div>

      {/* Coverage Heatmap */}
      <Card className="mb-6">
        <CardHeader>
          <CardTitle>Coverage Heatmap (Vertical x Tier)</CardTitle>
        </CardHeader>
        <CardContent>
          {s.coverage_by_vertical_tier.length === 0 ? (
            <p className="text-sm py-4" style={{ color: "var(--text-muted)" }}>
              No coverage data yet. Run source adapters to populate.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr
                    className="border-b"
                    style={{ borderColor: "var(--border-primary)" }}
                  >
                    <th
                      className="px-4 py-2 text-left text-xs font-medium uppercase"
                      style={{ color: "var(--text-muted)" }}
                    >
                      Vertical
                    </th>
                    {(["tier_1", "tier_2", "tier_3"] as const).map((t) => (
                      <th
                        key={t}
                        className="px-4 py-2 text-left text-xs font-medium uppercase"
                        style={{ color: "var(--text-muted)" }}
                      >
                        {TIER_LABELS[t]}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {(["pharma", "hpc", "ff"] as const).map((v) => (
                    <tr
                      key={v}
                      className="border-b"
                      style={{ borderColor: "var(--border-subtle)" }}
                    >
                      <td
                        className="px-4 py-3 font-medium"
                        style={{ color: "var(--text-primary)" }}
                      >
                        {VERTICAL_LABELS[v]}
                      </td>
                      {(["tier_1", "tier_2", "tier_3"] as const).map((t) => {
                        const cell = coverageMap[v]?.[t];
                        const pct = cell?.target_pct ?? 0;
                        const count = cell?.companies_count ?? 0;
                        return (
                          <td key={t} className="px-4 py-3">
                            <div className="flex items-center gap-3">
                              <div
                                className="flex-1 h-3 rounded-full overflow-hidden"
                                style={{ background: "var(--bg-elevated)" }}
                              >
                                <div
                                  className="h-full rounded-full transition-all duration-500"
                                  style={{
                                    width: `${Math.min(pct, 100)}%`,
                                    background:
                                      pct >= 80
                                        ? "var(--success)"
                                        : pct >= 40
                                        ? "var(--warning)"
                                        : "var(--error)",
                                  }}
                                />
                              </div>
                              <span
                                className="text-xs w-16 text-right tabular-nums"
                                style={{ color: "var(--text-secondary)" }}
                              >
                                {count} ({pct.toFixed(0)}%)
                              </span>
                            </div>
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Country Breakdown */}
      <Card className="mb-6">
        <CardHeader>
          <CardTitle>Tier 1 Country Breakdown</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <DataTable
            columns={countryColumns}
            data={s.country_breakdown}
            emptyMessage="No country data available"
            emptyIcon={Globe}
          />
        </CardContent>
      </Card>

      {/* Pipeline Health */}
      <Card>
        <CardHeader>
          <CardTitle>Pipeline Health (Recent Source Runs)</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <DataTable
            columns={sourceRunColumns}
            data={s.recent_source_runs}
            emptyMessage="No source runs yet"
            emptyIcon={Activity}
          />
        </CardContent>
      </Card>
    </div>
  );
}
```

**Commit:** `market frontend: add Coverage Dashboard page`

---

### Task 4: Company Explorer (`/market/companies/page.tsx`)

**Files:**
- Create: `frontend/app/(app)/market/companies/page.tsx`

This is the most complex screen. Master-detail single page with left panel (list + filters + map toggle) and right panel (company detail slides in).

- [ ] **Step 1: Create the Company Explorer page**

Create `frontend/app/(app)/market/companies/page.tsx`:

```tsx
"use client";

import { useEffect, useState, useCallback } from "react";
import { api, unwrapList } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { DataTable, Column } from "@/components/ui/data-table";
import { PageHeader } from "@/components/ui/page-header";
import { Skeleton } from "@/components/ui/loading";
import { EmptyState } from "@/components/ui/empty-state";
import { humanize } from "@/lib/utils";
import {
  Building2,
  Factory,
  FlaskConical,
  FileText,
  Users,
  ExternalLink,
  ArrowUpRight,
  X,
  List,
  MapIcon,
  Search,
  Filter,
  Download,
  ChevronRight,
  Shield,
  Linkedin,
  Globe,
} from "lucide-react";
import {
  MarketCompany,
  MarketFacility,
  MarketChemistryEdge,
  MarketLicense,
  MarketChemistryFamily,
  VERTICALS,
  TIERS,
  VERTICAL_LABELS,
  TIER_LABELS,
  CONFIDENCE_VARIANTS,
  CONFIDENCE_LEVELS,
} from "@/lib/market-types";

interface CompanyPerson {
  name: string;
  title: string | null;
  company: string | null;
}

type DetailTab = "facilities" | "chemistry" | "licenses" | "people";

export default function CompanyExplorerPage() {
  // ── List state ──
  const [companies, setCompanies] = useState<MarketCompany[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const pageSize = 25;

  // ── Filters ──
  const [search, setSearch] = useState("");
  const [verticalFilter, setVerticalFilter] = useState("");
  const [tierFilter, setTierFilter] = useState("");
  const [countryFilter, setCountryFilter] = useState("");
  const [confidenceFilter, setConfidenceFilter] = useState("");
  const [promotedFilter, setPromotedFilter] = useState("");
  const [existingFilter, setExistingFilter] = useState("");
  const [familyFilter, setFamilyFilter] = useState("");
  const [showFilters, setShowFilters] = useState(false);

  // ── View mode ──
  const [viewMode, setViewMode] = useState<"list" | "map">("list");

  // ── Detail panel state ──
  const [selectedCompany, setSelectedCompany] = useState<MarketCompany | null>(
    null
  );
  const [detailTab, setDetailTab] = useState<DetailTab>("facilities");
  const [facilities, setFacilities] = useState<MarketFacility[]>([]);
  const [chemEdges, setChemEdges] = useState<MarketChemistryEdge[]>([]);
  const [licenses, setLicenses] = useState<MarketLicense[]>([]);
  const [people, setPeople] = useState<CompanyPerson[]>([]);
  const [detailLoading, setDetailLoading] = useState(false);

  // ── Chemistry families for filter dropdown ──
  const [families, setFamilies] = useState<MarketChemistryFamily[]>([]);

  // Load families on mount
  useEffect(() => {
    api
      .get("/api/market/chemistry/families")
      .then(async (resp) => {
        if (resp.ok) {
          const json = await resp.json();
          setFamilies(unwrapList<MarketChemistryFamily>(json));
        }
      })
      .catch(() => {});
  }, []);

  // ── Fetch company list ──
  const fetchCompanies = useCallback(() => {
    setLoading(true);
    const params = new URLSearchParams();
    if (search) params.set("search", search);
    if (verticalFilter) params.set("vertical", verticalFilter);
    if (tierFilter) params.set("tier", tierFilter);
    if (countryFilter) params.set("country", countryFilter);
    if (confidenceFilter) params.set("min_confidence", confidenceFilter);
    if (promotedFilter) params.set("promoted", promotedFilter);
    if (existingFilter) params.set("existing_customer", existingFilter);
    if (familyFilter) params.set("family_id", familyFilter);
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
  }, [
    search,
    verticalFilter,
    tierFilter,
    countryFilter,
    confidenceFilter,
    promotedFilter,
    existingFilter,
    familyFilter,
    page,
  ]);

  useEffect(() => {
    fetchCompanies();
  }, [fetchCompanies]);

  // ── Load company detail ──
  const loadCompanyDetail = useCallback((company: MarketCompany) => {
    setSelectedCompany(company);
    setDetailTab("facilities");
    setDetailLoading(true);

    Promise.all([
      api.get(`/api/market/companies/${company.id}/facilities`),
      api.get(`/api/market/companies/${company.id}/chemistry-edges`),
      api.get(`/api/market/companies/${company.id}/licenses`),
      api.get(`/api/market/companies/${company.id}/people`),
    ])
      .then(async ([fResp, cResp, lResp, pResp]) => {
        if (fResp.ok) setFacilities(await fResp.json());
        if (cResp.ok) setChemEdges(await cResp.json());
        if (lResp.ok) setLicenses(await lResp.json());
        if (pResp.ok) setPeople(await pResp.json());
      })
      .catch(() => {})
      .finally(() => setDetailLoading(false));
  }, []);

  const closeDetail = () => {
    setSelectedCompany(null);
    setFacilities([]);
    setChemEdges([]);
    setLicenses([]);
    setPeople([]);
  };

  // ── Promote handler ──
  const handlePromote = async (companyId: string) => {
    const resp = await api.post(`/api/market/companies/${companyId}/promote`, {});
    if (resp.ok) {
      fetchCompanies();
      if (selectedCompany?.id === companyId) {
        const updated = await resp.json();
        setSelectedCompany(updated);
      }
    }
  };

  // ── Table columns ──
  const columns: Column[] = [
    {
      key: "name",
      label: "Company",
      sortable: true,
      render: (row: MarketCompany) => (
        <div className="flex items-center gap-2">
          {row.logo_url ? (
            <img
              src={row.logo_url}
              alt=""
              className="w-6 h-6 rounded object-contain"
              style={{ background: "#fff", padding: "1px" }}
            />
          ) : (
            <div
              className="w-6 h-6 rounded flex items-center justify-center"
              style={{ background: "var(--bg-elevated)" }}
            >
              <Building2 size={12} style={{ color: "var(--text-muted)" }} />
            </div>
          )}
          <span className="font-medium" style={{ color: "var(--text-primary)" }}>
            {row.name}
          </span>
        </div>
      ),
    },
    { key: "country", label: "Country", sortable: true },
    {
      key: "verticals",
      label: "Verticals",
      render: (row: MarketCompany) => (
        <div className="flex flex-wrap gap-1">
          {(row.verticals || []).map((v) => (
            <Badge key={v} variant="outline">
              {VERTICAL_LABELS[v] || v}
            </Badge>
          ))}
        </div>
      ),
    },
    {
      key: "tier",
      label: "Tier",
      sortable: true,
      render: (row: MarketCompany) => (
        <Badge variant="default">{TIER_LABELS[row.tier] || row.tier}</Badge>
      ),
    },
    {
      key: "facilities_count",
      label: "Sites",
      sortable: true,
    },
    {
      key: "chemistry_edges_count",
      label: "Chem Edges",
      sortable: true,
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
          "\u2014"
        ),
    },
    {
      key: "promoted_to_sales_at",
      label: "Status",
      render: (row: MarketCompany) => (
        <div className="flex gap-1">
          {row.promoted_to_sales_at && (
            <Badge variant="success">Promoted</Badge>
          )}
          {row.is_existing_customer && (
            <Badge variant="info">Customer</Badge>
          )}
        </div>
      ),
    },
  ];

  // ── Tab button helper ──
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
        background:
          detailTab === tab ? "var(--accent)" : "var(--bg-card)",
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

  // ── Select helper ──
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
      className="px-2 py-1.5 rounded-lg border text-xs outline-none"
      style={{
        borderColor: "var(--border-primary)",
        background: "var(--bg-card)",
        color: "var(--text-primary)",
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

  const detailOpen = selectedCompany !== null;

  return (
    <div>
      <PageHeader
        title="Company Explorer"
        subtitle={`${total.toLocaleString()} companies mapped`}
        breadcrumbs={[
          { label: "Market Map", href: "/market" },
          { label: "Companies" },
        ]}
        actions={
          <div className="flex items-center gap-2">
            <button
              onClick={() => setShowFilters(!showFilters)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg border transition-colors"
              style={{
                borderColor: showFilters
                  ? "var(--accent)"
                  : "var(--border-primary)",
                background: showFilters
                  ? "var(--accent)"
                  : "var(--bg-card)",
                color: showFilters ? "#fff" : "var(--text-secondary)",
              }}
            >
              <Filter size={13} />
              Filters
            </button>
            <div
              className="inline-flex rounded-lg border"
              style={{ borderColor: "var(--border-primary)" }}
            >
              <button
                onClick={() => setViewMode("list")}
                className="px-2 py-1.5 rounded-l-lg transition-colors"
                style={{
                  background:
                    viewMode === "list"
                      ? "var(--accent)"
                      : "var(--bg-card)",
                  color: viewMode === "list" ? "#fff" : "var(--text-secondary)",
                }}
              >
                <List size={14} />
              </button>
              <button
                onClick={() => setViewMode("map")}
                className="px-2 py-1.5 rounded-r-lg transition-colors"
                style={{
                  background:
                    viewMode === "map"
                      ? "var(--accent)"
                      : "var(--bg-card)",
                  color: viewMode === "map" ? "#fff" : "var(--text-secondary)",
                }}
              >
                <MapIcon size={14} />
              </button>
            </div>
          </div>
        }
      />

      {/* Filter bar */}
      {showFilters && (
        <div
          className="flex flex-wrap gap-2 mb-4 p-3 rounded-lg border"
          style={{
            borderColor: "var(--border-primary)",
            background: "var(--bg-card)",
          }}
        >
          <div className="flex-1 min-w-[200px]">
            <input
              type="text"
              placeholder="Search by name, website..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              className="w-full px-2 py-1.5 rounded-lg border text-xs outline-none"
              style={{
                borderColor: "var(--border-primary)",
                background: "var(--bg-elevated)",
                color: "var(--text-primary)",
              }}
            />
          </div>
          <FilterSelect
            value={verticalFilter}
            onChange={setVerticalFilter}
            placeholder="All Verticals"
            options={VERTICALS.map((v) => ({
              value: v,
              label: VERTICAL_LABELS[v],
            }))}
          />
          <FilterSelect
            value={tierFilter}
            onChange={setTierFilter}
            placeholder="All Tiers"
            options={TIERS.map((t) => ({
              value: t,
              label: TIER_LABELS[t],
            }))}
          />
          <input
            type="text"
            placeholder="Country (ISO)"
            value={countryFilter}
            onChange={(e) => {
              setCountryFilter(e.target.value.toUpperCase());
              setPage(1);
            }}
            className="w-20 px-2 py-1.5 rounded-lg border text-xs outline-none"
            style={{
              borderColor: "var(--border-primary)",
              background: "var(--bg-elevated)",
              color: "var(--text-primary)",
            }}
          />
          <FilterSelect
            value={familyFilter}
            onChange={setFamilyFilter}
            placeholder="All Chemistry"
            options={families.map((f) => ({
              value: f.id,
              label: f.name,
            }))}
          />
          <FilterSelect
            value={confidenceFilter}
            onChange={setConfidenceFilter}
            placeholder="Min Confidence"
            options={CONFIDENCE_LEVELS.map((c) => ({
              value: c,
              label: humanize(c),
            }))}
          />
          <FilterSelect
            value={promotedFilter}
            onChange={setPromotedFilter}
            placeholder="Promotion"
            options={[
              { value: "true", label: "Promoted" },
              { value: "false", label: "Not Promoted" },
            ]}
          />
          <FilterSelect
            value={existingFilter}
            onChange={setExistingFilter}
            placeholder="Customer"
            options={[
              { value: "true", label: "Existing" },
              { value: "false", label: "Non-customer" },
            ]}
          />
        </div>
      )}

      {/* Main content: list + detail panel */}
      <div className="flex gap-4">
        {/* Left panel: company list */}
        <div
          className={
            detailOpen
              ? "w-1/2 min-w-0 transition-all duration-300"
              : "w-full transition-all duration-300"
          }
        >
          {viewMode === "list" ? (
            <DataTable
              columns={
                detailOpen
                  ? columns.filter((c) =>
                      ["name", "country", "tier", "best_confidence"].includes(
                        c.key
                      )
                    )
                  : columns
              }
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
          ) : (
            <Card>
              <CardContent className="p-4">
                <div
                  className="rounded-lg overflow-hidden"
                  style={{
                    height: "500px",
                    background: "var(--bg-elevated)",
                  }}
                >
                  <p
                    className="flex items-center justify-center h-full text-sm"
                    style={{ color: "var(--text-muted)" }}
                  >
                    Map view requires Leaflet. Install react-leaflet to
                    enable.
                    <br />
                    Companies will be plotted by facility lat/lng.
                  </p>
                </div>
              </CardContent>
            </Card>
          )}
        </div>

        {/* Right panel: company detail (slides in) */}
        {detailOpen && (
          <div
            className="w-1/2 min-w-0 transition-all duration-300"
            style={{
              animation: "slideInRight 200ms ease-out",
            }}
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
                        className="w-8 h-8 rounded object-contain"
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
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span style={{ color: "var(--text-muted)" }}>
                      {selectedCompany.country}
                    </span>
                    {(selectedCompany.verticals || []).map((v) => (
                      <Badge key={v} variant="outline">
                        {VERTICAL_LABELS[v] || v}
                      </Badge>
                    ))}
                    {selectedCompany.employee_count_range && (
                      <span style={{ color: "var(--text-muted)" }}>
                        {selectedCompany.employee_count_range} employees
                      </span>
                    )}
                    {selectedCompany.revenue_range && (
                      <span style={{ color: "var(--text-muted)" }}>
                        {selectedCompany.revenue_range} revenue
                      </span>
                    )}
                  </div>
                  <div className="flex flex-wrap items-center gap-2 mt-2">
                    {selectedCompany.promoted_to_sales_at ? (
                      <Badge variant="success">Promoted</Badge>
                    ) : (
                      <Badge variant="default">Not Promoted</Badge>
                    )}
                    {selectedCompany.is_existing_customer && (
                      <Badge variant="info">Existing Customer</Badge>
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
                        className="inline-flex items-center gap-1 text-xs"
                        style={{ color: "var(--accent)" }}
                      >
                        <Globe size={11} />
                        Website
                      </a>
                    )}
                    {selectedCompany.linkedin_url && (
                      <a
                        href={selectedCompany.linkedin_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-xs"
                        style={{ color: "var(--accent)" }}
                      >
                        <Linkedin size={11} />
                        LinkedIn
                      </a>
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0 ml-2">
                  {!selectedCompany.promoted_to_sales_at && (
                    <button
                      onClick={() => handlePromote(selectedCompany.id)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg text-white transition-colors"
                      style={{ background: "var(--accent)" }}
                    >
                      <ArrowUpRight size={13} />
                      Promote to Sales
                    </button>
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
                <TabButton tab="people" label="People" icon={Users} />
              </div>

              {/* Tab content */}
              <CardContent className="p-4 max-h-[calc(100vh-300px)] overflow-y-auto">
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
                ) : detailTab === "licenses" ? (
                  <LicensesPanel licenses={licenses} />
                ) : (
                  <PeoplePanel people={people} />
                )}
              </CardContent>
            </Card>
          </div>
        )}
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

// ── Detail sub-panels ────────────────────────────────────────────────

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
            <Badge variant="outline">{humanize(f.facility_type)}</Badge>
          </div>
          <p className="text-xs" style={{ color: "var(--text-muted)" }}>
            {[f.city, f.state_province, f.country].filter(Boolean).join(", ")}
          </p>
          <div className="flex gap-2 mt-1.5">
            {f.gmp_status && (
              <Badge variant="success">{f.gmp_status}</Badge>
            )}
            {f.chemistry_edges_count != null && f.chemistry_edges_count > 0 && (
              <span
                className="text-xs"
                style={{ color: "var(--text-muted)" }}
              >
                {f.chemistry_edges_count} chemistry edges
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
            <p className="text-xs mb-1.5" style={{ color: "var(--text-secondary)" }}>
              Usage: {humanize(e.usage_context)}
            </p>
          )}
          {/* Evidence trail */}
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
      label: "Link",
      render: (row: MarketLicense) =>
        row.regulator_url ? (
          <a
            href={row.regulator_url}
            target="_blank"
            rel="noopener noreferrer"
            style={{ color: "var(--accent)" }}
          >
            <ExternalLink size={13} />
          </a>
        ) : null,
    },
  ];

  return <DataTable columns={licColumns} data={licenses} />;
}

function PeoplePanel({ people }: { people: CompanyPerson[] }) {
  if (people.length === 0) {
    return (
      <EmptyState
        icon={Users}
        title="No people data"
        description="Run Apollo org search to discover employees at this company."
        className="py-6"
      />
    );
  }

  const cols: Column[] = [
    { key: "name", label: "Name", sortable: true },
    { key: "title", label: "Title", sortable: true },
  ];

  return <DataTable columns={cols} data={people} />;
}
```

**Commit:** `market frontend: add Company Explorer master-detail single page`

---

### Task 5: Chemistry Explorer (`/market/chemistry/page.tsx`)

**Files:**
- Create: `frontend/app/(app)/market/chemistry/page.tsx`

- [ ] **Step 1: Create the Chemistry Explorer page**

Create `frontend/app/(app)/market/chemistry/page.tsx`:

```tsx
"use client";

import { useEffect, useState, useCallback } from "react";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { DataTable, Column } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/loading";
import { humanize } from "@/lib/utils";
import {
  FlaskConical,
  ChevronRight,
  Building2,
  ArrowLeft,
} from "lucide-react";
import {
  MarketChemistryFamily,
  MarketChemistryMolecule,
  MarketCompany,
  VERTICAL_LABELS,
  CONFIDENCE_VARIANTS,
} from "@/lib/market-types";

interface CoverageStats {
  total_buyers: number;
  currently_selling_to: number;
  not_promoted: number;
}

type ViewLevel = "families" | "molecules" | "companies";

export default function ChemistryExplorerPage() {
  const [families, setFamilies] = useState<MarketChemistryFamily[]>([]);
  const [molecules, setMolecules] = useState<MarketChemistryMolecule[]>([]);
  const [companies, setCompanies] = useState<MarketCompany[]>([]);
  const [coverageStats, setCoverageStats] = useState<CoverageStats | null>(null);
  const [loading, setLoading] = useState(true);

  const [viewLevel, setViewLevel] = useState<ViewLevel>("families");
  const [selectedFamily, setSelectedFamily] =
    useState<MarketChemistryFamily | null>(null);
  const [selectedMolecule, setSelectedMolecule] =
    useState<MarketChemistryMolecule | null>(null);

  // ── Filters ──
  const [countryFilter, setCountryFilter] = useState("");
  const [verticalFilter, setVerticalFilter] = useState("");
  const [confidenceFilter, setConfidenceFilter] = useState("");

  // Load families on mount
  useEffect(() => {
    api
      .get("/api/market/chemistry/families")
      .then(async (resp) => {
        if (resp.ok) {
          const json = await resp.json();
          setFamilies(unwrapList<MarketChemistryFamily>(json));
        }
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  // Load molecules when family is selected
  const selectFamily = useCallback((family: MarketChemistryFamily) => {
    setSelectedFamily(family);
    setSelectedMolecule(null);
    setViewLevel("molecules");
    setLoading(true);

    api
      .get(`/api/market/chemistry/families/${family.id}/molecules`)
      .then(async (resp) => {
        if (resp.ok) {
          const json = await resp.json();
          setMolecules(unwrapList<MarketChemistryMolecule>(json));
        }
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  // Load companies when molecule is selected
  const selectMolecule = useCallback(
    (molecule: MarketChemistryMolecule) => {
      setSelectedMolecule(molecule);
      setViewLevel("companies");
      setLoading(true);

      const params = new URLSearchParams();
      params.set("molecule_id", molecule.id);
      if (countryFilter) params.set("country", countryFilter);
      if (verticalFilter) params.set("vertical", verticalFilter);
      if (confidenceFilter) params.set("min_confidence", confidenceFilter);

      Promise.all([
        api.get(
          `/api/market/chemistry/molecules/${molecule.id}/companies?${params.toString()}`
        ),
        api.get(
          `/api/market/chemistry/molecules/${molecule.id}/coverage-stats`
        ),
      ])
        .then(async ([cResp, sResp]) => {
          if (cResp.ok) {
            const json = await cResp.json();
            setCompanies(unwrapList<MarketCompany>(json));
          }
          if (sResp.ok) setCoverageStats(await sResp.json());
        })
        .catch(() => {})
        .finally(() => setLoading(false));
    },
    [countryFilter, verticalFilter, confidenceFilter]
  );

  const goBack = () => {
    if (viewLevel === "companies") {
      setViewLevel("molecules");
      setSelectedMolecule(null);
      setCoverageStats(null);
    } else if (viewLevel === "molecules") {
      setViewLevel("families");
      setSelectedFamily(null);
    }
  };

  const companyColumns: Column[] = [
    {
      key: "name",
      label: "Company",
      sortable: true,
      render: (row: MarketCompany) => (
        <span className="font-medium" style={{ color: "var(--text-primary)" }}>
          {row.name}
        </span>
      ),
    },
    { key: "country", label: "Country", sortable: true },
    {
      key: "verticals",
      label: "Verticals",
      render: (row: MarketCompany) => (
        <div className="flex gap-1">
          {(row.verticals || []).map((v) => (
            <Badge key={v} variant="outline">
              {VERTICAL_LABELS[v] || v}
            </Badge>
          ))}
        </div>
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
          "\u2014"
        ),
    },
    {
      key: "is_existing_customer",
      label: "Status",
      render: (row: MarketCompany) => (
        <div className="flex gap-1">
          {row.is_existing_customer && (
            <Badge variant="info">Customer</Badge>
          )}
          {row.promoted_to_sales_at && (
            <Badge variant="success">Promoted</Badge>
          )}
        </div>
      ),
    },
  ];

  // ── Breadcrumb trail ──
  const breadcrumbParts = [
    { label: "All Families", onClick: () => { setViewLevel("families"); setSelectedFamily(null); setSelectedMolecule(null); setCoverageStats(null); } },
  ];
  if (selectedFamily) {
    breadcrumbParts.push({
      label: selectedFamily.name,
      onClick: () => {
        selectFamily(selectedFamily);
      },
    });
  }
  if (selectedMolecule) {
    breadcrumbParts.push({
      label:
        selectedMolecule.common_names?.[0] || selectedMolecule.cas_number,
      onClick: () => {},
    });
  }

  return (
    <div>
      <PageHeader
        title="Chemistry Explorer"
        subtitle="Browse chemistry families, molecules, and companies that use them"
        breadcrumbs={[
          { label: "Market Map", href: "/market" },
          { label: "Chemistry" },
        ]}
      />

      {/* Drill-down breadcrumb */}
      <div className="flex items-center gap-1 mb-4 text-sm">
        {breadcrumbParts.map((part, idx) => (
          <span key={idx} className="flex items-center gap-1">
            {idx > 0 && (
              <ChevronRight
                size={14}
                style={{ color: "var(--text-faint)" }}
              />
            )}
            <button
              onClick={part.onClick}
              className="transition-colors"
              style={{
                color:
                  idx === breadcrumbParts.length - 1
                    ? "var(--text-primary)"
                    : "var(--text-muted)",
              }}
              disabled={idx === breadcrumbParts.length - 1}
            >
              {part.label}
            </button>
          </span>
        ))}
      </div>

      {/* Back button when drilled in */}
      {viewLevel !== "families" && (
        <button
          onClick={goBack}
          className="inline-flex items-center gap-1.5 mb-4 text-xs font-medium transition-colors"
          style={{ color: "var(--accent)" }}
        >
          <ArrowLeft size={13} />
          Back
        </button>
      )}

      {/* Coverage stat bar */}
      {coverageStats && selectedMolecule && (
        <Card className="mb-4">
          <CardContent className="py-3 px-4">
            <p className="text-sm" style={{ color: "var(--text-primary)" }}>
              <strong>
                {coverageStats.total_buyers.toLocaleString()}
              </strong>{" "}
              known buyers of{" "}
              <strong>
                {selectedMolecule.common_names?.[0] ||
                  selectedMolecule.cas_number}
              </strong>
              . Currently selling to{" "}
              <strong>{coverageStats.currently_selling_to}</strong> (
              {coverageStats.total_buyers > 0
                ? (
                    (coverageStats.currently_selling_to /
                      coverageStats.total_buyers) *
                    100
                  ).toFixed(1)
                : 0}
              %). Not yet promoted:{" "}
              <strong>{coverageStats.not_promoted}</strong> (
              {coverageStats.total_buyers > 0
                ? (
                    (coverageStats.not_promoted /
                      coverageStats.total_buyers) *
                    100
                  ).toFixed(1)
                : 0}
              %).
            </p>
          </CardContent>
        </Card>
      )}

      {/* Filters for company-level view */}
      {viewLevel === "companies" && (
        <div className="flex gap-2 mb-4">
          <input
            type="text"
            placeholder="Country (ISO)"
            value={countryFilter}
            onChange={(e) => setCountryFilter(e.target.value.toUpperCase())}
            className="w-24 px-2 py-1.5 rounded-lg border text-xs outline-none"
            style={{
              borderColor: "var(--border-primary)",
              background: "var(--bg-card)",
              color: "var(--text-primary)",
            }}
          />
          <select
            value={verticalFilter}
            onChange={(e) => setVerticalFilter(e.target.value)}
            className="px-2 py-1.5 rounded-lg border text-xs outline-none"
            style={{
              borderColor: "var(--border-primary)",
              background: "var(--bg-card)",
              color: "var(--text-primary)",
            }}
          >
            <option value="">All Verticals</option>
            <option value="pharma">Pharma</option>
            <option value="hpc">HPC</option>
            <option value="ff">F&F</option>
          </select>
          <select
            value={confidenceFilter}
            onChange={(e) => setConfidenceFilter(e.target.value)}
            className="px-2 py-1.5 rounded-lg border text-xs outline-none"
            style={{
              borderColor: "var(--border-primary)",
              background: "var(--bg-card)",
              color: "var(--text-primary)",
            }}
          >
            <option value="">Min Confidence</option>
            <option value="confirmed">Confirmed</option>
            <option value="probable">Probable</option>
            <option value="possible">Possible</option>
          </select>
          <button
            onClick={() => {
              if (selectedMolecule) selectMolecule(selectedMolecule);
            }}
            className="px-3 py-1.5 text-xs font-medium rounded-lg text-white"
            style={{ background: "var(--accent)" }}
          >
            Apply
          </button>
        </div>
      )}

      {/* Main content */}
      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <Skeleton className="h-32" />
          <Skeleton className="h-32" />
          <Skeleton className="h-32" />
        </div>
      ) : viewLevel === "families" ? (
        /* Family cards */
        families.length === 0 ? (
          <EmptyState
            icon={FlaskConical}
            title="No chemistry families found"
            description="Seed chemistry data to populate families."
          />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {families.map((f) => (
              <Card
                key={f.id}
                className="cursor-pointer transition-all hover:shadow-md"
                onClick={() => selectFamily(f)}
              >
                <CardContent className="p-4">
                  <div className="flex items-start justify-between mb-2">
                    <div className="flex items-center gap-2">
                      <div
                        className="w-8 h-8 rounded-lg flex items-center justify-center"
                        style={{ background: "var(--bg-elevated)" }}
                      >
                        <FlaskConical
                          size={16}
                          style={{ color: "var(--accent)" }}
                        />
                      </div>
                      <h3
                        className="text-sm font-semibold"
                        style={{ color: "var(--text-primary)" }}
                      >
                        {f.name}
                      </h3>
                    </div>
                    <ChevronRight
                      size={16}
                      style={{ color: "var(--text-muted)" }}
                    />
                  </div>
                  {f.description && (
                    <p
                      className="text-xs mb-2 line-clamp-2"
                      style={{ color: "var(--text-muted)" }}
                    >
                      {f.description}
                    </p>
                  )}
                  <div className="flex gap-3 text-xs">
                    <span style={{ color: "var(--text-secondary)" }}>
                      {f.molecule_count ?? 0} molecules
                    </span>
                    <span style={{ color: "var(--text-secondary)" }}>
                      {f.edge_count ?? 0} edges
                    </span>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        )
      ) : viewLevel === "molecules" ? (
        /* Molecule list */
        molecules.length === 0 ? (
          <EmptyState
            icon={FlaskConical}
            title="No molecules in this family"
          />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {molecules.map((m) => (
              <Card
                key={m.id}
                className="cursor-pointer transition-all hover:shadow-md"
                onClick={() => selectMolecule(m)}
              >
                <CardContent className="p-4">
                  <div className="flex items-start justify-between">
                    <div>
                      <h4
                        className="text-sm font-medium"
                        style={{ color: "var(--text-primary)" }}
                      >
                        {m.common_names?.[0] || m.iupac_name || m.cas_number}
                      </h4>
                      <p
                        className="text-xs mt-0.5"
                        style={{ color: "var(--text-muted)" }}
                      >
                        CAS: {m.cas_number}
                      </p>
                      {m.molecular_formula && (
                        <p
                          className="text-xs"
                          style={{ color: "var(--text-muted)" }}
                        >
                          {m.molecular_formula}
                        </p>
                      )}
                    </div>
                    <div className="text-right">
                      <span
                        className="text-sm font-semibold"
                        style={{ color: "var(--accent)" }}
                      >
                        {m.edge_count ?? 0}
                      </span>
                      <p
                        className="text-xs"
                        style={{ color: "var(--text-muted)" }}
                      >
                        edges
                      </p>
                    </div>
                  </div>
                  {m.common_names && m.common_names.length > 1 && (
                    <div className="flex flex-wrap gap-1 mt-2">
                      {m.common_names.slice(1).map((n) => (
                        <Badge key={n} variant="outline">
                          {n}
                        </Badge>
                      ))}
                    </div>
                  )}
                </CardContent>
              </Card>
            ))}
          </div>
        )
      ) : (
        /* Company table for selected molecule */
        <DataTable
          columns={companyColumns}
          data={companies}
          emptyMessage="No companies found using this molecule"
          emptyIcon={Building2}
        />
      )}
    </div>
  );
}
```

**Commit:** `market frontend: add Chemistry Explorer with family/molecule/company drill-down`

---

### Task 6: Promotion Queue (`/market/promote/page.tsx`)

**Files:**
- Create: `frontend/app/(app)/market/promote/page.tsx`

- [ ] **Step 1: Create the Promotion Queue page**

Create `frontend/app/(app)/market/promote/page.tsx`:

```tsx
"use client";

import { useEffect, useState, useCallback } from "react";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/loading";
import { humanize } from "@/lib/utils";
import {
  ArrowUpRight,
  Building2,
  XCircle,
  CheckCircle,
  Settings2,
  ChevronDown,
  ChevronUp,
} from "lucide-react";
import {
  PromotionCandidate,
  VERTICAL_LABELS,
  CONFIDENCE_VARIANTS,
} from "@/lib/market-types";

interface PromotionRules {
  min_confidence: string;
  required_verticals: string[];
  exclude_existing_customers: boolean;
  target_countries: string[];
}

export default function PromotionQueuePage() {
  const [candidates, setCandidates] = useState<PromotionCandidate[]>([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [promoting, setPromoting] = useState<Set<string>>(new Set());
  const [showRules, setShowRules] = useState(false);
  const [rules, setRules] = useState<PromotionRules>({
    min_confidence: "probable",
    required_verticals: [],
    exclude_existing_customers: true,
    target_countries: [],
  });

  const fetchCandidates = useCallback(() => {
    setLoading(true);
    const params = new URLSearchParams();
    params.set("min_confidence", rules.min_confidence);
    if (rules.exclude_existing_customers)
      params.set("exclude_existing", "true");

    api
      .get(`/api/market/promote/queue?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) {
          const json = await resp.json();
          setCandidates(unwrapList<PromotionCandidate>(json));
        }
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [rules]);

  useEffect(() => {
    fetchCandidates();
  }, [fetchCandidates]);

  const toggleSelect = (id: string) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleSelectAll = () => {
    if (selected.size === candidates.length) {
      setSelected(new Set());
    } else {
      setSelected(new Set(candidates.map((c) => c.company.id)));
    }
  };

  const promoteOne = async (companyId: string) => {
    setPromoting((prev) => new Set(prev).add(companyId));
    const resp = await api.post(
      `/api/market/companies/${companyId}/promote`,
      {}
    );
    if (resp.ok) {
      setCandidates((prev) =>
        prev.filter((c) => c.company.id !== companyId)
      );
      setSelected((prev) => {
        const next = new Set(prev);
        next.delete(companyId);
        return next;
      });
    }
    setPromoting((prev) => {
      const next = new Set(prev);
      next.delete(companyId);
      return next;
    });
  };

  const dismissOne = async (companyId: string) => {
    const resp = await api.post(
      `/api/market/companies/${companyId}/dismiss`,
      {}
    );
    if (resp.ok) {
      setCandidates((prev) =>
        prev.filter((c) => c.company.id !== companyId)
      );
    }
  };

  const bulkPromote = async () => {
    const ids = Array.from(selected);
    for (const id of ids) {
      await promoteOne(id);
    }
  };

  return (
    <div>
      <PageHeader
        title="Promotion Queue"
        subtitle={`${candidates.length} companies ready for promotion to sales`}
        breadcrumbs={[
          { label: "Market Map", href: "/market" },
          { label: "Promotion Queue" },
        ]}
        actions={
          <div className="flex items-center gap-2">
            <button
              onClick={() => setShowRules(!showRules)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg border transition-colors"
              style={{
                borderColor: "var(--border-primary)",
                background: "var(--bg-card)",
                color: "var(--text-secondary)",
              }}
            >
              <Settings2 size={13} />
              Rules
              {showRules ? (
                <ChevronUp size={12} />
              ) : (
                <ChevronDown size={12} />
              )}
            </button>
            {selected.size > 0 && (
              <button
                onClick={bulkPromote}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg text-white transition-colors"
                style={{ background: "var(--accent)" }}
              >
                <ArrowUpRight size={13} />
                Promote Selected ({selected.size})
              </button>
            )}
          </div>
        }
      />

      {/* Rules panel */}
      {showRules && (
        <Card className="mb-4">
          <CardContent className="p-4">
            <div className="flex flex-wrap gap-4 items-end">
              <div>
                <label
                  className="block text-xs font-medium mb-1"
                  style={{ color: "var(--text-muted)" }}
                >
                  Min Confidence
                </label>
                <select
                  value={rules.min_confidence}
                  onChange={(e) =>
                    setRules({ ...rules, min_confidence: e.target.value })
                  }
                  className="px-2 py-1.5 rounded-lg border text-xs"
                  style={{
                    borderColor: "var(--border-primary)",
                    background: "var(--bg-elevated)",
                    color: "var(--text-primary)",
                  }}
                >
                  <option value="confirmed">Confirmed</option>
                  <option value="probable">Probable</option>
                  <option value="possible">Possible</option>
                </select>
              </div>
              <div className="flex items-center gap-2">
                <input
                  type="checkbox"
                  id="exclude-existing"
                  checked={rules.exclude_existing_customers}
                  onChange={(e) =>
                    setRules({
                      ...rules,
                      exclude_existing_customers: e.target.checked,
                    })
                  }
                />
                <label
                  htmlFor="exclude-existing"
                  className="text-xs"
                  style={{ color: "var(--text-secondary)" }}
                >
                  Exclude existing customers
                </label>
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Select all */}
      {candidates.length > 0 && (
        <div className="flex items-center gap-3 mb-3">
          <button
            onClick={toggleSelectAll}
            className="text-xs font-medium"
            style={{ color: "var(--accent)" }}
          >
            {selected.size === candidates.length
              ? "Deselect All"
              : "Select All"}
          </button>
          <span className="text-xs" style={{ color: "var(--text-muted)" }}>
            {selected.size} of {candidates.length} selected
          </span>
        </div>
      )}

      {/* Candidate list */}
      {loading ? (
        <div className="space-y-3">
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
        </div>
      ) : candidates.length === 0 ? (
        <EmptyState
          icon={Building2}
          title="No companies in the promotion queue"
          description="Adjust rules or run more source adapters to populate the queue."
        />
      ) : (
        <div className="space-y-3">
          {candidates.map((c) => (
            <Card key={c.company.id}>
              <CardContent className="p-4">
                <div className="flex items-start gap-3">
                  {/* Checkbox */}
                  <input
                    type="checkbox"
                    checked={selected.has(c.company.id)}
                    onChange={() => toggleSelect(c.company.id)}
                    className="mt-1"
                  />

                  {/* Info */}
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-1">
                      <span
                        className="text-sm font-semibold"
                        style={{ color: "var(--text-primary)" }}
                      >
                        {c.company.name}
                      </span>
                      <span
                        className="text-xs"
                        style={{ color: "var(--text-muted)" }}
                      >
                        {c.company.country}
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-1.5 mb-2">
                      {(c.company.verticals || []).map((v) => (
                        <Badge key={v} variant="outline">
                          {VERTICAL_LABELS[v] || v}
                        </Badge>
                      ))}
                      <Badge
                        variant={
                          CONFIDENCE_VARIANTS[c.best_confidence] || "default"
                        }
                      >
                        {humanize(c.best_confidence)}
                      </Badge>
                      <span
                        className="text-xs"
                        style={{ color: "var(--text-muted)" }}
                      >
                        {c.facilities_count} sites
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-1">
                      {c.chemistry_families.map((f) => (
                        <Badge key={f} variant="info">
                          {f}
                        </Badge>
                      ))}
                    </div>
                    {c.rule_match_reasons.length > 0 && (
                      <div className="mt-1.5">
                        {c.rule_match_reasons.map((r, i) => (
                          <span
                            key={i}
                            className="text-xs mr-2"
                            style={{ color: "var(--text-muted)" }}
                          >
                            {r}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Actions */}
                  <div className="flex items-center gap-2 shrink-0">
                    <button
                      onClick={() => promoteOne(c.company.id)}
                      disabled={promoting.has(c.company.id)}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium rounded-lg text-white transition-colors disabled:opacity-50"
                      style={{ background: "var(--success)" }}
                    >
                      <CheckCircle size={13} />
                      Approve
                    </button>
                    <button
                      onClick={() => dismissOne(c.company.id)}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium rounded-lg transition-colors"
                      style={{
                        background: "var(--bg-elevated)",
                        color: "var(--text-secondary)",
                      }}
                    >
                      <XCircle size={13} />
                      Dismiss
                    </button>
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
```

**Commit:** `market frontend: add Promotion Queue page with approve/dismiss/bulk actions`

---

### Task 7: Rep Finder (`/market/reps/page.tsx`)

**Files:**
- Create: `frontend/app/(app)/market/reps/page.tsx`

This is the second-most complex screen. Two-panel single page with left panel (search + results) and center panel (rep detail, companies covered, outreach history). LinkedIn sub-page is a panel transition within the center panel (Phase 5 does the actual Playwright integration; here we build the panel transition structure + placeholder).

- [ ] **Step 1: Create the Rep Finder page**

Create `frontend/app/(app)/market/reps/page.tsx`:

```tsx
"use client";

import { useEffect, useState, useCallback } from "react";
import { api, unwrapList } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { DataTable, Column } from "@/components/ui/data-table";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/loading";
import { humanize } from "@/lib/utils";
import {
  Users,
  Search,
  User,
  Building2,
  MapPin,
  Mail,
  Phone,
  Linkedin,
  ArrowLeft,
  Send,
  MessageSquarePlus,
  Clock,
  ExternalLink,
  Trophy,
  Target,
  Briefcase,
  Globe,
  Shield,
} from "lucide-react";
import {
  MarketRepCandidate,
  MarketRepCompanyLink,
  MarketRepOutreach,
  MarketChemistryFamily,
  VERTICALS,
  VERTICAL_LABELS,
  RETIREMENT_TIERS,
  RETIREMENT_TIER_LABELS,
  REP_STATUS_VARIANTS,
  CONFIDENCE_VARIANTS,
} from "@/lib/market-types";

type CenterView = "detail" | "linkedin";

export default function RepFinderPage() {
  // ── Left panel: search + results ──
  const [reps, setReps] = useState<MarketRepCandidate[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const pageSize = 25;

  // Search filters
  const [searchQuery, setSearchQuery] = useState("");
  const [familyFilter, setFamilyFilter] = useState("");
  const [countryFilter, setCountryFilter] = useState("");
  const [verticalFilter, setVerticalFilter] = useState("");
  const [titleKeywords, setTitleKeywords] = useState("");
  const [radiusMiles, setRadiusMiles] = useState("200");

  // Chemistry families for filter
  const [families, setFamilies] = useState<MarketChemistryFamily[]>([]);

  // ── Center panel ──
  const [selectedRep, setSelectedRep] = useState<MarketRepCandidate | null>(
    null
  );
  const [centerView, setCenterView] = useState<CenterView>("detail");
  const [companyLinks, setCompanyLinks] = useState<MarketRepCompanyLink[]>(
    []
  );
  const [outreachHistory, setOutreachHistory] = useState<MarketRepOutreach[]>(
    []
  );
  const [detailLoading, setDetailLoading] = useState(false);

  // ── Note dialog ──
  const [showNoteForm, setShowNoteForm] = useState(false);
  const [noteText, setNoteText] = useState("");

  // ── Selected for bulk ──
  const [bulkSelected, setBulkSelected] = useState<Set<string>>(new Set());

  // Load families on mount
  useEffect(() => {
    api
      .get("/api/market/chemistry/families")
      .then(async (resp) => {
        if (resp.ok) {
          const json = await resp.json();
          setFamilies(unwrapList<MarketChemistryFamily>(json));
        }
      })
      .catch(() => {});
  }, []);

  // ── Search reps ──
  const searchReps = useCallback(() => {
    setLoading(true);
    const params = new URLSearchParams();
    if (searchQuery) params.set("search", searchQuery);
    if (familyFilter) params.set("family_id", familyFilter);
    if (countryFilter) params.set("country", countryFilter);
    if (verticalFilter) params.set("vertical", verticalFilter);
    if (titleKeywords) params.set("title_keywords", titleKeywords);
    if (radiusMiles) params.set("radius_miles", radiusMiles);
    params.set("page", String(page));
    params.set("page_size", String(pageSize));

    api
      .get(`/api/market/reps?${params.toString()}`)
      .then(async (resp) => {
        if (resp.ok) {
          const json = await resp.json();
          setReps(unwrapList<MarketRepCandidate>(json));
          setTotal(json?.total ?? 0);
        }
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [
    searchQuery,
    familyFilter,
    countryFilter,
    verticalFilter,
    titleKeywords,
    radiusMiles,
    page,
  ]);

  useEffect(() => {
    searchReps();
  }, [searchReps]);

  // ── Load rep detail ──
  const loadRepDetail = useCallback((rep: MarketRepCandidate) => {
    setSelectedRep(rep);
    setCenterView("detail");
    setDetailLoading(true);
    setShowNoteForm(false);
    setNoteText("");

    Promise.all([
      api.get(`/api/market/reps/${rep.id}/companies`),
      api.get(`/api/market/reps/${rep.id}/outreach`),
    ])
      .then(async ([cResp, oResp]) => {
        if (cResp.ok) setCompanyLinks(await cResp.json());
        if (oResp.ok) setOutreachHistory(await oResp.json());
      })
      .catch(() => {})
      .finally(() => setDetailLoading(false));
  }, []);

  // ── Actions ──
  const enrollInSequence = async (repId: string) => {
    const resp = await api.post(`/api/market/reps/${repId}/enroll`, {});
    if (resp.ok && selectedRep?.id === repId) {
      loadRepDetail(selectedRep);
    }
  };

  const addNote = async () => {
    if (!selectedRep || !noteText.trim()) return;
    const resp = await api.post(
      `/api/market/reps/${selectedRep.id}/outreach`,
      {
        channel: "phone",
        action: "note_added",
        details: noteText.trim(),
      }
    );
    if (resp.ok) {
      setNoteText("");
      setShowNoteForm(false);
      loadRepDetail(selectedRep);
    }
  };

  const openLinkedIn = () => {
    setCenterView("linkedin");
    // Log the profile view
    if (selectedRep) {
      api.post(`/api/market/reps/${selectedRep.id}/outreach`, {
        channel: "linkedin",
        action: "linkedin_profile_opened",
        details: selectedRep.linkedin_url,
      });
    }
  };

  const bulkEnroll = async () => {
    for (const id of Array.from(bulkSelected)) {
      await api.post(`/api/market/reps/${id}/enroll`, {});
    }
    setBulkSelected(new Set());
    searchReps();
  };

  // ── Score breakdown helper ──
  const ScoreBar = ({
    label,
    value,
    max,
  }: {
    label: string;
    value: number;
    max: number;
  }) => (
    <div className="flex items-center gap-2">
      <span
        className="text-xs w-24 shrink-0"
        style={{ color: "var(--text-muted)" }}
      >
        {label}
      </span>
      <div
        className="flex-1 h-2 rounded-full overflow-hidden"
        style={{ background: "var(--bg-elevated)" }}
      >
        <div
          className="h-full rounded-full"
          style={{
            width: `${max > 0 ? (value / max) * 100 : 0}%`,
            background: "var(--accent)",
          }}
        />
      </div>
      <span
        className="text-xs w-10 text-right tabular-nums"
        style={{ color: "var(--text-secondary)" }}
      >
        {value}/{max}
      </span>
    </div>
  );

  // ── Rep list columns (condensed for left panel) ──
  const repColumns: Column[] = [
    {
      key: "full_name",
      label: "Name",
      sortable: true,
      render: (row: MarketRepCandidate) => (
        <div>
          <span
            className="text-sm font-medium block"
            style={{ color: "var(--text-primary)" }}
          >
            {row.full_name}
          </span>
          <span
            className="text-xs"
            style={{ color: "var(--text-muted)" }}
          >
            {row.job_title || "\u2014"}
          </span>
        </div>
      ),
    },
    {
      key: "company_name",
      label: "Company",
      sortable: true,
      render: (row: MarketRepCandidate) => (
        <span className="text-xs" style={{ color: "var(--text-secondary)" }}>
          {row.company_name || "\u2014"}
        </span>
      ),
    },
    {
      key: "final_score",
      label: "Score",
      sortable: true,
      render: (row: MarketRepCandidate) => (
        <span
          className="text-sm font-bold tabular-nums"
          style={{
            color:
              row.final_score >= 40
                ? "var(--success)"
                : "var(--text-secondary)",
          }}
        >
          {row.final_score}
        </span>
      ),
    },
    {
      key: "retirement_tier",
      label: "Retirement",
      render: (row: MarketRepCandidate) =>
        row.retirement_tier ? (
          <Badge
            variant={
              row.retirement_tier === "tier_1"
                ? "error"
                : row.retirement_tier === "tier_2"
                ? "warning"
                : row.retirement_tier === "tier_3"
                ? "info"
                : "default"
            }
          >
            {RETIREMENT_TIER_LABELS[row.retirement_tier] ||
              row.retirement_tier}
          </Badge>
        ) : (
          "\u2014"
        ),
    },
    {
      key: "status",
      label: "Status",
      render: (row: MarketRepCandidate) => (
        <Badge variant={REP_STATUS_VARIANTS[row.status] || "default"}>
          {humanize(row.status)}
        </Badge>
      ),
    },
  ];

  const hasSelection = selectedRep !== null;

  return (
    <div>
      <PageHeader
        title="Rep Finder"
        subtitle="Find and recruit representative agents near target companies"
        breadcrumbs={[
          { label: "Market Map", href: "/market" },
          { label: "Rep Finder" },
        ]}
      />

      <div className="flex gap-4" style={{ minHeight: "calc(100vh - 180px)" }}>
        {/* ── Left Panel: Search + Results ── */}
        <div
          className={
            hasSelection
              ? "w-2/5 min-w-0 shrink-0 transition-all duration-300"
              : "w-full transition-all duration-300"
          }
        >
          {/* Search form */}
          <Card className="mb-3">
            <CardContent className="p-3">
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="text"
                  placeholder="Search name..."
                  value={searchQuery}
                  onChange={(e) => {
                    setSearchQuery(e.target.value);
                    setPage(1);
                  }}
                  className="col-span-2 px-2 py-1.5 rounded-lg border text-xs outline-none"
                  style={{
                    borderColor: "var(--border-primary)",
                    background: "var(--bg-elevated)",
                    color: "var(--text-primary)",
                  }}
                />
                <select
                  value={familyFilter}
                  onChange={(e) => {
                    setFamilyFilter(e.target.value);
                    setPage(1);
                  }}
                  className="px-2 py-1.5 rounded-lg border text-xs outline-none"
                  style={{
                    borderColor: "var(--border-primary)",
                    background: "var(--bg-elevated)",
                    color: "var(--text-primary)",
                  }}
                >
                  <option value="">All Chemistry</option>
                  {families.map((f) => (
                    <option key={f.id} value={f.id}>
                      {f.name}
                    </option>
                  ))}
                </select>
                <input
                  type="text"
                  placeholder="Country (ISO)"
                  value={countryFilter}
                  onChange={(e) => {
                    setCountryFilter(e.target.value.toUpperCase());
                    setPage(1);
                  }}
                  className="px-2 py-1.5 rounded-lg border text-xs outline-none"
                  style={{
                    borderColor: "var(--border-primary)",
                    background: "var(--bg-elevated)",
                    color: "var(--text-primary)",
                  }}
                />
                <select
                  value={verticalFilter}
                  onChange={(e) => {
                    setVerticalFilter(e.target.value);
                    setPage(1);
                  }}
                  className="px-2 py-1.5 rounded-lg border text-xs outline-none"
                  style={{
                    borderColor: "var(--border-primary)",
                    background: "var(--bg-elevated)",
                    color: "var(--text-primary)",
                  }}
                >
                  <option value="">All Verticals</option>
                  {VERTICALS.map((v) => (
                    <option key={v} value={v}>
                      {VERTICAL_LABELS[v]}
                    </option>
                  ))}
                </select>
                <input
                  type="text"
                  placeholder="Title keywords..."
                  value={titleKeywords}
                  onChange={(e) => {
                    setTitleKeywords(e.target.value);
                    setPage(1);
                  }}
                  className="px-2 py-1.5 rounded-lg border text-xs outline-none"
                  style={{
                    borderColor: "var(--border-primary)",
                    background: "var(--bg-elevated)",
                    color: "var(--text-primary)",
                  }}
                />
                <div className="flex items-center gap-1.5">
                  <input
                    type="number"
                    placeholder="Radius"
                    value={radiusMiles}
                    onChange={(e) => setRadiusMiles(e.target.value)}
                    className="w-20 px-2 py-1.5 rounded-lg border text-xs outline-none"
                    style={{
                      borderColor: "var(--border-primary)",
                      background: "var(--bg-elevated)",
                      color: "var(--text-primary)",
                    }}
                  />
                  <span
                    className="text-xs"
                    style={{ color: "var(--text-muted)" }}
                  >
                    mi
                  </span>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Results table */}
          <DataTable
            columns={
              hasSelection
                ? repColumns.filter((c) =>
                    ["full_name", "final_score", "status"].includes(c.key)
                  )
                : repColumns
            }
            data={reps}
            loading={loading}
            emptyMessage="No reps found. Adjust search criteria."
            emptyIcon={Users}
            onRowClick={(row) => loadRepDetail(row)}
            pagination={{
              page,
              pageSize,
              total,
              onPageChange: setPage,
            }}
          />

          {/* Bulk actions */}
          {bulkSelected.size > 0 && (
            <div
              className="mt-3 flex items-center gap-2 p-2 rounded-lg border"
              style={{
                borderColor: "var(--border-primary)",
                background: "var(--bg-card)",
              }}
            >
              <span
                className="text-xs"
                style={{ color: "var(--text-muted)" }}
              >
                {bulkSelected.size} selected
              </span>
              <button
                onClick={bulkEnroll}
                className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium rounded-lg text-white"
                style={{ background: "var(--accent)" }}
              >
                <Send size={11} />
                Enroll in Email Sequence
              </button>
            </div>
          )}
        </div>

        {/* ── Center Panel: Rep Detail or LinkedIn ── */}
        {hasSelection && (
          <div
            className="flex-1 min-w-0 transition-all duration-300"
            style={{ animation: "slideInRight 200ms ease-out" }}
          >
            {centerView === "detail" ? (
              /* Rep Detail View */
              <Card className="h-full">
                <div
                  className="max-h-[calc(100vh-180px)] overflow-y-auto"
                >
                  {/* Rep header */}
                  <div
                    className="p-4 border-b"
                    style={{ borderColor: "var(--border-primary)" }}
                  >
                    <div className="flex items-start justify-between">
                      <div>
                        <h2
                          className="text-base font-semibold"
                          style={{ color: "var(--text-primary)" }}
                        >
                          {selectedRep.full_name}
                        </h2>
                        <p
                          className="text-xs mt-0.5"
                          style={{ color: "var(--text-muted)" }}
                        >
                          {selectedRep.job_title || "No title"}
                          {selectedRep.company_name
                            ? ` at ${selectedRep.company_name}`
                            : ""}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <Badge
                          variant={
                            REP_STATUS_VARIANTS[selectedRep.status] ||
                            "default"
                          }
                        >
                          {humanize(selectedRep.status)}
                        </Badge>
                        {selectedRep.retirement_tier && (
                          <Badge
                            variant={
                              selectedRep.retirement_tier === "tier_1"
                                ? "error"
                                : selectedRep.retirement_tier === "tier_2"
                                ? "warning"
                                : "default"
                            }
                          >
                            {RETIREMENT_TIER_LABELS[
                              selectedRep.retirement_tier
                            ] || selectedRep.retirement_tier}
                          </Badge>
                        )}
                      </div>
                    </div>

                    {/* Contact details */}
                    <div className="flex flex-wrap gap-3 mt-3 text-xs">
                      {selectedRep.email && (
                        <span
                          className="inline-flex items-center gap-1"
                          style={{ color: "var(--text-secondary)" }}
                        >
                          <Mail size={11} />
                          {selectedRep.email}
                        </span>
                      )}
                      {selectedRep.mobile_number && (
                        <span
                          className="inline-flex items-center gap-1"
                          style={{ color: "var(--text-secondary)" }}
                        >
                          <Phone size={11} />
                          {selectedRep.mobile_number}
                        </span>
                      )}
                      {selectedRep.linkedin_url && (
                        <a
                          href={selectedRep.linkedin_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1"
                          style={{ color: "var(--accent)" }}
                        >
                          <Linkedin size={11} />
                          LinkedIn
                        </a>
                      )}
                      {selectedRep.city && (
                        <span
                          className="inline-flex items-center gap-1"
                          style={{ color: "var(--text-muted)" }}
                        >
                          <MapPin size={11} />
                          {[
                            selectedRep.city,
                            selectedRep.state_province,
                            selectedRep.country,
                          ]
                            .filter(Boolean)
                            .join(", ")}
                        </span>
                      )}
                    </div>

                    {/* Action buttons */}
                    <div className="flex gap-2 mt-3">
                      <button
                        onClick={() => enrollInSequence(selectedRep.id)}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg text-white transition-colors"
                        style={{ background: "var(--accent)" }}
                      >
                        <Send size={12} />
                        Enroll in Sequence
                      </button>
                      {selectedRep.linkedin_url && (
                        <button
                          onClick={openLinkedIn}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg border transition-colors"
                          style={{
                            borderColor: "var(--border-primary)",
                            background: "var(--bg-card)",
                            color: "var(--text-secondary)",
                          }}
                        >
                          <Linkedin size={12} />
                          Connect on LinkedIn
                        </button>
                      )}
                      <button
                        onClick={() => setShowNoteForm(!showNoteForm)}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-lg border transition-colors"
                        style={{
                          borderColor: "var(--border-primary)",
                          background: "var(--bg-card)",
                          color: "var(--text-secondary)",
                        }}
                      >
                        <MessageSquarePlus size={12} />
                        Add Note
                      </button>
                    </div>

                    {/* Note form */}
                    {showNoteForm && (
                      <div className="mt-3 flex gap-2">
                        <input
                          type="text"
                          placeholder="Type a note..."
                          value={noteText}
                          onChange={(e) => setNoteText(e.target.value)}
                          onKeyDown={(e) => {
                            if (e.key === "Enter") addNote();
                          }}
                          className="flex-1 px-2 py-1.5 rounded-lg border text-xs outline-none"
                          style={{
                            borderColor: "var(--border-primary)",
                            background: "var(--bg-elevated)",
                            color: "var(--text-primary)",
                          }}
                        />
                        <button
                          onClick={addNote}
                          className="px-3 py-1.5 text-xs font-medium rounded-lg text-white"
                          style={{ background: "var(--accent)" }}
                        >
                          Save
                        </button>
                      </div>
                    )}
                  </div>

                  {/* Score breakdown */}
                  <div
                    className="p-4 border-b"
                    style={{ borderColor: "var(--border-primary)" }}
                  >
                    <h3
                      className="text-xs font-medium uppercase tracking-wider mb-3"
                      style={{ color: "var(--text-muted)" }}
                    >
                      Score Breakdown (
                      <span style={{ color: "var(--accent)" }}>
                        {selectedRep.final_score}/75
                      </span>
                      )
                    </h3>
                    {detailLoading ? (
                      <Skeleton className="h-20" />
                    ) : (
                      <div className="space-y-2">
                        <ScoreBar
                          label="Title"
                          value={selectedRep.title_score}
                          max={15}
                        />
                        <ScoreBar
                          label="Contact"
                          value={selectedRep.contact_score}
                          max={15}
                        />
                        <ScoreBar
                          label="Source"
                          value={selectedRep.source_score}
                          max={10}
                        />
                        <ScoreBar
                          label="Geography"
                          value={selectedRep.geo_score}
                          max={5}
                        />
                        <ScoreBar
                          label="Retirement"
                          value={selectedRep.retirement_bonus}
                          max={30}
                        />
                      </div>
                    )}
                  </div>

                  {/* Companies covered */}
                  <div
                    className="p-4 border-b"
                    style={{ borderColor: "var(--border-primary)" }}
                  >
                    <h3
                      className="text-xs font-medium uppercase tracking-wider mb-3"
                      style={{ color: "var(--text-muted)" }}
                    >
                      Companies Covered ({companyLinks.length})
                    </h3>
                    {detailLoading ? (
                      <Skeleton className="h-32" />
                    ) : companyLinks.length === 0 ? (
                      <p
                        className="text-xs py-3"
                        style={{ color: "var(--text-muted)" }}
                      >
                        No company links computed yet.
                      </p>
                    ) : (
                      <div className="space-y-2 max-h-64 overflow-y-auto">
                        {companyLinks.map((link) => (
                          <div
                            key={link.id}
                            className="flex items-center justify-between p-2 rounded-lg"
                            style={{ background: "var(--bg-elevated)" }}
                          >
                            <div className="min-w-0">
                              <span
                                className="text-xs font-medium block truncate"
                                style={{ color: "var(--text-primary)" }}
                              >
                                {link.company_name || "Unknown"}
                              </span>
                              <span
                                className="text-xs"
                                style={{ color: "var(--text-muted)" }}
                              >
                                {link.company_country || ""}
                                {link.chemistry_summary
                                  ? ` -- ${link.chemistry_summary}`
                                  : ""}
                              </span>
                            </div>
                            <div className="flex items-center gap-2 shrink-0 ml-2">
                              <span
                                className="text-xs tabular-nums"
                                style={{ color: "var(--text-secondary)" }}
                              >
                                {link.distance_km.toFixed(0)} km
                              </span>
                              {link.best_confidence && (
                                <Badge
                                  variant={
                                    CONFIDENCE_VARIANTS[
                                      link.best_confidence
                                    ] || "default"
                                  }
                                >
                                  {humanize(link.best_confidence)}
                                </Badge>
                              )}
                              {link.is_primary && (
                                <Badge variant="success">Primary</Badge>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Outreach history */}
                  <div className="p-4">
                    <h3
                      className="text-xs font-medium uppercase tracking-wider mb-3"
                      style={{ color: "var(--text-muted)" }}
                    >
                      Outreach History ({outreachHistory.length})
                    </h3>
                    {detailLoading ? (
                      <Skeleton className="h-20" />
                    ) : outreachHistory.length === 0 ? (
                      <p
                        className="text-xs py-3"
                        style={{ color: "var(--text-muted)" }}
                      >
                        No outreach recorded yet.
                      </p>
                    ) : (
                      <div className="space-y-2">
                        {outreachHistory.map((o) => (
                          <div
                            key={o.id}
                            className="flex items-start gap-2 p-2 rounded-lg"
                            style={{ background: "var(--bg-elevated)" }}
                          >
                            <Clock
                              size={12}
                              className="mt-0.5 shrink-0"
                              style={{ color: "var(--text-muted)" }}
                            />
                            <div className="min-w-0">
                              <div className="flex items-center gap-2">
                                <Badge variant="outline">
                                  {humanize(o.channel)}
                                </Badge>
                                <span
                                  className="text-xs font-medium"
                                  style={{
                                    color: "var(--text-secondary)",
                                  }}
                                >
                                  {humanize(o.action)}
                                </span>
                                <span
                                  className="text-xs"
                                  style={{ color: "var(--text-muted)" }}
                                >
                                  {new Date(
                                    o.performed_at
                                  ).toLocaleString()}
                                </span>
                              </div>
                              {o.details && (
                                <p
                                  className="text-xs mt-0.5"
                                  style={{ color: "var(--text-muted)" }}
                                >
                                  {o.details}
                                </p>
                              )}
                              {o.performer_name && (
                                <span
                                  className="text-xs"
                                  style={{ color: "var(--text-faint)" }}
                                >
                                  by {o.performer_name}
                                </span>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              </Card>
            ) : (
              /* LinkedIn Sub-Page (placeholder for Phase 5 Playwright) */
              <Card className="h-full">
                <div
                  className="flex items-center gap-2 p-3 border-b"
                  style={{ borderColor: "var(--border-primary)" }}
                >
                  <button
                    onClick={() => setCenterView("detail")}
                    className="inline-flex items-center gap-1 text-xs font-medium transition-colors"
                    style={{ color: "var(--accent)" }}
                  >
                    <ArrowLeft size={13} />
                    Back to Rep Detail
                  </button>
                  <span
                    className="text-xs"
                    style={{ color: "var(--text-muted)" }}
                  >
                    LinkedIn -- {selectedRep.full_name}
                  </span>
                </div>
                <CardContent className="p-0">
                  <div
                    className="flex flex-col items-center justify-center"
                    style={{
                      height: "calc(100vh - 280px)",
                      background: "var(--bg-elevated)",
                    }}
                  >
                    <Linkedin
                      size={48}
                      style={{ color: "var(--text-faint)" }}
                    />
                    <h3
                      className="text-base font-medium mt-4 mb-1"
                      style={{ color: "var(--text-secondary)" }}
                    >
                      LinkedIn Browser Panel
                    </h3>
                    <p
                      className="text-sm text-center max-w-sm"
                      style={{ color: "var(--text-muted)" }}
                    >
                      Phase 5 will render a live Playwright browser session
                      here, navigated to{" "}
                      <strong>{selectedRep.linkedin_url || "the rep's LinkedIn profile"}</strong>.
                      You will be able to Connect, Message, and browse
                      without leaving this page.
                    </p>
                    {selectedRep.linkedin_url && (
                      <a
                        href={selectedRep.linkedin_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1.5 mt-4 px-4 py-2 text-sm font-medium rounded-lg text-white transition-colors"
                        style={{ background: "#0A66C2" }}
                      >
                        <ExternalLink size={14} />
                        Open in New Tab (Temporary)
                      </a>
                    )}
                  </div>
                </CardContent>
              </Card>
            )}
          </div>
        )}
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
```

**Commit:** `market frontend: add Rep Finder 2-panel page with LinkedIn sub-page placeholder`

---

### Task 8: Pipeline Admin (`/market/pipeline/page.tsx`)

**Files:**
- Create: `frontend/app/(app)/market/pipeline/page.tsx`

- [ ] **Step 1: Create the Pipeline Admin page**

Create `frontend/app/(app)/market/pipeline/page.tsx`:

```tsx
"use client";

import { useEffect, useState, useCallback } from "react";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { KpiCard } from "@/components/ui/kpi-card";
import { Badge } from "@/components/ui/badge";
import { DataTable, Column } from "@/components/ui/data-table";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/loading";
import { humanize } from "@/lib/utils";
import {
  Activity,
  Play,
  RefreshCw,
  DollarSign,
  AlertTriangle,
  CheckCircle,
  XCircle,
  Database,
  Clock,
  Layers,
} from "lucide-react";
import {
  MarketSourceRun,
  MarketCandidate,
  ApifyCostSummary,
  SOURCE_RUN_STATUS_VARIANTS,
} from "@/lib/market-types";

interface ResolutionReviewItem {
  id: string;
  candidate_id: string;
  raw_name: string;
  raw_country: string | null;
  suggested_company_name: string;
  suggested_company_id: string;
  resolution_method: string;
  resolution_score: number;
}

export default function PipelineAdminPage() {
  const [sourceRuns, setSourceRuns] = useState<MarketSourceRun[]>([]);
  const [reviewQueue, setReviewQueue] = useState<ResolutionReviewItem[]>([]);
  const [costSummary, setCostSummary] = useState<ApifyCostSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [triggeringSource, setTriggeringSource] = useState<string | null>(null);

  const fetchData = useCallback(() => {
    setLoading(true);
    Promise.all([
      api.get("/api/market/pipeline/source-runs"),
      api.get("/api/market/pipeline/review-queue"),
      api.get("/api/market/pipeline/apify-costs"),
    ])
      .then(async ([srResp, rqResp, acResp]) => {
        if (srResp.ok) {
          const json = await srResp.json();
          setSourceRuns(unwrapList<MarketSourceRun>(json));
        }
        if (rqResp.ok) {
          const json = await rqResp.json();
          setReviewQueue(unwrapList<ResolutionReviewItem>(json));
        }
        if (acResp.ok) setCostSummary(await acResp.json());
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const triggerReRun = async (sourceType: string) => {
    setTriggeringSource(sourceType);
    const resp = await api.post("/api/market/pipeline/trigger", {
      source_type: sourceType,
    });
    if (resp.ok) {
      // Refresh after a short delay to see the new run
      setTimeout(fetchData, 1000);
    }
    setTriggeringSource(null);
  };

  const resolveCandidate = async (
    candidateId: string,
    action: "confirm" | "reject"
  ) => {
    const resp = await api.post(
      `/api/market/pipeline/review/${candidateId}/${action}`,
      {}
    );
    if (resp.ok) {
      setReviewQueue((prev) =>
        prev.filter((r) => r.candidate_id !== candidateId)
      );
    }
  };

  // ── Source run table ──
  const sourceRunColumns: Column[] = [
    {
      key: "source_type",
      label: "Source",
      sortable: true,
      render: (row: MarketSourceRun) => (
        <span className="font-medium" style={{ color: "var(--text-primary)" }}>
          {humanize(row.source_type)}
        </span>
      ),
    },
    {
      key: "status",
      label: "Status",
      sortable: true,
      render: (row: MarketSourceRun) => (
        <Badge variant={SOURCE_RUN_STATUS_VARIANTS[row.status] || "default"}>
          {humanize(row.status)}
        </Badge>
      ),
    },
    {
      key: "rows_fetched",
      label: "Fetched",
      sortable: true,
    },
    {
      key: "rows_new",
      label: "New",
      sortable: true,
    },
    {
      key: "rows_updated",
      label: "Updated",
      sortable: true,
    },
    {
      key: "started_at",
      label: "Started",
      sortable: true,
      render: (row: MarketSourceRun) =>
        row.started_at
          ? new Date(row.started_at).toLocaleString()
          : "\u2014",
    },
    {
      key: "completed_at",
      label: "Completed",
      render: (row: MarketSourceRun) =>
        row.completed_at
          ? new Date(row.completed_at).toLocaleString()
          : row.status === "running"
          ? "In progress..."
          : "\u2014",
    },
    {
      key: "error_message",
      label: "Error",
      render: (row: MarketSourceRun) =>
        row.error_message ? (
          <span
            className="text-xs truncate max-w-[200px] inline-block"
            style={{ color: "var(--error)" }}
            title={row.error_message}
          >
            {row.error_message.slice(0, 50)}...
          </span>
        ) : null,
    },
    {
      key: "actions",
      label: "",
      render: (row: MarketSourceRun) => (
        <button
          onClick={(e) => {
            e.stopPropagation();
            triggerReRun(row.source_type);
          }}
          disabled={
            triggeringSource === row.source_type || row.status === "running"
          }
          className="inline-flex items-center gap-1 px-2 py-1 text-xs rounded-lg transition-colors disabled:opacity-40"
          style={{
            background: "var(--bg-elevated)",
            color: "var(--text-secondary)",
          }}
        >
          <RefreshCw
            size={11}
            className={
              triggeringSource === row.source_type ? "animate-spin" : ""
            }
          />
          Re-run
        </button>
      ),
    },
  ];

  if (loading) {
    return (
      <div>
        <Skeleton className="h-8 w-64 mb-6" />
        <div className="grid grid-cols-3 gap-4 mb-6">
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
        </div>
        <Skeleton className="h-64 mb-6" />
        <Skeleton className="h-48" />
      </div>
    );
  }

  // Deduplicate source types for "trigger new" dropdown
  const knownSources = Array.from(
    new Set(sourceRuns.map((r) => r.source_type))
  );

  return (
    <div>
      <PageHeader
        title="Pipeline Admin"
        subtitle="Source adapter runs, entity resolution review, and cost tracking"
        breadcrumbs={[
          { label: "Market Map", href: "/market" },
          { label: "Pipeline Admin" },
        ]}
      />

      {/* Cost KPIs */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
        <KpiCard
          title="Apify Credits This Month"
          value={costSummary?.credits_used?.toLocaleString() ?? "0"}
          icon={DollarSign}
        />
        <KpiCard
          title="Leads Enriched"
          value={costSummary?.leads_enriched?.toLocaleString() ?? "0"}
          icon={Database}
        />
        <KpiCard
          title="Estimated Cost (USD)"
          value={
            costSummary
              ? `$${costSummary.estimated_cost_usd.toFixed(2)}`
              : "$0.00"
          }
          icon={DollarSign}
        />
      </div>

      {/* Source Runs */}
      <Card className="mb-6">
        <CardHeader>
          <div className="flex items-center justify-between">
            <CardTitle>Source Run History</CardTitle>
            <div className="flex items-center gap-2">
              <select
                onChange={(e) => {
                  if (e.target.value) triggerReRun(e.target.value);
                  e.target.value = "";
                }}
                className="px-2 py-1 rounded-lg border text-xs outline-none"
                style={{
                  borderColor: "var(--border-primary)",
                  background: "var(--bg-elevated)",
                  color: "var(--text-primary)",
                }}
              >
                <option value="">Trigger New Run...</option>
                {[
                  "fda_decrs",
                  "openfda_ndc",
                  "dailymed_spl",
                  "ema_article57",
                  "apollo_org",
                  "apollo_people",
                  "apify_leads",
                ].map((s) => (
                  <option key={s} value={s}>
                    {humanize(s)}
                  </option>
                ))}
              </select>
              <button
                onClick={fetchData}
                className="inline-flex items-center gap-1 px-2 py-1 text-xs rounded-lg transition-colors"
                style={{
                  background: "var(--bg-elevated)",
                  color: "var(--text-secondary)",
                }}
              >
                <RefreshCw size={11} />
                Refresh
              </button>
            </div>
          </div>
        </CardHeader>
        <CardContent className="p-0">
          <DataTable
            columns={sourceRunColumns}
            data={sourceRuns}
            emptyMessage="No source runs recorded"
            emptyIcon={Activity}
          />
        </CardContent>
      </Card>

      {/* Entity Resolution Review Queue */}
      <Card>
        <CardHeader>
          <CardTitle>
            Entity Resolution Review Queue ({reviewQueue.length})
          </CardTitle>
        </CardHeader>
        <CardContent>
          {reviewQueue.length === 0 ? (
            <EmptyState
              icon={Layers}
              title="No items pending review"
              description="Fuzzy matches scoring 80-89% will appear here for manual confirmation."
              className="py-6"
            />
          ) : (
            <div className="space-y-2">
              {reviewQueue.map((item) => (
                <div
                  key={item.id}
                  className="flex items-center justify-between p-3 rounded-lg border"
                  style={{
                    borderColor: "var(--border-primary)",
                    background: "var(--bg-elevated)",
                  }}
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 mb-0.5">
                      <span
                        className="text-sm font-medium"
                        style={{ color: "var(--text-primary)" }}
                      >
                        {item.raw_name}
                      </span>
                      <span
                        className="text-xs"
                        style={{ color: "var(--text-muted)" }}
                      >
                        {item.raw_country || ""}
                      </span>
                    </div>
                    <div className="flex items-center gap-2 text-xs">
                      <span style={{ color: "var(--text-muted)" }}>
                        Suggested match:
                      </span>
                      <span
                        className="font-medium"
                        style={{ color: "var(--accent)" }}
                      >
                        {item.suggested_company_name}
                      </span>
                      <Badge variant="outline">
                        {humanize(item.resolution_method)}
                      </Badge>
                      <span
                        className="tabular-nums"
                        style={{ color: "var(--text-secondary)" }}
                      >
                        {(item.resolution_score * 100).toFixed(0)}% confidence
                      </span>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0 ml-3">
                    <button
                      onClick={() =>
                        resolveCandidate(item.candidate_id, "confirm")
                      }
                      className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium rounded-lg text-white"
                      style={{ background: "var(--success)" }}
                    >
                      <CheckCircle size={12} />
                      Confirm
                    </button>
                    <button
                      onClick={() =>
                        resolveCandidate(item.candidate_id, "reject")
                      }
                      className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium rounded-lg"
                      style={{
                        background: "var(--bg-card)",
                        color: "var(--text-secondary)",
                        border: "1px solid var(--border-primary)",
                      }}
                    >
                      <XCircle size={12} />
                      Reject
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
```

**Commit:** `market frontend: add Pipeline Admin page with source runs, review queue, cost tracker`

---

### Task 9: Create route directories

- [ ] **Step 1: Ensure all Next.js route directories exist**

```bash
mkdir -p frontend/app/\(app\)/market
mkdir -p frontend/app/\(app\)/market/companies
mkdir -p frontend/app/\(app\)/market/chemistry
mkdir -p frontend/app/\(app\)/market/promote
mkdir -p frontend/app/\(app\)/market/reps
mkdir -p frontend/app/\(app\)/market/pipeline
```

This step is implicit -- each `page.tsx` file goes into its directory. Listed here to be explicit about the directory structure that must exist before creating files.

---

### Task 10: Final integration verification

- [ ] **Step 1: Verify sidebar renders correctly**

After adding the Market Map nav group, confirm the sidebar shows the new "Intelligence" section with all 6 sub-items between "Commercial" and "Back Office".

- [ ] **Step 2: Verify each page loads without errors**

Navigate to each route and confirm:
- `/market` -- Dashboard loads, shows empty states for no data
- `/market/companies` -- Company Explorer loads, shows empty table
- `/market/chemistry` -- Chemistry Explorer loads, shows empty family cards
- `/market/promote` -- Promotion Queue loads, shows empty state
- `/market/reps` -- Rep Finder loads, search form visible, empty results
- `/market/pipeline` -- Pipeline Admin loads, shows empty source runs

- [ ] **Step 3: Verify master-detail interactions**

- Company Explorer: click a company row -> right panel slides in with tabs. Click X -> panel closes.
- Rep Finder: click a rep row -> center panel appears with detail. Click "Connect on LinkedIn" -> center panel transitions to LinkedIn placeholder. Click "Back to Rep Detail" -> returns to detail.

**Commit:** `market frontend: Phase 4 complete -- all 7 screens wired`

---

## Summary

| Task | Screen | Route | Key pattern |
|---|---|---|---|
| 1 | (types) | `lib/market-types.ts` | Shared interfaces + constants |
| 2 | (nav) | Sidebar.tsx | New "Intelligence" group |
| 3 | Dashboard | `/market` | KPI cards + heatmap + tables |
| 4 | Company Explorer | `/market/companies` | Master-detail single page, slide-in panel |
| 5 | Chemistry Explorer | `/market/chemistry` | Family -> molecule -> company drill-down |
| 6 | Promotion Queue | `/market/promote` | Approve/dismiss/bulk, configurable rules |
| 7 | Rep Finder | `/market/reps` | 2-panel, score breakdown, LinkedIn sub-page placeholder |
| 8 | Pipeline Admin | `/market/pipeline` | Source runs, review queue, Apify cost tracker |

**Total new files:** 8 (7 pages + 1 types file)
**Modified files:** 1 (Sidebar.tsx)
**No new dependencies required** except Leaflet (react-leaflet) for map view, which is optional and shows a placeholder until installed.

**Phase 5 picks up from:** Rep Finder LinkedIn sub-page placeholder (Task 7 center panel transition is built, Phase 5 replaces the placeholder with Playwright browser streaming).
