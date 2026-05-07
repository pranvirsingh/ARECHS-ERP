"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { DataTable, Column } from "@/components/ui/data-table";
import { Badge } from "@/components/ui/badge";
import { humanize } from "@/lib/utils";
import { FileText, Plus } from "lucide-react";
import Link from "next/link";

interface Voucher {
  id: string;
  voucher_number: string;
  voucher_type: string;
  narration: string;
  total_debit: number;
  total_credit: number;
  status: string;
  created_by: string;
  created_at: string;
}

const STATUS_VARIANT: Record<string, "success" | "warning" | "error" | "default"> = {
  draft: "default",
  posted: "success",
  cancelled: "error",
};

const TYPE_VARIANT: Record<string, "success" | "warning" | "error" | "default" | "info"> = {
  journal: "default",
  payment: "error",
  receipt: "success",
  contra: "info",
};

export default function VoucherListPage() {
  const router = useRouter();
  const [items, setItems] = useState<Voucher[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get("/api/finance/vouchers")
      .then(async (resp) => {
        if (resp.ok) setItems(unwrapList<Voucher>(await resp.json()));
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const formatCurrency = (val: number) =>
    new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(val);

  const columns: Column[] = [
    {
      key: "voucher_number",
      label: "Voucher #",
      sortable: true,
      render: (row: Voucher) => (
        <Link
          href={`/finance/vouchers/${row.id}`}
          className="font-medium hover:underline"
          style={{ color: "var(--accent)" }}
        >
          {row.voucher_number}
        </Link>
      ),
    },
    {
      key: "voucher_type",
      label: "Type",
      render: (row: Voucher) => (
        <Badge variant={TYPE_VARIANT[row.voucher_type] || "default"}>
          {humanize(row.voucher_type)}
        </Badge>
      ),
    },
    { key: "narration", label: "Narration", sortable: true, className: "max-w-64 truncate" },
    {
      key: "total_debit",
      label: "Debit",
      className: "text-right",
      render: (row: Voucher) => formatCurrency(row.total_debit),
    },
    {
      key: "total_credit",
      label: "Credit",
      className: "text-right",
      render: (row: Voucher) => formatCurrency(row.total_credit),
    },
    {
      key: "status",
      label: "Status",
      render: (row: Voucher) => (
        <Badge variant={STATUS_VARIANT[row.status] || "default"}>
          {humanize(row.status)}
        </Badge>
      ),
    },
    { key: "created_by", label: "Created By" },
    {
      key: "created_at",
      label: "Date",
      sortable: true,
      render: (row: Voucher) => new Date(row.created_at).toLocaleDateString(),
    },
  ];

  return (
    <div>
      <PageHeader
        title="Vouchers"
        breadcrumbs={[
          { label: "Finance", href: "/finance" },
          { label: "Vouchers" },
        ]}
        actions={
          <Link
            href="/finance/vouchers/new"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors duration-150"
            style={{ background: "var(--accent)", color: "#fff" }}
          >
            <Plus size={16} />
            New Voucher
          </Link>
        }
      />

      <DataTable
        columns={columns}
        data={items}
        loading={loading}
        emptyMessage="No vouchers found"
        emptyIcon={FileText}
        onRowClick={(row) => router.push(`/finance/vouchers/${row.id}`)}
      />
    </div>
  );
}
