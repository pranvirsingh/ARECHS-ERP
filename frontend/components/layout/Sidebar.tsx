"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, useEffect } from "react";
import { cn } from "@/lib/utils";
import { useAuth } from "@/components/auth/AuthProvider";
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

interface SubItem {
  label: string;
  href: string;
}

interface NavItem {
  label: string;
  href: string;
  icon: LucideIcon;
  subItems?: SubItem[];
}

interface NavGroup {
  label: string | null;
  items: NavItem[];
}

const NAV_GROUPS: NavGroup[] = [
  {
    label: null,
    items: [
      { label: "Dashboard", href: "/dashboard", icon: LayoutDashboard },
    ],
  },
  {
    label: "Operations",
    items: [
      {
        label: "Dispatch & Logistics",
        href: "/operations",
        icon: Truck,
        subItems: [
          { label: "Overview", href: "/operations" },
          { label: "Dispatch Advice", href: "/operations/dispatch-advice" },
          { label: "Dispatched", href: "/operations/dispatched" },
          { label: "Due Dates", href: "/operations/due-dates" },
          { label: "Invoices", href: "/operations/invoices" },
          { label: "Transport Logs", href: "/operations/transport" },
          { label: "Gate Passes", href: "/operations/gate-passes" },
        ],
      },
      {
        label: "Production",
        href: "/production",
        icon: Factory,
        subItems: [
          { label: "Overview", href: "/production" },
          { label: "Batches", href: "/production/batches" },
          { label: "History", href: "/production/history" },
          { label: "Requisition Slips", href: "/production/requisition-slips" },
          { label: "Reactors", href: "/production/reactors" },
          { label: "Recipes", href: "/production/recipes" },
          { label: "SOPs", href: "/production/sops" },
          { label: "FP Codes", href: "/production/fp-codes" },
        ],
      },
      {
        label: "Procurement",
        href: "/procurement",
        icon: ShoppingCart,
        subItems: [
          { label: "Overview", href: "/procurement" },
          { label: "Indents", href: "/procurement/indents" },
          { label: "Purchase Orders", href: "/procurement/purchase-orders" },
          { label: "GRN", href: "/procurement/grn" },
          { label: "Vendors", href: "/procurement/vendors" },
          { label: "Bill Approvals", href: "/procurement/bill-approvals" },
          { label: "Cost Sheets", href: "/procurement/cost-sheets" },
          { label: "Payments", href: "/procurement/payments" },
          { label: "Rejected Returns", href: "/procurement/rejected-returns" },
          { label: "Help Tickets", href: "/procurement/help-tickets" },
        ],
      },
      {
        label: "Inventory",
        href: "/inventory",
        icon: Package,
        subItems: [
          { label: "Overview", href: "/inventory" },
          { label: "Stock Items", href: "/inventory/stock" },
          { label: "Godowns", href: "/inventory/godowns" },
          { label: "Transfers", href: "/inventory/transfers" },
          { label: "Inward", href: "/inventory/inward" },
          { label: "Alerts", href: "/inventory/alerts" },
          { label: "Equipment", href: "/inventory/equipment" },
          { label: "Assets", href: "/inventory/assets" },
        ],
      },
      {
        label: "Quality",
        href: "/quality",
        icon: ClipboardCheck,
        subItems: [
          { label: "Overview", href: "/quality" },
          { label: "Batch Testing", href: "/quality/batch-testing" },
          { label: "COA", href: "/quality/coa" },
          { label: "Specifications", href: "/quality/specifications" },
          { label: "Raw Material Specs", href: "/quality/raw-material-specs" },
          { label: "Parameters", href: "/quality/parameters" },
          { label: "Complaints", href: "/quality/complaints" },
          { label: "Non-Conformance", href: "/quality/non-conformance" },
          { label: "R&D Projects", href: "/quality/research" },
        ],
      },
      { label: "Samples", href: "/samples", icon: FlaskConical },
    ],
  },
  {
    label: "Commercial",
    items: [
      {
        label: "Trade",
        href: "/trade",
        icon: Globe,
        subItems: [
          { label: "Overview", href: "/trade" },
          { label: "Imports", href: "/trade/imports" },
          { label: "Exports", href: "/trade/exports" },
          { label: "LC", href: "/trade/lc" },
          { label: "Customs Docs", href: "/trade/customs" },
          { label: "Forex Rates", href: "/trade/forex" },
        ],
      },
      {
        label: "Sales & CRM",
        href: "/sales",
        icon: Users,
        subItems: [
          { label: "Overview", href: "/sales" },
          { label: "Contacts", href: "/sales/contacts" },
          { label: "Distributors", href: "/sales/distributors" },
          { label: "Leads", href: "/sales/leads" },
          { label: "Pipeline", href: "/sales/pipeline" },
          { label: "Enquiries", href: "/sales/enquiries" },
          { label: "Quotations", href: "/sales/quotations" },
          { label: "Tour Plans", href: "/sales/tour-plans" },
          { label: "Daily Activity", href: "/sales/daily-activity" },
          { label: "Complaints", href: "/sales/complaints" },
        ],
      },
      {
        label: "Outreach",
        href: "/outreach",
        icon: Send,
        subItems: [
          { label: "Overview", href: "/outreach" },
          { label: "Campaigns", href: "/outreach/campaigns" },
          { label: "Sequences", href: "/outreach/sequences" },
          { label: "Templates", href: "/outreach/templates" },
          { label: "Inbox", href: "/outreach/inbox" },
          { label: "Pipeline", href: "/outreach/pipeline" },
          { label: "Accounts", href: "/outreach/accounts" },
          { label: "Warmup", href: "/outreach/warmup" },
          { label: "Conferences", href: "/outreach/conferences" },
        ],
      },
    ],
  },
  {
    label: "Market Intelligence",
    items: [
      {
        label: "Market Map",
        href: "/market",
        icon: Map,
        subItems: [
          { label: "Dashboard", href: "/market" },
          { label: "Map", href: "/market/map" },
          { label: "Market Master", href: "/market/companies" },
          { label: "RA Dashboard", href: "/market/ras" },
        ],
      },
    ],
  },
  {
    label: "Back Office",
    items: [
      {
        label: "HR & Payroll",
        href: "/hr",
        icon: UserCog,
        subItems: [
          { label: "Overview", href: "/hr" },
          { label: "Employees", href: "/hr/employees" },
          { label: "Attendance", href: "/hr/attendance" },
          { label: "Leave", href: "/hr/leave" },
          { label: "Payroll", href: "/hr/payroll" },
          { label: "Travel", href: "/hr/travel" },
          { label: "Hiring", href: "/hr/hiring" },
          { label: "Interviews", href: "/hr/interviews" },
          { label: "Evaluations", href: "/hr/evaluations" },
          { label: "Separations", href: "/hr/separations" },
          { label: "Complaints", href: "/hr/complaints" },
        ],
      },
      {
        label: "Finance",
        href: "/finance",
        icon: Landmark,
        subItems: [
          { label: "Overview", href: "/finance" },
          { label: "Budgets", href: "/finance/budgets" },
          { label: "Expenses", href: "/finance/expenses" },
          { label: "Revenue", href: "/finance/revenue" },
          { label: "Vouchers", href: "/finance/vouchers" },
          { label: "Tally P&L", href: "/finance/tally/pl" },
          { label: "Tally Outstanding", href: "/finance/tally/outstanding" },
        ],
      },
      {
        label: "Documents",
        href: "/documents",
        icon: FileText,
        subItems: [
          { label: "All Documents", href: "/documents" },
          { label: "Categories", href: "/documents/categories" },
          { label: "Upload", href: "/documents/upload" },
        ],
      },
      {
        label: "Reports",
        href: "/reporting",
        icon: BarChart3,
        subItems: [
          { label: "Dashboard", href: "/reporting/dashboard" },
          { label: "Report Builder", href: "/reporting/builder" },
          { label: "Scheduled", href: "/reporting/scheduled" },
          { label: "Text-to-SQL", href: "/reporting/text-to-sql" },
        ],
      },
    ],
  },
  {
    label: "System",
    items: [
      {
        label: "Admin",
        href: "/admin",
        icon: Settings,
        subItems: [
          { label: "Users", href: "/admin/users" },
          { label: "Roles & Permissions", href: "/admin/roles" },
          { label: "Companies & Structure", href: "/admin/companies" },
          { label: "Company Hierarchy", href: "/admin/org-tree" },
          { label: "Delegation of Authority", href: "/admin/approval-chains" },
          { label: "Master Data", href: "/admin/masters" },
          { label: "Bulk Upload", href: "/admin/bulk-upload" },
          { label: "Tally Mapping", href: "/admin/tally-mapping" },
          { label: "Tally Sales Sync", href: "/admin/tally-sync" },
          { label: "Transporters", href: "/admin/transporters" },
          { label: "Tasks", href: "/admin/tasks" },
          { label: "Notices", href: "/admin/notices" },
          { label: "Holidays", href: "/admin/holidays" },
          { label: "Notifications", href: "/admin/notifications" },
          { label: "Integration Status", href: "/admin/integration" },
          { label: "Error Log", href: "/admin/errors" },
          { label: "Audit Log", href: "/admin/audit-log" },
        ],
      },
    ],
  },
];

function NavItemComponent({ item }: { item: NavItem }) {
  const pathname = usePathname();
  const isActive = pathname === item.href || pathname.startsWith(item.href + "/");
  const hasSubItems = item.subItems && item.subItems.length > 0;
  const [expanded, setExpanded] = useState(isActive);
  const Icon = item.icon;

  if (!hasSubItems) {
    return (
      <Link
        href={item.href}
        className={cn(
          "flex items-center gap-3 px-3 py-2 text-sm rounded transition-all duration-150",
          isActive ? "border-r-2" : ""
        )}
        style={{
          color: isActive ? "var(--text-primary)" : "var(--text-secondary)",
          backgroundColor: isActive ? "var(--bg-elevated)" : "transparent",
          borderColor: isActive ? "var(--accent)" : "transparent",
        }}
        onMouseEnter={(e) => {
          if (!isActive) {
            e.currentTarget.style.color = "var(--text-primary)";
            e.currentTarget.style.backgroundColor = "var(--bg-card-hover)";
          }
        }}
        onMouseLeave={(e) => {
          if (!isActive) {
            e.currentTarget.style.color = "var(--text-secondary)";
            e.currentTarget.style.backgroundColor = "transparent";
          }
        }}
      >
        <Icon size={16} />
        {item.label}
      </Link>
    );
  }

  return (
    <div>
      <button
        onClick={() => setExpanded(!expanded)}
        className={cn(
          "flex items-center gap-3 px-3 py-2 text-sm rounded transition-all duration-150 w-full"
        )}
        style={{
          color: isActive ? "var(--text-primary)" : "var(--text-secondary)",
          backgroundColor: isActive ? "var(--bg-elevated)" : "transparent",
        }}
        onMouseEnter={(e) => {
          if (!isActive) {
            e.currentTarget.style.color = "var(--text-primary)";
            e.currentTarget.style.backgroundColor = "var(--bg-card-hover)";
          }
        }}
        onMouseLeave={(e) => {
          if (!isActive) {
            e.currentTarget.style.color = "var(--text-secondary)";
            e.currentTarget.style.backgroundColor = "transparent";
          }
        }}
      >
        <Icon size={16} />
        <span className="flex-1 text-left">{item.label}</span>
        {expanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
      </button>
      {expanded && (
        <div
          className="ml-5 mt-0.5 space-y-0.5 border-l pl-3"
          style={{ borderColor: "var(--border-subtle)" }}
        >
          {item.subItems!.map((sub) => {
            const subActive = pathname === sub.href;
            return (
              <Link
                key={sub.href}
                href={sub.href}
                className={cn(
                  "block px-2 py-1.5 text-xs rounded transition-all duration-150",
                  subActive ? "font-medium" : ""
                )}
                style={{
                  color: subActive ? "var(--accent)" : "var(--text-muted)",
                }}
                onMouseEnter={(e) => {
                  if (!subActive) {
                    e.currentTarget.style.color = "var(--text-secondary)";
                  }
                }}
                onMouseLeave={(e) => {
                  if (!subActive) {
                    e.currentTarget.style.color = "var(--text-muted)";
                  }
                }}
              >
                {sub.label}
              </Link>
            );
          })}
        </div>
      )}
    </div>
  );
}

function activeModule(pathname: string): string | null {
  const seg = pathname.split("/")[1] || "";
  const map: Record<string, string> = {
    operations: "Operations",
    production: "Operations",
    procurement: "Operations",
    inventory: "Operations",
    quality: "Operations",
    samples: "Operations",
    sales: "Commercial",
    outreach: "Commercial",
    trade: "Commercial",
    market: "Market Intelligence",
    hr: "Back Office",
    finance: "Back Office",
    documents: "Back Office",
    reporting: "Back Office",
    admin: "System",
  };
  return map[seg] || null;
}

export function Sidebar() {
  const pathname = usePathname();
  const { hasPermission, user } = useAuth();
  const [focusMode, setFocusMode] = useState(false);

  useEffect(() => {
    const saved = localStorage.getItem("sidebar_focus_mode");
    if (saved === "true") setFocusMode(true);
  }, []);

  useEffect(() => {
    localStorage.setItem("sidebar_focus_mode", String(focusMode));
  }, [focusMode]);

  // Map sidebar href prefix → permission.module name so we can gate each item
  // against the user's granted modules. The dashboard (/dashboard) is always
  // visible — it's the post-login landing page. The keys here must match the
  // backend URL_TO_MODULE map in module_access_middleware.py.
  const HREF_TO_MODULE: Record<string, string> = {
    "/admin": "admin",
    "/operations": "operations",
    "/production": "production",
    "/procurement": "procurement",
    "/sales": "sales",
    "/outreach": "outreach",
    "/inventory": "inventory",
    "/trade": "trade",
    "/quality": "quality",
    "/reporting": "reporting",
    "/documents": "docstore",
    "/samples": "samples",
    "/hr": "hr",
    "/finance": "finance",
    "/market": "market",
  };

  function moduleFor(href: string): string | null {
    if (href === "/dashboard") return null; // always allowed
    for (const prefix in HREF_TO_MODULE) {
      if (href === prefix || href.startsWith(prefix + "/")) {
        return HREF_TO_MODULE[prefix];
      }
    }
    return null;
  }

  // A user with zero explicit permission rows is treated as legacy/unscoped
  // (full access, mirrors the backend middleware). Anyone else only sees
  // sidebar items for modules they hold a permission row in.
  const isLegacyUser = !!user && !user.is_superadmin && (user.permissions || []).length === 0;

  const isItemAllowed = (href: string): boolean => {
    const module = moduleFor(href);
    if (module === null) return true;
    // Admin is always gated — even legacy users (zero permission rows) must
    // hold explicit (admin, view) or be superadmin to see it.
    if (module === "admin") return hasPermission("admin", "view");
    if (isLegacyUser) return true;
    return hasPermission(module, "view");
  };

  const permissionFiltered = NAV_GROUPS
    .map((g) => ({ ...g, items: g.items.filter((item) => isItemAllowed(item.href)) }))
    .filter((g) => g.items.length > 0);

  const visibleGroups = focusMode
    ? permissionFiltered.filter(g => g.label === null || g.label === activeModule(pathname))
    : permissionFiltered;

  return (
    <aside
      className="fixed left-0 top-0 h-screen w-56 backdrop-blur-md border-r flex flex-col z-50"
      style={{
        background: "var(--glass)",
        borderColor: "var(--border-primary)",
      }}
    >
      <div
        className="p-4 border-b"
        style={{ borderColor: "var(--border-primary)" }}
      >
        <h1
          className="text-sm font-semibold tracking-wide"
          style={{ color: "var(--text-primary)" }}
        >
          ARECHS
        </h1>
        <p
          className="text-[10px] mt-0.5"
          style={{ color: "var(--text-muted)" }}
        >
          Unified ERP
        </p>
      </div>

      <button
        onClick={() => setFocusMode(v => !v)}
        className="w-full px-3 py-2 mb-2 text-xs font-medium border-b"
        style={{ color: "var(--text-muted)", borderColor: "var(--border-primary)" }}
        title="Toggle focus mode (show only current module)"
      >
        {focusMode ? "Show all modules" : "Focus current module"}
      </button>

      <nav className="flex-1 py-2 overflow-y-auto space-y-4">
        {visibleGroups.map((group, gi) => (
          <div key={gi}>
            {group.label && (
              <p
                className="px-4 text-[10px] font-semibold uppercase tracking-wider mb-1"
                style={{ color: "var(--text-faint)" }}
              >
                {group.label}
              </p>
            )}
            <div className="space-y-0.5 px-2">
              {group.items.map((item) => (
                <NavItemComponent key={item.href} item={item} />
              ))}
            </div>
          </div>
        ))}
      </nav>
    </aside>
  );
}
