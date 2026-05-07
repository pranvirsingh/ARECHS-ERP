# ARECHS Frontend Overhaul: Full Page Coverage + Modern UX

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Expand the ARECHS frontend from 27 condensed pages to ~55 real screens that map 1:1 to Alpha ERP workflows, with TandemX-quality interaction design (liquid glass, smooth transitions, responsive feedback) and dark/light theme toggle.

**Architecture:** Component-driven with shared UI primitives (Card, Badge, KpiCard, DataTable, EntityForm, StatusTimeline, Toast). Each module page decomposes into reusable components. Theme system uses CSS variables + React context for instant dark/light switching. All interactions have loading states, optimistic updates, and smooth transitions.

**Tech Stack:** Next.js 14 (App Router), TypeScript, Tailwind CSS, lucide-react icons, clsx + tailwind-merge, framer-motion (transitions), Radix UI primitives (Dialog, Select, Tabs, Tooltip).

**Design Language:** Modern liquid-glass aesthetic. Subtle backdrop-blur on cards. Smooth hover transitions (150ms). Orange accent color. Zinc-based neutrals. Not copying Alpha ERP's look, just its page/workflow coverage.

---

## Table of Contents

1. [Task 1: Theme System (Dark/Light Toggle)](#task-1-theme-system-darklight-toggle)
2. [Task 2: Shared UI Component Library](#task-2-shared-ui-component-library)
3. [Task 3: Layout + Navigation Overhaul](#task-3-layout--navigation-overhaul)
4. [Task 4: Operations Module - Full Page Expansion](#task-4-operations-module---full-page-expansion)
5. [Task 5: Production Module - Full Page Expansion](#task-5-production-module---full-page-expansion)
6. [Task 6: Procurement Module - Full Page Expansion](#task-6-procurement-module---full-page-expansion)
7. [Task 7: Cross-Module Dashboard](#task-7-cross-module-dashboard)

---

## Alpha ERP to ARECHS Page Mapping

### Operations (Alpha ERP O2D + Outward + Inward: 40 ASPX pages -> ARECHS: 15 pages)

| Alpha ERP Screen | ARECHS Route | Status |
|---|---|---|
| dadata.aspx (DA entry) | `/operations/dispatch-advice/new` | EXISTS - expand |
| DADispatchDetails.aspx | `/operations/dispatch-advice/[id]` | EXISTS - expand |
| DAFactoryApproval.aspx | `/operations/dispatch-advice/[id]/approve` | NEW |
| DispatchDashboard.aspx | `/operations` | EXISTS - expand |
| DispatchGrid.aspx / ViewAllDispatches.aspx | `/operations/dispatch-advice` | EXISTS - expand |
| Dispatchfollowup.aspx | `/operations/dispatch-advice/[id]/follow-up` | NEW |
| InformCustomerDispatch.aspx | `/operations/dispatch-advice/[id]/notify` | NEW |
| MaterialDispatched.aspx | `/operations/dispatched` | NEW |
| DAInvoice.aspx | `/operations/invoices` | EXISTS - expand |
| EditDA.aspx | `/operations/dispatch-advice/[id]/edit` | NEW |
| DueDateReport.aspx | `/operations/due-dates` | NEW |
| OutwardDashboard.aspx | `/operations/transport` | EXISTS - expand |
| SecondLRDetails.aspx | `/operations/transport/[id]` | NEW |
| Gate pass pages | `/operations/gate-passes` | EXISTS |
| DispatchDA.aspx (confirm dispatch) | `/operations/dispatch-advice/[id]/dispatch` | NEW |

### Production (Alpha ERP Production + QC: 28 ASPX pages -> ARECHS: 14 pages)

| Alpha ERP Screen | ARECHS Route | Status |
|---|---|---|
| ProductionOrder.aspx | `/production` | EXISTS - expand |
| Add BatchToQC.aspx / AddMSBatchNo.aspx | `/production/batches/new` | EXISTS |
| Batch detail + time cycles | `/production/batches/[id]` | EXISTS - expand |
| ProductionHistory.aspx | `/production/history` | NEW |
| Addvariance.aspx | `/production/batches/[id]/variance` | NEW |
| RequisitionSlipAdd/View.aspx | `/production/requisition-slips` | NEW |
| Reactors.aspx / MSReactors.aspx | `/production/reactors` | EXISTS |
| AddSOP.aspx + SOPRawMaterials | `/production/sops` | EXISTS - expand to SOP detail |
| AddSOP detail | `/production/sops/[id]` | NEW |
| AddMSBatchDetails.aspx (MS Plant) | `/production/batches/[id]/ms-detail` | NEW |
| ViewMSBatchTime.aspx | `/production/batches/[id]/timecycle` | NEW |
| Recipes | `/production/recipes` | EXISTS |
| Recipe detail | `/production/recipes/[id]` | NEW |
| FP Codes / Product Specs | `/production/fp-codes` | EXISTS |

### Procurement (Alpha ERP Procurement + Purchase: 47 ASPX pages -> ARECHS: 20 pages)

| Alpha ERP Screen | ARECHS Route | Status |
|---|---|---|
| IndentDashboard / AddIndent.aspx | `/procurement/indents` | EXISTS |
| Indent creation | `/procurement/indents/new` | EXISTS |
| Indent detail / edit | `/procurement/indents/[id]` | NEW |
| PoForm.aspx | `/procurement/purchase-orders/new` | EXISTS |
| PO list | `/procurement/purchase-orders` | EXISTS |
| PO detail / ApprovePOform.aspx | `/procurement/purchase-orders/[id]` | NEW |
| FollowUpFormDashboard.aspx | `/procurement/purchase-orders/[id]/follow-up` | NEW |
| NewAddGrn.aspx | `/procurement/grn/new` | EXISTS |
| GRN list | `/procurement/grn` | EXISTS |
| GRN detail | `/procurement/grn/[id]` | NEW |
| GoodsAcceptance.aspx | `/procurement/grn/[id]/acceptance` | NEW |
| QualityControl.aspx (procurement QC) | `/procurement/grn/[id]/inspection` | NEW |
| RejectedReturn.aspx | `/procurement/rejected-returns` | NEW |
| Vendor.aspx / FormVendorMaster.aspx | `/procurement/vendors` | EXISTS |
| Vendor detail/edit | `/procurement/vendors/[id]` | NEW |
| BillApprovalDashboard.aspx | `/procurement/bill-approvals` | EXISTS |
| Bill detail | `/procurement/bill-approvals/[id]` | NEW |
| PaymentApproval + ChequeHandover | `/procurement/payments` | EXISTS - expand |
| HelpTicket.aspx | `/procurement/help-tickets` | EXISTS |
| Procurement overview | `/procurement` | EXISTS |

---

## Task 1: Theme System (Dark/Light Toggle)

**Files:**
- Create: `frontend/lib/theme.tsx`
- Create: `frontend/app/globals-theme.css`
- Modify: `frontend/app/globals.css`
- Modify: `frontend/app/layout.tsx`
- Modify: `frontend/components/layout/Header.tsx`

- [ ] **Step 1: Create theme context with CSS variables**

```typescript
// frontend/lib/theme.tsx
"use client";

import { createContext, useContext, useEffect, useState, ReactNode } from "react";

type Theme = "dark" | "light";

interface ThemeContextType {
  theme: Theme;
  toggleTheme: () => void;
}

const ThemeContext = createContext<ThemeContextType>({
  theme: "dark",
  toggleTheme: () => {},
});

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>("dark");

  useEffect(() => {
    const stored = localStorage.getItem("arechs_theme") as Theme | null;
    if (stored) setTheme(stored);
  }, []);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("arechs_theme", theme);
  }, [theme]);

  const toggleTheme = () => setTheme((t) => (t === "dark" ? "light" : "dark"));

  return (
    <ThemeContext.Provider value={{ theme, toggleTheme }}>
      {children}
    </ThemeContext.Provider>
  );
}

export const useTheme = () => useContext(ThemeContext);
```

- [ ] **Step 2: Define CSS variables for both themes**

Add to `frontend/app/globals.css`:

```css
:root[data-theme="dark"] {
  --bg-primary: #0a0a0a;
  --bg-card: #111111;
  --bg-card-hover: #151515;
  --bg-elevated: #1a1a1a;
  --bg-input: #111111;
  --border-primary: #222222;
  --border-subtle: #1a1a1a;
  --text-primary: #ffffff;
  --text-secondary: #a1a1aa;
  --text-muted: #71717a;
  --text-faint: #52525b;
  --accent: #ea580c;
  --accent-hover: #c2410c;
  --accent-muted: rgba(234, 88, 12, 0.15);
  --success: #4ade80;
  --success-bg: rgba(74, 222, 128, 0.1);
  --warning: #facc15;
  --warning-bg: rgba(250, 204, 21, 0.1);
  --error: #f87171;
  --error-bg: rgba(248, 113, 113, 0.1);
  --info: #60a5fa;
  --info-bg: rgba(96, 165, 250, 0.1);
  --glass: rgba(17, 17, 17, 0.8);
  --glass-border: rgba(255, 255, 255, 0.06);
}

:root[data-theme="light"] {
  --bg-primary: #f8fafc;
  --bg-card: #ffffff;
  --bg-card-hover: #f1f5f9;
  --bg-elevated: #f1f5f9;
  --bg-input: #ffffff;
  --border-primary: #e2e8f0;
  --border-subtle: #f1f5f9;
  --text-primary: #0f172a;
  --text-secondary: #475569;
  --text-muted: #94a3b8;
  --text-faint: #cbd5e1;
  --accent: #ea580c;
  --accent-hover: #c2410c;
  --accent-muted: rgba(234, 88, 12, 0.08);
  --success: #16a34a;
  --success-bg: rgba(22, 163, 74, 0.08);
  --warning: #ca8a04;
  --warning-bg: rgba(202, 138, 4, 0.08);
  --error: #dc2626;
  --error-bg: rgba(220, 38, 38, 0.08);
  --info: #2563eb;
  --info-bg: rgba(37, 99, 235, 0.08);
  --glass: rgba(255, 255, 255, 0.8);
  --glass-border: rgba(0, 0, 0, 0.06);
}
```

- [ ] **Step 3: Wrap root layout with ThemeProvider**

Modify `frontend/app/layout.tsx` to wrap children with `<ThemeProvider>`.

- [ ] **Step 4: Add theme toggle button to Header**

Add a Sun/Moon icon toggle in the header using `useTheme()`.

- [ ] **Step 5: Update all UI components to use CSS variables**

Update Card, Badge, KpiCard, Sidebar, Header to use `var(--bg-card)`, `var(--text-primary)`, etc. instead of hardcoded colors. This is the key change that makes both themes work.

---

## Task 2: Shared UI Component Library

**Files:**
- Modify: `frontend/components/ui/card.tsx` - use CSS vars
- Modify: `frontend/components/ui/badge.tsx` - use CSS vars
- Modify: `frontend/components/ui/kpi-card.tsx` - use CSS vars
- Create: `frontend/components/ui/data-table.tsx` - reusable sortable/filterable table
- Create: `frontend/components/ui/entity-form.tsx` - reusable form layout with sections
- Create: `frontend/components/ui/status-timeline.tsx` - workflow step visualization
- Create: `frontend/components/ui/toast.tsx` - toast notification system
- Create: `frontend/components/ui/modal.tsx` - dialog/modal wrapper
- Create: `frontend/components/ui/empty-state.tsx` - empty state with icon
- Create: `frontend/components/ui/page-header.tsx` - consistent page header with breadcrumbs
- Create: `frontend/components/ui/loading.tsx` - skeleton loaders

- [ ] **Step 1: Create DataTable component**

Reusable table with: sortable columns (click header), filter row, pagination, row click handler, loading skeleton state, empty state. Uses CSS variables for theming. Smooth hover transitions (150ms).

```typescript
// frontend/components/ui/data-table.tsx
// Props: columns, data, loading, emptyMessage, emptyIcon, onRowClick,
//        pagination (page, pageSize, total, onPageChange),
//        sortable (sortKey, sortDir, onSort)
```

Every list page will use this instead of raw `<table>` elements. This is the single biggest UX improvement since it standardizes sorting, filtering, loading, and empty states across all 55 pages.

- [ ] **Step 2: Create EntityForm component**

Reusable form layout with: collapsible sections, consistent input styling, validation display, submit/cancel buttons with loading state.

- [ ] **Step 3: Create StatusTimeline component**

Horizontal step visualization for workflows (DA lifecycle, payment chain, batch lifecycle). Each step shows: icon, label, status (completed/active/pending), connecting line.

- [ ] **Step 4: Create Toast notification system**

Top-right toast notifications for: success (green), error (red), info (blue). Auto-dismiss after 4s. Smooth slide-in animation.

- [ ] **Step 5: Create Modal component**

Backdrop-blur modal with: smooth open/close animation, consistent header/body/footer layout, close on Escape/outside click.

- [ ] **Step 6: Create PageHeader + EmptyState + Loading components**

PageHeader: title, subtitle, breadcrumbs, action buttons.
EmptyState: centered icon + message + optional action button.
Loading: skeleton rectangles matching content layout.

- [ ] **Step 7: Update Card, Badge, KpiCard to use CSS variables**

Replace all hardcoded colors with `var(--bg-card)`, `var(--text-primary)`, etc.
Add `backdrop-blur-md` and `bg-[var(--glass)]` for the liquid glass effect on cards.
Add `transition-all duration-150` for smooth hover states.

---

## Task 3: Layout + Navigation Overhaul

**Files:**
- Modify: `frontend/components/layout/Sidebar.tsx` - CSS vars + smooth expand/collapse
- Modify: `frontend/components/layout/Header.tsx` - theme toggle + CSS vars
- Modify: `frontend/app/(app)/layout.tsx` - CSS vars

- [ ] **Step 1: Update Sidebar to use CSS variables**

Replace hardcoded `bg-[#111]`, `text-zinc-400`, etc. with CSS variable equivalents. Add smooth 150ms transitions on submenu expand/collapse. Add subtle glass effect on hover.

- [ ] **Step 2: Update Header with theme toggle**

Add Sun/Moon toggle button. Use CSS variables. Add glass effect background.

- [ ] **Step 3: Update app layout**

Use `bg-[var(--bg-primary)]` for main content area. Ensure smooth transition on theme change.

---

## Task 4: Operations Module - Full Page Expansion

**Current: 7 pages. Target: 15 pages.**

New pages to create (all using shared components):

- [ ] **Step 1: `/operations/dispatch-advice/[id]/edit` - DA Edit Form**
Maps to: Alpha ERP `EditDA.aspx`
Full DA editing form (same as create but pre-populated, only for draft status).

- [ ] **Step 2: `/operations/dispatch-advice/[id]/approve` - Factory Approval Page**
Maps to: Alpha ERP `DAFactoryApproval.aspx`
Dedicated approval page: DA summary at top, approval form (stock status, schedule, estimated dispatch, remarks), approve/reject buttons with confirmation modal.

- [ ] **Step 3: `/operations/dispatch-advice/[id]/dispatch` - Dispatch Confirmation**
Maps to: Alpha ERP `DispatchDA.aspx`
Record actual dispatch: mode, LR details, invoice number, transporter selection. StatusTimeline showing DA lifecycle progress.

- [ ] **Step 4: `/operations/dispatch-advice/[id]/follow-up` - Dispatch Follow-up**
Maps to: Alpha ERP `Dispatchfollowup.aspx`
Track post-dispatch: delivery status, customer feedback, delay remarks, delivery confirmation.

- [ ] **Step 5: `/operations/dispatched` - Dispatched Materials List**
Maps to: Alpha ERP `MaterialDispatched.aspx`
DataTable of all dispatched DAs with delivery status, customer, LR, days-since-dispatch.

- [ ] **Step 6: `/operations/due-dates` - Due Date Report**
Maps to: Alpha ERP `DueDateReport.aspx`
DataTable of DAs sorted by due date, color-coded overdue (red), due-today (orange), upcoming (default).

- [ ] **Step 7: `/operations/transport/[id]` - Transport Detail**
Maps to: Alpha ERP `SecondLRDetails.aspx`
Full transport log detail with bill submission form, approval history, payment tracking.

- [ ] **Step 8: Expand existing pages with shared components**
Rewrite all 7 existing pages to use DataTable, PageHeader, StatusTimeline, EntityForm, Toast. Add loading skeletons. Add error boundaries.

---

## Task 5: Production Module - Full Page Expansion

**Current: 8 pages. Target: 14 pages.**

New pages to create:

- [ ] **Step 1: `/production/history` - Production History**
Maps to: Alpha ERP `ProductionHistory.aspx`
DataTable of all completed batches with yield, variance, date range filters.

- [ ] **Step 2: `/production/batches/[id]/variance` - Variance Entry**
Maps to: Alpha ERP `Addvariance.aspx`
Form to record production variance: planned vs actual, yield calculation, loss breakdown.

- [ ] **Step 3: `/production/requisition-slips` - Requisition Slips**
Maps to: Alpha ERP `RequisitionSlipAdd.aspx` + `RequisitionSlipView.aspx`
List of RM requisitions generated from recipes. Create new, view existing, print.

- [ ] **Step 4: `/production/sops/[id]` - SOP Detail**
Maps to: Alpha ERP `AddSOP.aspx` (detail view)
SOP detail with raw material list, parameter ranges, linked reactor, edit capability.

- [ ] **Step 5: `/production/batches/[id]/ms-detail` - MS Plant Batch Detail**
Maps to: Alpha ERP `AddMSBatchDetails.aspx`
Full MS Plant chemical process form: Reaction, Acid Wash, Caustic Wash, Final Wash, Distillation stages with input/output quantities.

- [ ] **Step 6: `/production/recipes/[id]` - Recipe Detail**
Maps to: Alpha ERP recipe view
Recipe detail with items table, cost overhead fields, version history.

---

## Task 6: Procurement Module - Full Page Expansion

**Current: 12 pages. Target: 20 pages.**

New pages to create:

- [ ] **Step 1: `/procurement/indents/[id]` - Indent Detail**
Maps to: Alpha ERP `ViewIndent.aspx`
Indent detail with line items, approval status, linked POs, edit (if draft).

- [ ] **Step 2: `/procurement/purchase-orders/[id]` - PO Detail**
Maps to: Alpha ERP `ApprovePOform.aspx`
PO detail with items, vendor info, documents, approval workflow, convert-from-indent link.

- [ ] **Step 3: `/procurement/purchase-orders/[id]/follow-up` - Supplier Follow-up**
Maps to: Alpha ERP `FollowUpFormDashboard.aspx`
Track delivery follow-ups: delivery info, follow-up done toggle, history.

- [ ] **Step 4: `/procurement/grn/[id]` - GRN Detail**
Maps to: Alpha ERP `NewAddGrn.aspx` (detail view)
GRN detail with items, lot tracking, document attachments, inspection status.

- [ ] **Step 5: `/procurement/grn/[id]/acceptance` - Goods Acceptance**
Maps to: Alpha ERP `GoodsAcceptance.aspx`
Store acceptance after QC: accept quantities, store location, remarks.

- [ ] **Step 6: `/procurement/grn/[id]/inspection` - QC Inspection**
Maps to: Alpha ERP `QualityControl.aspx`
QC inspection for received goods: approve/reject items, quantity reconciliation.

- [ ] **Step 7: `/procurement/rejected-returns` - Rejected Material Returns**
Maps to: Alpha ERP `RejectedReturn.aspx`
List of rejected returns with vendor, items, transport details. Create new return.

- [ ] **Step 8: `/procurement/vendors/[id]` - Vendor Detail**
Maps to: Alpha ERP `FormVendorMaster.aspx`
Full vendor profile: info, evaluation status, PO history, ratings, documents.

- [ ] **Step 9: `/procurement/bill-approvals/[id]` - Bill Detail**
Maps to: Alpha ERP `BillApprovalDashboard.aspx` (detail)
Bill detail with checklist (invoice copy, PO rate match, indent copy, tally entry, advance, GRN), approve/reject.

- [ ] **Step 10: Expand existing pages with shared components**
Rewrite all 12 existing pages with DataTable, PageHeader, EntityForm, Toast.

---

## Task 7: Cross-Module Dashboard

**Files:**
- Modify: `frontend/app/(app)/dashboard/page.tsx`

- [ ] **Step 1: Build unified dashboard**
Maps to: Alpha ERP `Default.aspx` main frame + Director module dashboards.

Sections:
- KPI row: Total DAs (this month), Active Batches, Open POs, Pending Bills
- Operations: Recent DAs with status badges, overdue dispatch warnings
- Production: Active batches with progress, sent-to-QC count
- Procurement: Pending indents, GRNs awaiting inspection, payment pipeline summary
- Quick actions: Create DA, Create Batch, Create Indent, Create PO

---

## Exit Criteria

- [ ] Dark/light theme toggle works with instant switching, persisted in localStorage
- [ ] All 55 pages render correctly in both themes
- [ ] Every page uses shared components (DataTable, PageHeader, EntityForm, etc.)
- [ ] Every Alpha ERP workflow has a corresponding ARECHS page
- [ ] Smooth hover transitions (150ms) on all interactive elements
- [ ] Toast notifications on all create/update/delete actions
- [ ] Loading skeletons on all data-fetching pages
- [ ] Empty states with icons on all list pages
- [ ] StatusTimeline on DA detail, batch detail, payment chain
- [ ] Build passes with zero TypeScript errors
