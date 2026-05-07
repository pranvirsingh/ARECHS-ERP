"use client";

import { useEffect, useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { BookOpen } from "lucide-react";

interface SOP {
  id: string;
  sop_name: string;
  reactor_id: string;
  product_id: string | null;
  product_name: string | null;
  description: string | null;
  plant_type: string;
  is_active: boolean;
}

interface Reactor {
  id: string;
  reactor_name: string;
}

const PLANT_BADGE: Record<string, "info" | "warning"> = {
  polymer: "info",
  ms_plant: "warning",
};

export default function SOPsListPage() {
  const router = useRouter();
  const [sops, setSOPs] = useState<SOP[]>([]);
  const [reactors, setReactors] = useState<Reactor[]>([]);
  const [loading, setLoading] = useState(true);

  const reactorMap = Object.fromEntries(reactors.map((r) => [r.id, r.reactor_name]));

  const fetchData = useCallback(async () => {
    try {
      const [sRes, rRes] = await Promise.all([
        api.get("/api/production/sops"),
        api.get("/api/production/reactors"),
      ]);
      if (sRes.ok) setSOPs(await sRes.json());
      if (rRes.ok) setReactors(await rRes.json());
    } catch {
      // handle silently
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const columns = [
    {
      key: "sop_name",
      label: "SOP Name",
      sortable: true,
      render: (row: Record<string, unknown>) => (
        <span className="font-medium" style={{ color: "var(--accent)" }}>
          {row.sop_name as string}
        </span>
      ),
    },
    {
      key: "reactor_id",
      label: "Reactor",
      render: (row: Record<string, unknown>) =>
        reactorMap[row.reactor_id as string] || (row.reactor_id as string) || "\u2014",
    },
    {
      key: "product_name",
      label: "Product",
      render: (row: Record<string, unknown>) =>
        (row.product_name as string) || (row.product_id as string) || "\u2014",
    },
    {
      key: "plant_type",
      label: "Plant Type",
      render: (row: Record<string, unknown>) => (
        <Badge variant={PLANT_BADGE[row.plant_type as string] || "default"}>
          {(row.plant_type as string).replace(/_/g, " ")}
        </Badge>
      ),
    },
    {
      key: "is_active",
      label: "Active",
      render: (row: Record<string, unknown>) => (
        <Badge variant={row.is_active ? "success" : "error"}>
          {row.is_active ? "Active" : "Inactive"}
        </Badge>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Standard Operating Procedures"
        subtitle="SOPs linked to reactors and products."
        breadcrumbs={[
          { label: "Production", href: "/production" },
          { label: "SOPs" },
        ]}
      />

      <DataTable
        columns={columns}
        data={sops}
        loading={loading}
        emptyMessage="No SOPs found"
        emptyIcon={BookOpen}
        onRowClick={(row) => router.push(`/production/sops/${row.id}`)}
      />
    </div>
  );
}
