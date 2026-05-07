"""PDF renderer test."""
import pytest


def _weasyprint_runtime_ok() -> bool:
    """Return True only if WeasyPrint can both import AND render (system libs present)."""
    try:
        from weasyprint import HTML
        HTML(string="<p>x</p>").write_pdf()
        return True
    except Exception:
        return False


_WEASY_OK = _weasyprint_runtime_ok()
skip_if_no_weasy = pytest.mark.skipif(
    not _WEASY_OK,
    reason="WeasyPrint unavailable or system libs (pango/cairo/gobject) missing on this host",
)


@skip_if_no_weasy
def test_render_pdf_returns_bytes_starting_with_pdf_magic():
    from app.modules.tally_sync.pdf_renderer import render_sales_invoice_pdf
    from app.modules.tally_sync.schemas import (
        BridgeVoucherDetail,
        BridgeInventoryEntry,
        BridgeLedgerEntry,
    )

    detail = BridgeVoucherDetail(
        master_id="abc123", alter_id=1041, voucher_number="RM2627/0073",
        type="Sales", date="2026-04-15", party="Aarti Drugs Limited",
        reference="RM-090-2627", narration="Sample invoice",
        amount=100000.0, is_cancelled=False,
        inventory=[
            BridgeInventoryEntry(stock_item="Product A", quantity="10 KGS", rate=10000.0, amount=100000.0, godown="Main", batch=""),
        ],
        ledger_entries=[
            BridgeLedgerEntry(ledger="Sales Account", amount=100000.0, is_deemed_positive=True),
        ],
    )

    pdf = render_sales_invoice_pdf(detail, company_name="RISHABH METALS & CHEMICALS PVT. LTD.")

    assert isinstance(pdf, bytes)
    assert pdf.startswith(b"%PDF-")
    assert len(pdf) > 1000


@skip_if_no_weasy
def test_render_pdf_with_cancelled_banner():
    from app.modules.tally_sync.pdf_renderer import render_sales_invoice_pdf
    from app.modules.tally_sync.schemas import BridgeVoucherDetail

    detail = BridgeVoucherDetail(
        master_id="abc999", alter_id=2000, voucher_number="RM2627/0099",
        type="Sales", date="2026-04-15", party="X",
        reference="", narration="", amount=50.0, is_cancelled=True,
        inventory=[], ledger_entries=[],
    )
    pdf = render_sales_invoice_pdf(detail, company_name="RMCPL")
    assert pdf.startswith(b"%PDF-")
