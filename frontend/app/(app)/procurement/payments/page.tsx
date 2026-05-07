"use client";

import { useEffect, useState } from "react";
import { api, unwrapList } from "@/lib/api";
import { PageHeader } from "@/components/ui/page-header";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { DataTable } from "@/components/ui/data-table";
import { StatusTimeline } from "@/components/ui/status-timeline";
import { showToast } from "@/components/ui/toast";
import { CreditCard, Receipt } from "lucide-react";

interface BillApproval {
  id: string;
  po_number: string | null;
  vendor_name: string | null;
  invoice_number: string | null;
  bill_status: string;
  final_payable_amount: string | null;
}

interface PaymentApproval {
  id: string;
  bill_approval_id: string | null;
  po_number: string | null;
  bill_invoice_no: string | null;
  payment_status: string;
  payment_mode: string | null;
  cheque_no: string | null;
  approve_amount: string | null;
}

const STEPS = [
  { key: "bill", label: "Bill Approval" },
  { key: "payment", label: "Payment Approval" },
  { key: "md_cheque", label: "MD Cheque Sign" },
  { key: "handover", label: "Cheque Handover" },
  { key: "entry", label: "Entry Release" },
];

export default function PaymentChainPage() {
  const [activeTab, setActiveTab] = useState("bill");
  const [bills, setBills] = useState<BillApproval[]>([]);
  const [payments, setPayments] = useState<PaymentApproval[]>([]);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);

  useEffect(() => {
    async function load() {
      setLoading(true);
      try {
        const [billsRes, paymentsRes] = await Promise.all([
          api.get("/api/procurement/bill-approvals"),
          api.get("/api/procurement/payment-approvals").catch(() => ({ ok: false })),
        ]);
        if (billsRes.ok) setBills(unwrapList<BillApproval>(await billsRes.json()));
        if (paymentsRes.ok) setPayments(unwrapList<PaymentApproval>(await (paymentsRes as Response).json()));
      } catch {
        showToast("Failed to load payment data", "error");
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  const activeStepIndex = STEPS.findIndex((s) => s.key === activeTab);

  const timelineSteps = STEPS.map((step, idx) => ({
    label: step.label,
    status: (idx < activeStepIndex ? "completed" : idx === activeStepIndex ? "active" : "pending") as "completed" | "active" | "pending",
  }));

  async function advanceBill(billId: string) {
    setActionLoading(true);
    try {
      await api.put(`/api/procurement/bill-approvals/${billId}/status`, { bill_status: "approved" });
      showToast("Bill approved", "success");
      const resp = await api.get("/api/procurement/bill-approvals");
      if (resp.ok) setBills(unwrapList<BillApproval>(await resp.json()));
    } catch {
      showToast("Action failed", "error");
    } finally {
      setActionLoading(false);
    }
  }

  async function createPaymentApproval(bill: BillApproval) {
    setActionLoading(true);
    try {
      await api.post("/api/procurement/payment-approvals", {
        bill_approval_id: bill.id,
        po_number: bill.po_number,
        bill_invoice_no: bill.invoice_number,
        approve_amount: bill.final_payable_amount ? Number(bill.final_payable_amount) : null,
      });
      showToast("Payment approval created", "success");
      const resp = await api.get("/api/procurement/bill-approvals");
      if (resp.ok) setBills(unwrapList<BillApproval>(await resp.json()));
    } catch {
      showToast("Action failed", "error");
    } finally {
      setActionLoading(false);
    }
  }

  async function createMDCheque(bill: BillApproval) {
    setActionLoading(true);
    try {
      await api.post("/api/procurement/md-cheque-approvals", {
        bill_approval_id: bill.id,
        po_number: bill.po_number,
      });
      showToast("Submitted for MD sign", "success");
    } catch {
      showToast("Action failed", "error");
    } finally {
      setActionLoading(false);
    }
  }

  async function createChequeHandover(bill: BillApproval) {
    setActionLoading(true);
    try {
      await api.post("/api/procurement/cheque-handovers", {
        bill_approval_id: bill.id,
        po_number: bill.po_number,
        invoice_number: bill.invoice_number,
      });
      showToast("Handover recorded", "success");
    } catch {
      showToast("Action failed", "error");
    } finally {
      setActionLoading(false);
    }
  }

  async function createEntryRelease(bill: BillApproval) {
    setActionLoading(true);
    try {
      await api.post("/api/procurement/entry-releases", {
        bill_approval_id: bill.id,
        po_number: bill.po_number,
        invoice_number: bill.invoice_number,
      });
      showToast("Entry released", "success");
    } catch {
      showToast("Action failed", "error");
    } finally {
      setActionLoading(false);
    }
  }

  const approvedBills = bills.filter((b) => b.bill_status === "approved");
  const pendingBills = bills.filter((b) => b.bill_status === "pending");

  const tabConfig: Record<string, { data: BillApproval[]; label: string; action: (b: BillApproval) => void; description: string }> = {
    bill: { data: pendingBills, label: "Approve", action: (b) => advanceBill(b.id), description: "Approve vendor bills to move to payment stage." },
    payment: { data: approvedBills, label: "Create Payment Approval", action: createPaymentApproval, description: "Create payment approvals for approved bills." },
    md_cheque: { data: approvedBills, label: "Submit for MD Sign", action: createMDCheque, description: "Submit cheques for MD signature." },
    handover: { data: approvedBills, label: "Record Handover", action: createChequeHandover, description: "Record cheque handover to vendor." },
    entry: { data: approvedBills, label: "Release Entry", action: createEntryRelease, description: "Record bank entry release and close the payment cycle." },
  };

  const currentTab = tabConfig[activeTab];
  const stepInfo = STEPS.find((s) => s.key === activeTab)!;

  const mainColumns = [
    { key: "po_number", label: "PO No." },
    { key: "vendor_name", label: "Vendor" },
    ...(activeTab === "bill" ? [{ key: "invoice_number", label: "Invoice" }] : []),
    {
      key: "final_payable_amount",
      label: "Amount",
      render: (row: Record<string, unknown>) =>
        row.final_payable_amount ? `INR ${Number(row.final_payable_amount).toLocaleString()}` : "\u2014",
    },
    {
      key: "action",
      label: "Action",
      render: (row: Record<string, unknown>) => (
        <button
          onClick={(e) => {
            e.stopPropagation();
            currentTab.action(row as unknown as BillApproval);
          }}
          disabled={actionLoading}
          className="px-3 py-1 text-xs rounded font-medium transition-colors disabled:opacity-50"
          style={{ background: "var(--accent)", color: "#fff" }}
        >
          {currentTab.label}
        </button>
      ),
    },
  ];

  const paymentColumns = [
    { key: "po_number", label: "PO No." },
    { key: "bill_invoice_no", label: "Invoice" },
    { key: "payment_mode", label: "Mode" },
    { key: "cheque_no", label: "Cheque No." },
    {
      key: "approve_amount",
      label: "Amount",
      render: (row: Record<string, unknown>) =>
        row.approve_amount ? `INR ${Number(row.approve_amount).toLocaleString()}` : "\u2014",
    },
    {
      key: "payment_status",
      label: "Status",
      render: (row: Record<string, unknown>) => (
        <Badge variant={row.payment_status === "approved" ? "success" : row.payment_status === "pending" ? "warning" : "default"}>
          {row.payment_status as string}
        </Badge>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Payment Chain"
        subtitle="Track payments through the 5-step approval workflow."
        breadcrumbs={[
          { label: "Procurement", href: "/procurement" },
          { label: "Payment Chain" },
        ]}
      />

      {/* 5-Step Pipeline */}
      <Card>
        <CardContent className="p-5">
          <StatusTimeline steps={timelineSteps} />
          <div className="flex items-center justify-between mt-4">
            {STEPS.map((step) => (
              <button
                key={step.key}
                onClick={() => setActiveTab(step.key)}
                className="text-xs font-medium transition-colors"
                style={{
                  color: activeTab === step.key ? "var(--accent)" : "var(--text-muted)",
                }}
              >
                {step.label}
              </button>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* Current Step Content */}
      <div>
        <div className="mb-3">
          <h2 className="text-sm font-semibold" style={{ color: "var(--text-primary)" }}>
            Step {activeStepIndex + 1}: {stepInfo.label}
          </h2>
          <p className="text-xs mt-0.5" style={{ color: "var(--text-muted)" }}>
            {currentTab.description}
          </p>
        </div>
        <DataTable
          columns={mainColumns}
          data={currentTab.data}
          loading={loading}
          emptyMessage={activeTab === "bill" ? "No pending bills" : "No items at this stage"}
          emptyIcon={Receipt}
        />
      </div>

      {/* Payment Approvals List */}
      {payments.length > 0 && (
        <div>
          <h2 className="text-sm font-semibold mb-3" style={{ color: "var(--text-primary)" }}>Recent Payment Approvals</h2>
          <DataTable
            columns={paymentColumns}
            data={payments}
            emptyMessage="No payment approvals"
            emptyIcon={CreditCard}
          />
        </div>
      )}
    </div>
  );
}
