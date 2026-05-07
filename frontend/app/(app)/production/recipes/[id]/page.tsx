"use client";

import { useEffect, useState, useCallback } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DataTable } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { KpiCard } from "@/components/ui/kpi-card";
import { Skeleton } from "@/components/ui/loading";
import {
  Beaker,
  Package,
  DollarSign,
  Zap,
  Users,
  PackageOpen,
  Layers,
} from "lucide-react";

interface Recipe {
  id: string;
  recipe_code: string;
  product_id: string | null;
  product_name: string | null;
  fp_code: string | null;
  is_active: boolean;
  total_finished_good: string | null;
  power_fuel: string | null;
  labor: string | null;
  packing_cost: string | null;
  other_overhead: string | null;
  items: RecipeItem[];
}

interface RecipeItem {
  item_order?: number;
  raw_material_id: string | null;
  raw_material_name: string | null;
  quantity: string;
  unit: string | null;
}

export default function RecipeDetailPage() {
  const params = useParams();
  const recipeId = params.id as string;

  const [recipe, setRecipe] = useState<Recipe | null>(null);
  const [loading, setLoading] = useState(true);

  const loadRecipe = useCallback(async () => {
    try {
      const res = await api.get(`/api/production/recipes/${recipeId}`);
      if (res.ok) {
        setRecipe(await res.json());
      } else {
        // Fallback: fetch all recipes and find by ID
        const allRes = await api.get("/api/production/recipes");
        if (allRes.ok) {
          const data = await allRes.json();
          const items = Array.isArray(data) ? data : data.items || [];
          const found = items.find((r: Recipe) => r.id === recipeId);
          if (found) setRecipe(found);
        }
      }
    } catch {
      // handle silently
    } finally {
      setLoading(false);
    }
  }, [recipeId]);

  useEffect(() => {
    loadRecipe();
  }, [loadRecipe]);

  if (loading) {
    return (
      <div>
        <PageHeader
          title="Loading..."
          breadcrumbs={[
            { label: "Production", href: "/production" },
            { label: "Recipes", href: "/production/recipes" },
          ]}
        />
        <div className="space-y-4">
          <Skeleton className="h-24 w-full" />
          <div className="grid grid-cols-5 gap-4">
            {Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} className="h-20 w-full" />
            ))}
          </div>
          <Skeleton className="h-48 w-full" />
        </div>
      </div>
    );
  }

  if (!recipe) {
    return (
      <div>
        <PageHeader
          title="Recipe Not Found"
          breadcrumbs={[
            { label: "Production", href: "/production" },
            { label: "Recipes", href: "/production/recipes" },
          ]}
        />
        <p className="text-sm" style={{ color: "var(--error)" }}>Recipe not found.</p>
      </div>
    );
  }

  const itemColumns = [
    {
      key: "item_order",
      label: "#",
      render: (row: Record<string, unknown>, _idx?: number) => {
        const item = row as unknown as RecipeItem;
        return item.item_order ?? "\u2014";
      },
    },
    {
      key: "raw_material_name",
      label: "Raw Material",
      sortable: true,
      render: (row: Record<string, unknown>) => {
        const item = row as unknown as RecipeItem;
        return item.raw_material_name || item.raw_material_id || "\u2014";
      },
    },
    { key: "quantity", label: "Quantity", sortable: true },
    { key: "unit", label: "Unit" },
  ];

  const costFields = [
    { title: "Total Finished Good", value: recipe.total_finished_good || "\u2014", icon: DollarSign },
    { title: "Power/Fuel", value: recipe.power_fuel || "\u2014", icon: Zap },
    { title: "Labor", value: recipe.labor || "\u2014", icon: Users },
    { title: "Packing Cost", value: recipe.packing_cost || "\u2014", icon: PackageOpen },
    { title: "Other Overhead", value: recipe.other_overhead || "\u2014", icon: Layers },
  ];

  return (
    <div>
      <PageHeader
        title={recipe.recipe_code}
        subtitle={recipe.product_name || undefined}
        breadcrumbs={[
          { label: "Production", href: "/production" },
          { label: "Recipes", href: "/production/recipes" },
          { label: recipe.recipe_code },
        ]}
        actions={
          <div className="flex items-center gap-2">
            <Badge variant={recipe.is_active ? "success" : "error"}>
              {recipe.is_active ? "Active" : "Inactive"}
            </Badge>
            {recipe.fp_code && (
              <Badge variant="outline">FP: {recipe.fp_code}</Badge>
            )}
          </div>
        }
      />

      {/* Info card */}
      <Card className="mb-6">
        <CardContent className="p-4">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div>
              <p className="text-[11px] uppercase tracking-wider" style={{ color: "var(--text-faint)" }}>
                Recipe Code
              </p>
              <p className="text-sm font-medium mt-0.5" style={{ color: "var(--text-primary)" }}>
                {recipe.recipe_code}
              </p>
            </div>
            <div>
              <p className="text-[11px] uppercase tracking-wider" style={{ color: "var(--text-faint)" }}>
                Product
              </p>
              <p className="text-sm font-medium mt-0.5" style={{ color: "var(--text-primary)" }}>
                {recipe.product_name || "\u2014"}
              </p>
            </div>
            <div>
              <p className="text-[11px] uppercase tracking-wider" style={{ color: "var(--text-faint)" }}>
                FP Code
              </p>
              <p className="text-sm font-medium mt-0.5" style={{ color: "var(--text-primary)" }}>
                {recipe.fp_code || "\u2014"}
              </p>
            </div>
            <div>
              <p className="text-[11px] uppercase tracking-wider" style={{ color: "var(--text-faint)" }}>
                Items Count
              </p>
              <p className="text-sm font-medium mt-0.5" style={{ color: "var(--text-primary)" }}>
                {recipe.items?.length || 0}
              </p>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Cost Overheads */}
      <div className="mb-6">
        <h2
          className="text-sm font-medium mb-3"
          style={{ color: "var(--text-secondary)" }}
        >
          Cost Overheads
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-5 gap-4">
          {costFields.map((f) => (
            <KpiCard key={f.title} title={f.title} value={f.value} icon={f.icon} />
          ))}
        </div>
      </div>

      {/* Recipe Items */}
      <Card>
        <CardHeader>
          <CardTitle>Recipe Items</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <DataTable
            columns={itemColumns}
            data={(recipe.items || [])}
            emptyMessage="No items in this recipe"
            emptyIcon={Beaker}
          />
        </CardContent>
      </Card>
    </div>
  );
}
