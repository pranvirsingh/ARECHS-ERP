"use client";

import { useEffect, useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { Beaker } from "lucide-react";

interface Recipe {
  id: string;
  recipe_code: string;
  product_id: string | null;
  product_name: string | null;
  fp_code: string | null;
  is_active: boolean;
  items: RecipeItem[];
}

interface RecipeItem {
  item_order?: number;
  raw_material_id: string | null;
  raw_material_name: string | null;
  quantity: string;
  unit: string | null;
}

export default function RecipesListPage() {
  const router = useRouter();
  const [recipes, setRecipes] = useState<Recipe[]>([]);
  const [loading, setLoading] = useState(true);

  const fetchRecipes = useCallback(async () => {
    try {
      const res = await api.get("/api/production/recipes");
      if (res.ok) {
        const data = await res.json();
        setRecipes(Array.isArray(data) ? data : data.items || []);
      }
    } catch {
      // handle silently
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchRecipes();
  }, [fetchRecipes]);

  const columns = [
    {
      key: "recipe_code",
      label: "Recipe Code",
      sortable: true,
      render: (row: Record<string, unknown>) => (
        <span className="font-medium" style={{ color: "var(--accent)" }}>
          {row.recipe_code as string}
        </span>
      ),
    },
    { key: "fp_code", label: "FP Code", sortable: true },
    { key: "product_name", label: "Product Name", sortable: true },
    {
      key: "is_active",
      label: "Status",
      render: (row: Record<string, unknown>) => (
        <Badge variant={row.is_active ? "success" : "error"}>
          {row.is_active ? "Active" : "Inactive"}
        </Badge>
      ),
    },
    {
      key: "items",
      label: "Items",
      render: (row: Record<string, unknown>) => {
        const items = row.items as RecipeItem[] | undefined;
        return items?.length || 0;
      },
    },
  ];

  return (
    <div>
      <PageHeader
        title="Recipes"
        subtitle="Production recipes with raw material formulations and cost overheads."
        breadcrumbs={[
          { label: "Production", href: "/production" },
          { label: "Recipes" },
        ]}
      />

      <DataTable
        columns={columns}
        data={recipes}
        loading={loading}
        emptyMessage="No recipes found"
        emptyIcon={Beaker}
        onRowClick={(row) => router.push(`/production/recipes/${row.id}`)}
      />
    </div>
  );
}
