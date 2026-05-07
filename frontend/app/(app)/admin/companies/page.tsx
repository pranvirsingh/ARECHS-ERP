"use client";

import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";
import { OrgNode } from "@/lib/types";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/loading";
import {
  Building2,
  ChevronRight,
  ChevronDown,
  Plus,
  Globe,
  Factory,
  Briefcase,
  MapPin,
  Layers,
} from "lucide-react";
import Link from "next/link";

interface TreeOrgNode extends OrgNode {
  children: TreeOrgNode[];
}

function buildTree(nodes: OrgNode[]): TreeOrgNode[] {
  const map = new Map<string | null, OrgNode[]>();
  for (const node of nodes) {
    const parentId = node.parent_id;
    if (!map.has(parentId)) map.set(parentId, []);
    map.get(parentId)!.push(node);
  }

  function getChildren(parentId: string | null): TreeOrgNode[] {
    return (map.get(parentId) || [])
      .sort((a, b) => a.sort_order - b.sort_order)
      .map((node) => ({
        ...node,
        children: getChildren(node.id),
      }));
  }

  return getChildren(null);
}

const NODE_ICONS: Record<string, typeof Building2> = {
  group: Globe,
  company: Building2,
  region: MapPin,
  bu: Briefcase,
  department: Layers,
  plant: Factory,
};

const NODE_VARIANTS: Record<string, "info" | "success" | "warning" | "error" | "default" | "outline"> = {
  group: "info",
  company: "success",
  region: "warning",
  bu: "default",
  department: "outline",
  plant: "info",
};

function TreeNode({ node, depth }: { node: TreeOrgNode; depth: number }) {
  const [expanded, setExpanded] = useState(true);
  const hasChildren = node.children.length > 0;
  const Icon = NODE_ICONS[node.node_type] || Building2;

  return (
    <div style={{ marginLeft: depth * 28 }}>
      <div
        className="flex items-center gap-2 py-2 px-2 rounded-md transition-colors duration-150 group"
        onMouseEnter={(e) => (e.currentTarget.style.background = "var(--bg-card-hover)")}
        onMouseLeave={(e) => (e.currentTarget.style.background = "transparent")}
      >
        {hasChildren ? (
          <button
            onClick={() => setExpanded(!expanded)}
            className="p-0.5 rounded transition-colors duration-150"
            style={{ color: "var(--text-muted)" }}
          >
            {expanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
          </button>
        ) : (
          <span className="w-5" />
        )}
        <Icon size={14} style={{ color: "var(--text-muted)" }} />
        <Badge variant={NODE_VARIANTS[node.node_type] || "default"}>
          {node.node_type}
        </Badge>
        <span className="text-sm font-medium" style={{ color: "var(--text-primary)" }}>
          {node.name}
        </span>
        {node.code && (
          <span className="text-xs font-mono" style={{ color: "var(--text-faint)" }}>
            ({node.code})
          </span>
        )}
        {!node.is_active && (
          <Badge variant="error">inactive</Badge>
        )}
      </div>
      {expanded &&
        node.children.map((child) => (
          <TreeNode key={child.id} node={child} depth={depth + 1} />
        ))}
    </div>
  );
}

export default function OrgTreePage() {
  const [nodes, setNodes] = useState<OrgNode[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get("/api/admin/org-nodes")
      .then(async (resp) => {
        if (resp.ok) setNodes(unwrapList<OrgNode>(await resp.json()));
      })
      .finally(() => setLoading(false));
  }, []);

  const tree = buildTree(nodes);

  return (
    <div>
      <PageHeader
        title="Companies & Structure"
        subtitle="Manage companies, business units, divisions, and plants"
        breadcrumbs={[
          { label: "Admin", href: "/admin" },
          { label: "Companies & Structure" },
        ]}
        actions={
          <Link
            href="/admin/companies/new"
            className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors duration-150"
            style={{ background: "var(--accent)", color: "#ffffff" }}
          >
            <Plus size={16} />
            Add Node
          </Link>
        }
      />

      {loading ? (
        <Card>
          <CardContent className="p-6 space-y-3">
            {Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} className="h-6 w-full" />
            ))}
          </CardContent>
        </Card>
      ) : tree.length === 0 ? (
        <Card>
          <CardContent className="p-0">
            <EmptyState
              icon={Building2}
              title="No organization nodes"
              description="Create your first organization node to get started."
              action={
                <Link
                  href="/admin/companies/new"
                  className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium"
                  style={{ background: "var(--accent)", color: "#ffffff" }}
                >
                  <Plus size={14} />
                  Add First Node
                </Link>
              }
            />
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardContent className="p-4">
            {tree.map((node) => (
              <TreeNode key={node.id} node={node} depth={0} />
            ))}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
