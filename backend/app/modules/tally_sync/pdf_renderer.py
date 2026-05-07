"""Render a Tally voucher payload to a PDF invoice (ARECHS-side facsimile)."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.modules.tally_sync.schemas import BridgeVoucherDetail

_env = Environment(
    loader=FileSystemLoader(str(Path(__file__).parent / "templates")),
    autoescape=select_autoescape(["html"]),
)


_VOUCHER_KIND_LABELS = {
    "Sales": "Sales Invoice",
    "Purchase": "Purchase Invoice",
    "Receipt": "Receipt Voucher",
    "Payment": "Payment Voucher",
    "Journal": "Journal Voucher",
    "Contra": "Contra Voucher",
    "Debit Note": "Debit Note",
    "Credit Note": "Credit Note",
}


def render_voucher_pdf(
    detail: BridgeVoucherDetail,
    company_name: str,
    voucher_kind: str | None = None,
) -> bytes:
    """Return PDF bytes for any Tally voucher payload."""
    # Lazy import so the module is importable without weasyprint installed
    # (e.g., in unit-test environments without system libs)
    from weasyprint import HTML

    kind = voucher_kind or detail.type or "Voucher"
    label = _VOUCHER_KIND_LABELS.get(kind, f"{kind} Voucher")

    template = _env.get_template("sales_invoice.html")
    html = template.render(
        company_name=company_name,
        voucher_kind_label=label,
        voucher_number=detail.voucher_number,
        voucher_date=detail.date,
        party=detail.party,
        reference=detail.reference,
        narration=detail.narration,
        inventory=[i.model_dump() for i in detail.inventory],
        ledger_entries=[le.model_dump() for le in detail.ledger_entries],
        total_amount=detail.amount,
        is_cancelled=detail.is_cancelled,
        tally_master_id=detail.master_id,
        tally_alter_id=detail.alter_id,
        generated_at=datetime.utcnow().isoformat(timespec="seconds") + "Z",
    )
    return HTML(string=html).write_pdf()


# Backward-compatible alias used by the admin invoice/{master_id}/pdf endpoint.
def render_sales_invoice_pdf(
    detail: BridgeVoucherDetail,
    company_name: str,
) -> bytes:
    return render_voucher_pdf(detail, company_name, voucher_kind="Sales")
