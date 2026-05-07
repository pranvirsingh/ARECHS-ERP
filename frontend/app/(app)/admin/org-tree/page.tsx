"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/loading";
import {
  Mail,
  Phone,
  ChevronUp,
  Plus,
  Users as UsersIcon,
  X,
  Download,
  Loader2,
} from "lucide-react";

// ----------------------------------------------------------------------------
// Types
// ----------------------------------------------------------------------------

interface OrgNode {
  id: string;
  parent_id: string | null;
  node_type: string;
  name: string;
  code: string | null;
  is_active: boolean;
}

interface Person {
  id: string;
  email: string;
  full_name: string;
  phone: string | null;
  title: string | null;
  org_node_id: string | null;
  reports_to: string | null;
  is_active: boolean;
  is_superadmin: boolean;
}

interface TreeNode {
  person: Person;
  children: TreeNode[];
}

// ----------------------------------------------------------------------------
// Tree helpers
// ----------------------------------------------------------------------------

function buildPersonTree(people: Person[]): TreeNode[] {
  const byId = new Map<string, TreeNode>();
  people.forEach((p) => byId.set(p.id, { person: p, children: [] }));

  const roots: TreeNode[] = [];
  people.forEach((p) => {
    const node = byId.get(p.id)!;
    if (p.reports_to && byId.has(p.reports_to)) {
      byId.get(p.reports_to)!.children.push(node);
    } else {
      roots.push(node);
    }
  });

  // Sort children by name for stable layout
  const sortRec = (n: TreeNode) => {
    n.children.sort((a, b) => a.person.full_name.localeCompare(b.person.full_name));
    n.children.forEach(sortRec);
  };
  roots.sort((a, b) => a.person.full_name.localeCompare(b.person.full_name));
  roots.forEach(sortRec);

  return roots;
}

function getChainAbove(people: Person[], startId: string): Person[] {
  const byId = new Map<string, Person>();
  people.forEach((p) => byId.set(p.id, p));

  const chain: Person[] = [];
  let current = byId.get(startId);
  while (current?.reports_to) {
    const manager = byId.get(current.reports_to);
    if (!manager) break;
    chain.push(manager);
    current = manager;
  }
  return chain;
}

// ----------------------------------------------------------------------------
// Person Card (box locked into position)
// ----------------------------------------------------------------------------

function PersonCard({
  person,
  onShowReportingChain,
}: {
  person: Person;
  onShowReportingChain: (id: string) => void;
}) {
  const initials = person.full_name
    .split(" ")
    .map((s) => s[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();

  return (
    <div
      className="rounded-lg shadow-sm transition-all duration-150 hover:shadow-md"
      style={{
        width: "240px",
        background: "var(--bg-elevated)",
        border: "1px solid var(--border-primary)",
      }}
    >
      <div className="p-3 flex items-start gap-3">
        <div
          className="flex items-center justify-center rounded-full font-semibold text-sm flex-shrink-0"
          style={{
            width: "40px",
            height: "40px",
            background: "var(--accent)",
            color: "#ffffff",
          }}
        >
          {initials}
        </div>
        <div className="flex-1 min-w-0">
          <div
            className="font-medium text-sm truncate"
            style={{ color: "var(--text-primary)" }}
            title={person.full_name}
          >
            {person.full_name}
          </div>
          {person.title && (
            <div
              className="text-xs truncate mt-0.5"
              style={{ color: "var(--text-muted)" }}
              title={person.title}
            >
              {person.title}
            </div>
          )}
        </div>
      </div>

      <div className="px-3 pb-2 space-y-1">
        {person.email && (
          <div
            className="flex items-center gap-1.5 text-xs truncate"
            style={{ color: "var(--text-secondary)" }}
          >
            <Mail size={11} style={{ color: "var(--text-muted)" }} />
            <span className="truncate" title={person.email}>
              {person.email}
            </span>
          </div>
        )}
        {person.phone && (
          <div
            className="flex items-center gap-1.5 text-xs"
            style={{ color: "var(--text-secondary)" }}
          >
            <Phone size={11} style={{ color: "var(--text-muted)" }} />
            <span>{person.phone}</span>
          </div>
        )}
      </div>

      <button
        onClick={() => onShowReportingChain(person.id)}
        className="w-full px-3 py-1.5 text-xs flex items-center justify-center gap-1.5 rounded-b-lg transition-colors duration-150"
        style={{
          color: "var(--text-muted)",
          borderTop: "1px solid var(--border-subtle)",
        }}
        onMouseEnter={(e) => {
          e.currentTarget.style.background = "var(--bg-card-hover)";
          e.currentTarget.style.color = "var(--accent)";
        }}
        onMouseLeave={(e) => {
          e.currentTarget.style.background = "transparent";
          e.currentTarget.style.color = "var(--text-muted)";
        }}
      >
        <ChevronUp size={12} />
        Reporting to
      </button>
    </div>
  );
}

// ----------------------------------------------------------------------------
// Recursive tree renderer (locked grid layout with visible connectors)
// ----------------------------------------------------------------------------

const CONNECTOR_COLOR = "#64748b"; // slate-500, always visible in both themes
const VERTICAL_GAP = 32; // px between parent and children
const SIBLING_GAP = 40; // px between sibling subtrees

function TreeBranch({
  node,
  onShowReportingChain,
  isRoot = false,
}: {
  node: TreeNode;
  onShowReportingChain: (id: string) => void;
  isRoot?: boolean;
}) {
  const hasChildren = node.children.length > 0;
  const multipleChildren = node.children.length > 1;

  return (
    <div className="flex flex-col items-center" style={{ position: "relative" }}>
      {/* The person card */}
      <PersonCard person={node.person} onShowReportingChain={onShowReportingChain} />

      {hasChildren && (
        <>
          {/* Vertical stub down from parent */}
          <div
            style={{
              width: "2px",
              height: `${VERTICAL_GAP / 2}px`,
              background: CONNECTOR_COLOR,
            }}
          />

          {/* Row container for children with horizontal bar overlay */}
          <div
            style={{
              display: "flex",
              alignItems: "flex-start",
              justifyContent: "center",
              gap: `${SIBLING_GAP}px`,
              position: "relative",
              paddingTop: `${VERTICAL_GAP / 2}px`,
            }}
          >
            {/* Horizontal bar spanning first-to-last child (only if multiple) */}
            {multipleChildren && (
              <div
                style={{
                  position: "absolute",
                  top: 0,
                  left: "50%",
                  transform: "translateX(-50%)",
                  // Width calculated dynamically via CSS: children total width minus last gap
                  width: `calc(100% - ${SIBLING_GAP}px)`,
                  height: "2px",
                  background: CONNECTOR_COLOR,
                }}
              />
            )}

            {node.children.map((child) => (
              <div
                key={child.person.id}
                className="flex flex-col items-center"
                style={{ position: "relative" }}
              >
                {/* Vertical stub from horizontal bar down to this child */}
                <div
                  style={{
                    width: "2px",
                    height: `${VERTICAL_GAP / 2}px`,
                    background: CONNECTOR_COLOR,
                    marginTop: `-${VERTICAL_GAP / 2}px`,
                  }}
                />
                <TreeBranch
                  node={child}
                  onShowReportingChain={onShowReportingChain}
                />
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}

// ----------------------------------------------------------------------------
// Reporting Chain Popup (simple, clickable)
// ----------------------------------------------------------------------------

function ReportingChainModal({
  person,
  chain,
  onClose,
  onSelectPerson,
}: {
  person: Person | null;
  chain: Person[];
  onClose: () => void;
  onSelectPerson: (p: Person) => void;
}) {
  if (!person) return null;

  const initials = (name: string) =>
    name
      .split(" ")
      .map((s) => s[0])
      .slice(0, 2)
      .join("")
      .toUpperCase();

  // Chain is bottom-up. Reverse to show top manager first.
  const topDown = [...chain].reverse();

  const Row = ({ p, isSelf }: { p: Person; isSelf: boolean }) => (
    <button
      onClick={() => onSelectPerson(p)}
      className="w-full flex items-center gap-3 px-3 py-2.5 text-left rounded-md transition-colors"
      style={{
        background: isSelf ? "#f0fdfa" : "transparent",
        border: isSelf ? "1px solid #0d9488" : "1px solid transparent",
      }}
      onMouseEnter={(e) => {
        if (!isSelf) e.currentTarget.style.background = "#f3f4f6";
      }}
      onMouseLeave={(e) => {
        if (!isSelf) e.currentTarget.style.background = "transparent";
      }}
    >
      <div
        className="flex items-center justify-center rounded-full font-semibold text-xs flex-shrink-0"
        style={{
          width: "32px",
          height: "32px",
          background: isSelf ? "#0d9488" : "#6b7280",
          color: "#ffffff",
        }}
      >
        {initials(p.full_name)}
      </div>
      <div className="flex-1 min-w-0">
        <div
          className="text-sm font-medium truncate"
          style={{ color: "#111827" }}
        >
          {p.full_name}
        </div>
        {p.title && (
          <div
            className="text-xs truncate"
            style={{ color: "#6b7280" }}
          >
            {p.title}
          </div>
        )}
      </div>
    </button>
  );

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      style={{ background: "rgba(0, 0, 0, 0.5)" }}
      onClick={onClose}
    >
      <div
        className="rounded-lg shadow-xl max-w-sm w-full overflow-hidden"
        style={{ background: "#ffffff" }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div
          className="flex items-center justify-between px-4 py-3 border-b"
          style={{ borderColor: "#e5e7eb" }}
        >
          <h3
            className="text-sm font-semibold"
            style={{ color: "#111827" }}
          >
            Reporting Chain
          </h3>
          <button
            onClick={onClose}
            className="p-1 rounded hover:bg-gray-100"
            style={{ color: "#6b7280" }}
          >
            <X size={16} />
          </button>
        </div>

        {/* Chain */}
        <div className="p-2 max-h-[60vh] overflow-y-auto">
          {chain.length === 0 ? (
            <>
              <Row p={person} isSelf />
              <p
                className="text-xs text-center py-2 px-3"
                style={{ color: "#6b7280" }}
              >
                Top of hierarchy - no manager above
              </p>
            </>
          ) : (
            <>
              {topDown.map((p, idx) => (
                <div key={p.id}>
                  <Row p={p} isSelf={false} />
                  {idx < topDown.length - 1 && (
                    <div className="flex justify-center py-0.5">
                      <ChevronUp size={12} style={{ color: "#9ca3af" }} />
                    </div>
                  )}
                </div>
              ))}
              <div className="flex justify-center py-0.5">
                <ChevronUp size={12} style={{ color: "#9ca3af" }} />
              </div>
              <Row p={person} isSelf />
            </>
          )}
        </div>
      </div>
    </div>
  );
}

// ----------------------------------------------------------------------------
// Main page
// ----------------------------------------------------------------------------

export default function CompanyHierarchyPage() {
  const [companies, setCompanies] = useState<OrgNode[]>([]);
  const [selectedCompanyId, setSelectedCompanyId] = useState<string>("");
  const [people, setPeople] = useState<Person[]>([]);
  const [loadingCompanies, setLoadingCompanies] = useState(true);
  const [loadingPeople, setLoadingPeople] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [selectedPersonForChain, setSelectedPersonForChain] = useState<
    Person | null
  >(null);
  const treeContainerRef = useRef<HTMLDivElement>(null);

  const selectedCompany = useMemo(
    () => companies.find((c) => c.id === selectedCompanyId),
    [companies, selectedCompanyId]
  );

  const handleExportPdf = async () => {
    if (!treeContainerRef.current || exporting) return;
    setExporting(true);
    try {
      // Dynamic import to keep bundle small
      const [{ default: html2canvas }, { default: jsPDF }] = await Promise.all([
        import("html2canvas"),
        import("jspdf"),
      ]);

      // Capture the tree at 2x scale for clarity
      const canvas = await html2canvas(treeContainerRef.current, {
        scale: 2,
        backgroundColor: "#ffffff",
        useCORS: true,
        logging: false,
      });

      const imgData = canvas.toDataURL("image/png");
      const imgWidth = canvas.width;
      const imgHeight = canvas.height;

      // Determine landscape vs portrait based on aspect ratio
      const isLandscape = imgWidth > imgHeight;
      const pdf = new jsPDF({
        orientation: isLandscape ? "landscape" : "portrait",
        unit: "pt",
        format: "a4",
      });

      const pageWidth = pdf.internal.pageSize.getWidth();
      const pageHeight = pdf.internal.pageSize.getHeight();
      const margin = 40;
      const availableWidth = pageWidth - margin * 2;
      const availableHeight = pageHeight - margin * 2 - 60; // reserve space for header

      // Fit image to page while preserving aspect ratio
      const ratio = Math.min(availableWidth / imgWidth, availableHeight / imgHeight);
      const renderWidth = imgWidth * ratio;
      const renderHeight = imgHeight * ratio;
      const xOffset = (pageWidth - renderWidth) / 2;
      const yOffset = margin + 60;

      // Header
      pdf.setFontSize(18);
      pdf.setTextColor(17, 24, 39);
      pdf.text(
        `${selectedCompany?.name || "Company"} - Organization Hierarchy`,
        margin,
        margin + 20
      );
      pdf.setFontSize(10);
      pdf.setTextColor(107, 114, 128);
      pdf.text(
        `Generated on ${new Date().toLocaleDateString("en-IN", {
          day: "2-digit",
          month: "long",
          year: "numeric",
        })} at ${new Date().toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}`,
        margin,
        margin + 38
      );
      pdf.text(
        `Total people: ${people.length}`,
        margin,
        margin + 52
      );

      // Tree image
      pdf.addImage(imgData, "PNG", xOffset, yOffset, renderWidth, renderHeight);

      // Footer
      pdf.setFontSize(8);
      pdf.setTextColor(156, 163, 175);
      pdf.text(
        "ARECHS Unified ERP",
        pageWidth / 2,
        pageHeight - 20,
        { align: "center" }
      );

      // Save
      const filename = `${(selectedCompany?.code || selectedCompany?.name || "company")
        .toLowerCase()
        .replace(/\s+/g, "-")}-hierarchy-${new Date().toISOString().split("T")[0]}.pdf`;
      pdf.save(filename);
    } catch (err) {
      // eslint-disable-next-line no-console
      console.error("PDF export failed:", err);
      alert("Failed to export PDF. Check console for details.");
    } finally {
      setExporting(false);
    }
  };

  // Fetch companies on mount
  useEffect(() => {
    api
      .get("/api/admin/org-nodes")
      .then(async (resp) => {
        if (resp.ok) {
          const nodes = unwrapList<OrgNode>(await resp.json());
          const onlyCompanies = nodes.filter(
            (n) => n.node_type === "company" && n.is_active
          );
          setCompanies(onlyCompanies);
          if (onlyCompanies.length > 0 && !selectedCompanyId) {
            setSelectedCompanyId(onlyCompanies[0].id);
          }
        }
      })
      .finally(() => setLoadingCompanies(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Fetch people when selected company changes
  useEffect(() => {
    if (!selectedCompanyId) return;
    setLoadingPeople(true);
    api
      .get(
        `/api/admin/users?org_node_id=${selectedCompanyId}&include_descendants=true`
      )
      .then(async (resp) => {
        if (resp.ok) setPeople(unwrapList<Person>(await resp.json()));
      })
      .finally(() => setLoadingPeople(false));
  }, [selectedCompanyId]);

  const tree = useMemo(() => buildPersonTree(people), [people]);

  const chain = useMemo(
    () => (selectedPersonForChain ? getChainAbove(people, selectedPersonForChain.id) : []),
    [selectedPersonForChain, people]
  );

  const handleShowReportingChain = (id: string) => {
    const p = people.find((p) => p.id === id);
    if (p) setSelectedPersonForChain(p);
  };

  return (
    <div>
      <PageHeader
        title="Company Hierarchy"
        subtitle="People reporting structure — select a company to view its org chart"
        breadcrumbs={[
          { label: "Admin", href: "/admin" },
          { label: "Company Hierarchy" },
        ]}
        actions={
          selectedCompanyId && (
            <div className="flex items-center gap-2">
              <button
                onClick={handleExportPdf}
                disabled={exporting || people.length === 0}
                className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors duration-150 disabled:opacity-50 disabled:cursor-not-allowed"
                style={{
                  background: "transparent",
                  color: "var(--text-primary)",
                  border: "1px solid var(--border-primary)",
                }}
              >
                {exporting ? (
                  <Loader2 size={16} className="animate-spin" />
                ) : (
                  <Download size={16} />
                )}
                {exporting ? "Exporting..." : "Export PDF"}
              </button>
              <Link
                href={`/admin/org-tree/new?company=${selectedCompanyId}`}
                className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors duration-150"
                style={{ background: "var(--accent)", color: "#ffffff" }}
              >
                <Plus size={16} />
                Add Person
              </Link>
            </div>
          )
        }
      />

      {/* Company selector */}
      <Card className="mb-4">
        <CardContent className="p-4">
          <label
            className="block text-xs font-medium uppercase tracking-wider mb-2"
            style={{ color: "var(--text-muted)" }}
          >
            Company
          </label>
          {loadingCompanies ? (
            <Skeleton className="h-10 w-full max-w-md" />
          ) : companies.length === 0 ? (
            <div className="flex items-center gap-3">
              <span
                className="text-sm"
                style={{ color: "var(--text-muted)" }}
              >
                No companies found.
              </span>
              <Link
                href="/admin/companies/new"
                className="text-sm font-medium"
                style={{ color: "var(--accent)" }}
              >
                Create a company first
              </Link>
            </div>
          ) : (
            <select
              value={selectedCompanyId}
              onChange={(e) => setSelectedCompanyId(e.target.value)}
              className="rounded-lg px-3 py-2 text-sm w-full max-w-md"
              style={{
                background: "var(--bg-input)",
                border: "1px solid var(--border-primary)",
                color: "var(--text-primary)",
              }}
            >
              {companies.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                  {c.code ? ` (${c.code})` : ""}
                </option>
              ))}
            </select>
          )}
        </CardContent>
      </Card>

      {/* People hierarchy */}
      {loadingPeople ? (
        <Card>
          <CardContent className="p-6 space-y-3">
            <Skeleton className="h-24 w-full" />
            <Skeleton className="h-24 w-full" />
          </CardContent>
        </Card>
      ) : !selectedCompanyId ? null : tree.length === 0 ? (
        <Card>
          <CardContent className="p-0">
            <EmptyState
              icon={UsersIcon}
              title="No people in this company yet"
              description="Add people to start building the reporting hierarchy."
              action={
                <Link
                  href={`/admin/org-tree/new?company=${selectedCompanyId}`}
                  className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium"
                  style={{ background: "var(--accent)", color: "#ffffff" }}
                >
                  <Plus size={14} />
                  Add First Person
                </Link>
              }
            />
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardContent className="p-8 overflow-x-auto">
            <div
              ref={treeContainerRef}
              className="flex items-start justify-center min-w-max"
              style={{ gap: `${SIBLING_GAP}px`, padding: "16px" }}
            >
              {tree.map((root) => (
                <TreeBranch
                  key={root.person.id}
                  node={root}
                  onShowReportingChain={handleShowReportingChain}
                  isRoot
                />
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      <ReportingChainModal
        person={selectedPersonForChain}
        chain={chain}
        onClose={() => setSelectedPersonForChain(null)}
        onSelectPerson={(p) => setSelectedPersonForChain(p)}
      />
    </div>
  );
}
