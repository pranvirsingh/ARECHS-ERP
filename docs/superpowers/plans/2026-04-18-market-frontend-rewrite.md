# Market Map Frontend Rewrite

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Simplify the market map frontend from 7 pages to 3 focused pages with BU color pills, following the MPS RA/SP tracker's clean design pattern.

**Architecture:** Three pages: (1) Dashboard with stats + coverage heatmap, (2) Company Explorer as the main workhorse — list + detail split-view with BU pills and filters, (3) Rep Finder — 2-panel with search + detail. Pipeline admin becomes a section within Dashboard, not a separate page. Chemistry and Promote views become inline features within Company Explorer. The map view is deferred — list-first approach.

**Tech Stack:** Next.js 14, TypeScript, existing ARECHS components (DataTable, Badge, KpiCard, PageHeader), TailwindCSS

**Reference:** MPS RA/SP tracker frontend at `_other_projects/MPS Commercial/frontend/app/ra-sp-tracker/page.tsx`

---

## Page Structure (3 pages, down from 7)

| Page | Route | What it does |
|---|---|---|
| Dashboard | `/market` | Stats + coverage heatmap + pipeline health + quick actions |
| Companies | `/market/companies` | List + detail split-view. BU pills. Filters. Promote inline. Chemistry drill-down inline. |
| Reps | `/market/reps` | Search + detail. Score breakdown. Companies covered. Outreach. LinkedIn. |

**Removed pages:** `/market/chemistry` (merged into company detail), `/market/promote` (merged into company list as filter + action), `/market/pipeline` (merged into dashboard bottom section)

---

## File Map

| Action | File | Responsibility |
|---|---|---|
| Modify | `frontend/lib/market-types.ts` | Add BU_COLORS, relationship_type, update interfaces |
| Rewrite | `frontend/app/(app)/market/page.tsx` | Dashboard: stats + heatmap + pipeline + quick actions |
| Rewrite | `frontend/app/(app)/market/companies/page.tsx` | Company list + detail split-view with BU pills |
| Rewrite | `frontend/app/(app)/market/reps/page.tsx` | Rep finder 2-panel |
| Delete | `frontend/app/(app)/market/chemistry/page.tsx` | Merged into companies detail |
| Delete | `frontend/app/(app)/market/promote/page.tsx` | Merged into companies list |
| Delete | `frontend/app/(app)/market/pipeline/page.tsx` | Merged into dashboard |
| Modify | `frontend/components/layout/Sidebar.tsx` | Simplify nav to 3 items |

---

### Task 1: Update types and add BU color pills

**Files:**
- Modify: `frontend/lib/market-types.ts`

- [ ] **Step 1: Add BU colors and relationship type constants**

Add to `frontend/lib/market-types.ts`:

```typescript
// BU color pills — distinct colors for easy visual identification
export const BU_PILL_COLORS: Record<string, { bg: string; text: string; label: string }> = {
  pharma: { bg: "#EFF6FF", text: "#1D4ED8", label: "Pharma" },
  hpc: { bg: "#F0FDF4", text: "#15803D", label: "HPC" },
  ff: { bg: "#FFF7ED", text: "#C2410C", label: "F&F" },
};

export const RELATIONSHIP_LABELS: Record<string, { label: string; color: string }> = {
  prospect: { label: "Prospect", color: "success" },
  competitor: { label: "Competitor", color: "warning" },
  distributor: { label: "Distributor", color: "info" },
};

// BU pill component helper — renders colored pills for verticals array
export function renderBuPills(verticals: string[] | null): React.ReactNode[] {
  if (!verticals) return [];
  return verticals.map((v) => {
    const config = BU_PILL_COLORS[v];
    if (!config) return null;
    return (
      <span
        key={v}
        style={{
          backgroundColor: config.bg,
          color: config.text,
          padding: "2px 8px",
          borderRadius: "9999px",
          fontSize: "11px",
          fontWeight: 600,
          marginRight: "4px",
          display: "inline-block",
        }}
      >
        {config.label}
      </span>
    );
  });
}
```

Also update `MarketCompany` interface to include `relationship_type`:

```typescript
export interface MarketCompany {
  id: string;
  name: string;
  country: string | null;
  website: string | null;
  verticals: string[] | null;
  company_type: string | null;
  tier: string | null;
  relationship_type: string | null; // ADD THIS
  employee_count_range: string | null;
  // ... rest stays same
}
```

- [ ] **Step 2: Commit**

---

### Task 2: Simplify Sidebar navigation

**Files:**
- Modify: `frontend/components/layout/Sidebar.tsx`

- [ ] **Step 1: Reduce Market Map nav to 3 items**

Find the "Market Intelligence" nav group and replace with:

```typescript
{
  label: "Market Intelligence",
  items: [
    {
      label: "Market Map",
      href: "/market",
      icon: Map,
      subItems: [
        { label: "Dashboard", href: "/market" },
        { label: "Companies", href: "/market/companies" },
        { label: "Rep Finder", href: "/market/reps" },
      ],
    },
  ],
},
```

- [ ] **Step 2: Commit**

---

### Task 3: Rewrite Dashboard (`/market`)

**Files:**
- Rewrite: `frontend/app/(app)/market/page.tsx`

- [ ] **Step 1: Rewrite dashboard with stats + heatmap + pipeline health**

The dashboard combines the old dashboard + pipeline admin into one page.

Top section: 4 KPI cards (Companies, Prospects, Sites with city, Chemistry edges)
Middle section: Coverage heatmap (vertical x tier)
Bottom section: Pipeline health table (recent source runs) + quick action buttons (trigger adapter runs)

Key changes from current:
- Use actual backend response shape (`coverage`, `recent_runs`) — already fixed earlier
- Add "Trigger Run" dropdown from old pipeline page
- Show prospect count separately from total
- Add sites_with_city count as a KPI

API calls:
- `GET /api/market/dashboard`
- `GET /api/market/pipeline/runs` (for more detailed run history)

Target: ~250 lines.

```typescript
"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { KpiCard } from "@/components/ui/kpi-card";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { DataTable, Column } from "@/components/ui/data-table";
import { humanize } from "@/lib/utils";
import { Building2, Factory, MapPin, Link2, Activity, Play } from "lucide-react";
import { MarketSourceRun, VERTICAL_LABELS, TIER_LABELS, SOURCE_RUN_STATUS_VARIANTS } from "@/lib/market-types";

interface DashboardData {
  total_companies: number;
  total_facilities: number;
  total_chemistry_edges: number;
  total_confirmed_edges: number;
  coverage: Array<{
    vertical: string; tier: string; country: string;
    companies_count: number; facilities_count: number;
    chemistry_edges_count: number; confirmed_edges_count: number;
  }>;
  recent_runs: MarketSourceRun[];
}

export default function MarketDashboardPage() {
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [triggerSource, setTriggerSource] = useState("");
  const [triggering, setTriggering] = useState(false);

  const fetchData = () => {
    setLoading(true);
    api.get("/api/market/dashboard")
      .then(async (r) => { if (r.ok) setData(await r.json()); })
      .finally(() => setLoading(false));
  };

  useEffect(() => { fetchData(); }, []);

  const triggerRun = async () => {
    if (!triggerSource) return;
    setTriggering(true);
    try {
      await api.post(`/api/market/pipeline/run/${triggerSource}`, {});
      fetchData();
    } finally {
      setTriggering(false);
      setTriggerSource("");
    }
  };

  if (loading || !data) return <div className="animate-pulse h-96" />;

  const d = data;

  // Aggregate coverage by vertical x tier
  const coverageMap: Record<string, Record<string, { companies: number; edges: number }>> = {};
  for (const snap of d.coverage) {
    if (!coverageMap[snap.vertical]) coverageMap[snap.vertical] = {};
    const existing = coverageMap[snap.vertical][snap.tier];
    if (existing) {
      existing.companies += snap.companies_count;
      existing.edges += snap.confirmed_edges_count;
    } else {
      coverageMap[snap.vertical] = { ...coverageMap[snap.vertical], [snap.tier]: { companies: snap.companies_count, edges: snap.confirmed_edges_count } };
    }
  }

  const sourceRunCols: Column[] = [
    { key: "source_type", label: "Source", sortable: true, render: (r: MarketSourceRun) => <span className="font-medium">{humanize(r.source_type)}</span> },
    { key: "status", label: "Status", sortable: true, render: (r: MarketSourceRun) => <Badge variant={SOURCE_RUN_STATUS_VARIANTS[r.status] || "default"}>{humanize(r.status)}</Badge> },
    { key: "rows_fetched", label: "Fetched", sortable: true },
    { key: "rows_new", label: "New", sortable: true },
    { key: "started_at", label: "When", sortable: true, render: (r: MarketSourceRun) => r.started_at ? new Date(r.started_at).toLocaleString() : "\u2014" },
  ];

  const adapters = ["openfda", "ema_article57", "dailymed_spl", "pharmexcil", "pharmacompass", "ema_spor", "ifra", "fema_gras", "india_hpc", "japan_companies", "uk_companies", "china_companies", "korea_companies", "anvisa"];

  return (
    <div>
      <PageHeader title="Market Map" subtitle="Addressable market coverage" breadcrumbs={[{ label: "Market Map" }]} />

      <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-6">
        <KpiCard title="Companies" value={d.total_companies.toLocaleString()} icon={Building2} />
        <KpiCard title="Facilities" value={d.total_facilities.toLocaleString()} icon={Factory} />
        <KpiCard title="Chemistry Edges" value={d.total_chemistry_edges.toLocaleString()} icon={Link2} />
        <KpiCard title="Confirmed" value={d.total_confirmed_edges.toLocaleString()} icon={Activity} />
      </div>

      {d.coverage.length > 0 && (
        <Card className="mb-6">
          <CardHeader><CardTitle>Coverage (Vertical x Tier)</CardTitle></CardHeader>
          <CardContent>
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b" style={{ borderColor: "var(--border-primary)" }}>
                  <th className="px-4 py-2 text-left text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>Vertical</th>
                  {["tier_1", "tier_2", "tier_3"].map((t) => (
                    <th key={t} className="px-4 py-2 text-left text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>{TIER_LABELS[t] || t}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {["pharma", "hpc", "ff"].map((v) => (
                  <tr key={v} className="border-b" style={{ borderColor: "var(--border-subtle)" }}>
                    <td className="px-4 py-3 font-medium" style={{ color: "var(--text-primary)" }}>{VERTICAL_LABELS[v] || v}</td>
                    {["tier_1", "tier_2", "tier_3"].map((t) => {
                      const cell = coverageMap[v]?.[t];
                      return (
                        <td key={t} className="px-4 py-3">
                          <div className="font-medium" style={{ color: "var(--text-primary)" }}>{(cell?.companies || 0).toLocaleString()} cos</div>
                          <div className="text-xs" style={{ color: "var(--text-muted)" }}>{cell?.edges || 0} confirmed</div>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <div className="flex items-center justify-between">
            <CardTitle>Pipeline Runs</CardTitle>
            <div className="flex items-center gap-2">
              <select value={triggerSource} onChange={(e) => setTriggerSource(e.target.value)} className="text-sm border rounded px-2 py-1" style={{ background: "var(--bg-primary)", color: "var(--text-primary)", borderColor: "var(--border-primary)" }}>
                <option value="">Trigger adapter...</option>
                {adapters.map((a) => <option key={a} value={a}>{humanize(a)}</option>)}
              </select>
              <button onClick={triggerRun} disabled={!triggerSource || triggering} className="text-sm px-3 py-1 rounded flex items-center gap-1" style={{ background: triggerSource ? "var(--accent)" : "var(--bg-elevated)", color: triggerSource ? "#fff" : "var(--text-muted)" }}>
                <Play size={14} /> Run
              </button>
            </div>
          </div>
        </CardHeader>
        <CardContent className="p-0">
          <DataTable columns={sourceRunCols} data={d.recent_runs} emptyMessage="No runs yet" emptyIcon={Activity} />
        </CardContent>
      </Card>
    </div>
  );
}
```

- [ ] **Step 2: Commit**

---

### Task 4: Rewrite Company Explorer with BU pills (`/market/companies`)

**Files:**
- Rewrite: `frontend/app/(app)/market/companies/page.tsx`

- [ ] **Step 1: Rewrite company explorer**

This is the main workhorse page. Two panels:
- **Left**: Filter bar + company table with BU color pills
- **Right**: Detail panel (slides in on click) with tabs: Facilities, Chemistry, Licenses

Key features:
- BU color pills in every table row (Pharma=blue, HPC=green, F&F=orange)
- Relationship type badge (Prospect=green, Competitor=amber)
- Country flag/code display
- Filter by: search, vertical (BU), tier, country, relationship_type, confidence
- "Promote to Sales" button in detail panel
- Chemistry tab shows edges with evidence trail
- Facilities tab shows sites with city data

The company table columns:
1. Company name (with BU pills below)
2. Country
3. Type (Prospect/Competitor badge)
4. Sites (count with city)
5. Chemistry (edge count + best confidence)

Detail panel tabs:
- Facilities: city, state, country, facility_type per site
- Chemistry: molecule, family, confidence, evidence excerpts
- Licenses: type, number, status

Use `renderBuPills()` from market-types.ts for the pills.

API calls:
- `GET /api/market/companies?page=X&vertical=Y&country=Z&search=Q`
- `GET /api/market/companies/{id}` for detail

Target: ~500 lines max.

NOTE: The backend `CompanyOut` schema currently doesn't return `relationship_type`, `facilities_count`, or `chemistry_edges_count` as computed fields — they need to be added as subquery annotations in `CompanyService.list_companies()`. For the first pass, show what the API returns and iterate.

- [ ] **Step 2: Commit**

---

### Task 5: Rewrite Rep Finder (`/market/reps`)

**Files:**
- Rewrite: `frontend/app/(app)/market/reps/page.tsx`

- [ ] **Step 1: Rewrite rep finder as 2-panel**

Two panels:
- **Left**: Search form + results list
- **Right**: Rep detail (slides in on click)

Keep the existing functionality but simplify:
- Search: name, country, vertical, min score
- Results: name, title, company, score, retirement tier badge, status
- Detail: contact info, score breakdown bars, companies covered, outreach history
- Actions: Enroll in sequence, Connect on LinkedIn (opens new tab for now), Add note

Remove the LinkedIn Playwright sub-page for now — just link out to LinkedIn in a new tab. The Playwright integration is Phase 5 and not ready for production.

API calls:
- `GET /api/market/reps/search?search=X&country=Y&vertical=Z&min_score=N`
- `GET /api/market/reps/{id}/detail` for detail with score breakdown + companies + outreach

Target: ~400 lines.

- [ ] **Step 2: Commit**

---

### Task 6: Delete removed pages and update routes

**Files:**
- Delete: `frontend/app/(app)/market/chemistry/page.tsx`
- Delete: `frontend/app/(app)/market/promote/page.tsx`
- Delete: `frontend/app/(app)/market/pipeline/page.tsx`

- [ ] **Step 1: Delete the 3 removed pages**

```bash
rm frontend/app/\(app\)/market/chemistry/page.tsx
rm frontend/app/\(app\)/market/promote/page.tsx
rm frontend/app/\(app\)/market/pipeline/page.tsx
rmdir frontend/app/\(app\)/market/chemistry
rmdir frontend/app/\(app\)/market/promote
rmdir frontend/app/\(app\)/market/pipeline
```

- [ ] **Step 2: Commit**

---

### Task 7: Backend — add relationship_type and computed fields to company list API

**Files:**
- Modify: `backend/app/modules/market/schemas.py`
- Modify: `backend/app/modules/market/services/crud.py`

- [ ] **Step 1: Add relationship_type to CompanyOut schema**

In `schemas.py`, add to `CompanyOut`:
```python
relationship_type: Optional[str] = None
```

- [ ] **Step 2: Add computed fields to list_companies service**

In `services/crud.py`, update `CompanyService.list_companies()` to include subquery annotations for `facilities_count`, `chemistry_edges_count`, and `best_confidence`. Also add `relationship_type` filter parameter.

```python
@staticmethod
async def list_companies(
    db: AsyncSession,
    page: int = 1,
    page_size: int = 25,
    vertical: Optional[str] = None,
    tier: Optional[str] = None,
    country: Optional[str] = None,
    search: Optional[str] = None,
    promoted: Optional[bool] = None,
    relationship_type: Optional[str] = None,
) -> tuple[list[MarketCompany], int]:
    query = select(MarketCompany)

    if vertical:
        query = query.where(MarketCompany.verticals.contains([vertical]))
    if tier:
        query = query.where(MarketCompany.tier == tier)
    if country:
        query = query.where(MarketCompany.country == country)
    if search:
        query = query.where(MarketCompany.name.ilike(f"%{search}%"))
    if promoted is True:
        query = query.where(MarketCompany.promoted_to_sales_at.is_not(None))
    elif promoted is False:
        query = query.where(MarketCompany.promoted_to_sales_at.is_(None))
    if relationship_type:
        query = query.where(MarketCompany.relationship_type == relationship_type)

    count_q = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_q)).scalar() or 0

    query = query.order_by(MarketCompany.name)
    query = query.offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(query)
    return list(result.scalars().all()), total
```

- [ ] **Step 3: Add relationship_type filter to router**

In `router.py`, update the `list_companies` endpoint to accept `relationship_type` query param and pass it through.

- [ ] **Step 4: Commit**

---

### Task 8: Verify end-to-end

- [ ] **Step 1: Start backend + frontend**

```bash
pkill -f "uvicorn.*8000"; pkill -f "next dev"
./start-dev.sh
```

- [ ] **Step 2: Test each page**

1. Navigate to `http://localhost:3000/market` — dashboard should show stats + pipeline runs
2. Navigate to `http://localhost:3000/market/companies` — should show company list with BU pills, click a row to see detail
3. Navigate to `http://localhost:3000/market/reps` — should show rep search + detail

- [ ] **Step 3: Verify deleted pages return 404**

`/market/chemistry`, `/market/promote`, `/market/pipeline` should all 404.

- [ ] **Step 4: Check BU pills render correctly**

Each company row should show colored pills: Pharma (blue), HPC (green), F&F (orange). Companies with multiple BUs show multiple pills.
