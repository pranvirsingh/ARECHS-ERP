"""
Factory automation handlers.

Each handler implements one automation from the factory automation analysis.
Handlers are registered via @register_handler and only execute when their
corresponding AutomationRule is enabled for the company.

To enable: UPDATE automation_rule SET is_enabled = true WHERE rule_key = '...'
"""
import logging
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.services.event_bus import register_handler
from app.core.models.automation import AutomationRule

logger = logging.getLogger("automation.handlers")


# =============================================================================
# QUICK WINS (1-2 days each)
# =============================================================================

@register_handler("procurement", "auto_submit_indent")
async def handle_auto_submit_indent(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-submit indent on save (skip draft state)."""
    # indent_id = payload["indent_id"]
    # from app.modules.procurement.services import ProcurementService
    # svc = ProcurementService(db)
    # await svc.submit_indent(uuid.UUID(indent_id), uuid.UUID(payload["user_id"]))
    logger.info(f"[DRY RUN] Would auto-submit indent {payload.get('indent_id')}")
    return {"action": "auto_submit_indent", "dry_run": True}


@register_handler("all", "auto_route_approval_notification")
async def handle_auto_route_notification(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Send notification to next approver when item enters approval queue."""
    # from app.core.services.notification_service import create_notification
    # approver_id = payload.get("approver_id")
    # if approver_id:
    #     await create_notification(
    #         db, uuid.UUID(approver_id),
    #         title=f"Pending approval: {payload.get('entity_type')}",
    #         body=f"{payload.get('entity_type')} #{payload.get('entity_ref')} needs your approval",
    #         module=payload.get("module"),
    #         entity_type=payload.get("entity_type"),
    #         entity_id=payload.get("entity_id"),
    #     )
    logger.info(f"[DRY RUN] Would notify approver for {payload.get('entity_type')}")
    return {"action": "auto_route_notification", "dry_run": True}


@register_handler("quality", "auto_generate_coa")
async def handle_auto_generate_coa(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-generate COA PDF on QA approval."""
    # batch_test_id = payload["batch_test_id"]
    # from app.modules.quality.services import QualityService
    # svc = QualityService(db)
    # await svc.generate_coa(uuid.UUID(batch_test_id))
    logger.info(f"[DRY RUN] Would auto-generate COA for batch test {payload.get('batch_test_id')}")
    return {"action": "auto_generate_coa", "dry_run": True}


@register_handler("production", "auto_send_to_qc")
async def handle_auto_send_to_qc(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-send batch to QC when output is recorded."""
    # batch_id = payload["batch_id"]
    # from app.modules.production.services import ProductionService
    # svc = ProductionService(db)
    # await svc.send_to_qc(uuid.UUID(batch_id), uuid.UUID(payload["user_id"]))
    logger.info(f"[DRY RUN] Would auto-send batch {payload.get('batch_id')} to QC")
    return {"action": "auto_send_to_qc", "dry_run": True}


@register_handler("quality", "auto_forward_to_qa")
async def handle_auto_forward_to_qa(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-forward batch to QA queue on QC approval + send notification."""
    # from app.core.services.notification_service import create_notification
    # qa_manager_id = payload.get("qa_manager_id")  # need to resolve from role
    # await create_notification(db, qa_manager_id, ...)
    logger.info(f"[DRY RUN] Would forward batch test {payload.get('batch_test_id')} to QA")
    return {"action": "auto_forward_to_qa", "dry_run": True}


@register_handler("quality", "auto_check_pass_fail")
async def handle_auto_check_pass_fail(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-check test results against spec limits. NOTE: Already implemented in _check_compliance()."""
    logger.info("[ALREADY IMPLEMENTED] Pass/fail check runs automatically in submit_test_results()")
    return {"action": "auto_check_pass_fail", "already_implemented": True}


# =============================================================================
# MEDIUM EFFORT (3-5 days each)
# =============================================================================

@register_handler("procurement", "auto_create_po_from_indent")
async def handle_auto_create_po(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-create PO draft from approved indent with preferred vendor + last price."""
    # indent_id = payload["indent_id"]
    # from app.modules.procurement.services import ProcurementService
    # svc = ProcurementService(db)
    # Find preferred vendor for indent items
    # Look up last purchase rate
    # await svc.convert_indent_to_po(indent_id, vendor_id, items_with_prices)
    logger.info(f"[DRY RUN] Would auto-create PO from indent {payload.get('indent_id')}")
    return {"action": "auto_create_po_from_indent", "dry_run": True}


@register_handler("procurement", "auto_populate_grn_from_po")
async def handle_auto_populate_grn(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-populate GRN fields from PO data when creating GRN."""
    logger.info(f"[DRY RUN] Would auto-populate GRN from PO {payload.get('po_id')}")
    return {"action": "auto_populate_grn_from_po", "dry_run": True}


@register_handler("quality", "auto_create_qc_from_spec")
async def handle_auto_create_qc_inspection(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-create QC inspection template from product spec on GRN."""
    # grn_id = payload["grn_id"]
    # Look up product specs for GRN items
    # Create QualityInspection with pre-populated parameters
    logger.info(f"[DRY RUN] Would auto-create QC inspection from spec for GRN {payload.get('grn_id')}")
    return {"action": "auto_create_qc_from_spec", "dry_run": True}


@register_handler("operations", "auto_create_invoice_from_da")
async def handle_auto_create_invoice(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-create invoice from approved DA + prices."""
    # da_id = payload["da_id"]
    # from app.modules.operations.services import OperationsService
    # svc = OperationsService(db)
    # auto-generate invoice number, copy line items from DA
    logger.info(f"[DRY RUN] Would auto-create invoice from DA {payload.get('da_id')}")
    return {"action": "auto_create_invoice_from_da", "dry_run": True}


@register_handler("operations", "auto_create_gate_pass")
async def handle_auto_create_gate_pass(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-create gate pass from DA + vehicle info on dispatch."""
    # da_id = payload["da_id"]
    # vehicle_number = payload.get("vehicle_number")
    logger.info(f"[DRY RUN] Would auto-create gate pass for DA {payload.get('da_id')}")
    return {"action": "auto_create_gate_pass", "dry_run": True}


@register_handler("procurement", "auto_create_bill_3way_match")
async def handle_auto_create_bill(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-create bill from GRN + PO + vendor invoice (3-way match)."""
    logger.info(f"[DRY RUN] Would auto-create bill from 3-way match for GRN {payload.get('grn_id')}")
    return {"action": "auto_create_bill_3way_match", "dry_run": True}


@register_handler("quality", "auto_create_batch_test_from_production")
async def handle_auto_create_batch_test(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-create QC batch test record when production sends batch to QC."""
    # batch_id = payload["batch_id"]
    # batch_number = payload["batch_number"]
    # from app.modules.quality.services import QualityService
    # svc = QualityService(db)
    # Look up specification for the product
    # Create batch test with pre-populated parameters
    logger.info(f"[DRY RUN] Would auto-create batch test for batch {payload.get('batch_id')}")
    return {"action": "auto_create_batch_test", "dry_run": True}


@register_handler("quality", "auto_populate_test_params")
async def handle_auto_populate_test_params(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-populate test parameters from product specification."""
    logger.info(f"[DRY RUN] Would auto-populate test params for batch test {payload.get('batch_test_id')}")
    return {"action": "auto_populate_test_params", "dry_run": True}


@register_handler("inventory", "auto_update_inventory_on_qa")
async def handle_auto_update_inventory(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-update finished goods inventory on QA approval."""
    # batch_id = payload["batch_id"]
    # from app.modules.inventory import api as inv_api
    # Look up batch output qty, update stock item
    logger.info(f"[DRY RUN] Would auto-update FG inventory for batch {payload.get('batch_id')}")
    return {"action": "auto_update_inventory_on_qa", "dry_run": True}


@register_handler("operations", "auto_flag_ready_dispatch")
async def handle_auto_flag_dispatch(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-flag batch as 'ready for dispatch' when in stores + COA exists."""
    logger.info(f"[DRY RUN] Would auto-flag batch {payload.get('batch_id')} ready for dispatch")
    return {"action": "auto_flag_ready_dispatch", "dry_run": True}


@register_handler("production", "auto_notify_stores_on_requisition")
async def handle_auto_notify_stores(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-notify stores when requisition slip is created."""
    # from app.core.services.notification_service import create_notification
    # Find store keeper users for the org_node
    # Send notification to each
    logger.info(f"[DRY RUN] Would notify stores about requisition {payload.get('slip_id')}")
    return {"action": "auto_notify_stores", "dry_run": True}


@register_handler("samples", "auto_attach_coa_to_sample")
async def handle_auto_attach_coa(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-attach COA from batch to sample requisition."""
    logger.info(f"[DRY RUN] Would auto-attach COA to sample {payload.get('sample_id')}")
    return {"action": "auto_attach_coa_to_sample", "dry_run": True}


# =============================================================================
# LARGER EFFORT (1-2 weeks each)
# =============================================================================

@register_handler("procurement", "auto_email_po_pdf")
async def handle_auto_email_po(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-email PO PDF to vendor on approval."""
    # po_id = payload["po_id"]
    # Generate PDF, look up vendor email, send via email_service
    logger.info(f"[DRY RUN] Would auto-email PO PDF for PO {payload.get('po_id')}")
    return {"action": "auto_email_po_pdf", "dry_run": True}


@register_handler("production", "auto_create_tally_rm_voucher")
async def handle_auto_tally_rm_voucher(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-create Tally RM issue voucher from material issue."""
    # issue_id = payload["issue_id"]
    # Call tally-bridge API to create voucher
    logger.info(f"[DRY RUN] Would auto-create Tally RM voucher for issue {payload.get('issue_id')}")
    return {"action": "auto_create_tally_rm_voucher", "dry_run": True}


@register_handler("operations", "auto_create_tally_sales_voucher")
async def handle_auto_tally_sales_voucher(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-create Tally sales voucher from invoice."""
    logger.info(f"[DRY RUN] Would auto-create Tally sales voucher for invoice {payload.get('invoice_id')}")
    return {"action": "auto_create_tally_sales_voucher", "dry_run": True}


@register_handler("inventory", "auto_deduct_inventory_on_issue")
async def handle_auto_deduct_inventory(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-deduct inventory on material issue confirmation."""
    # issue_id = payload["issue_id"]
    # from app.modules.inventory import api as inv_api
    # For each item in the issue, call reserve_stock()
    logger.info(f"[DRY RUN] Would auto-deduct inventory for issue {payload.get('issue_id')}")
    return {"action": "auto_deduct_inventory_on_issue", "dry_run": True}


@register_handler("operations", "auto_populate_da_from_order")
async def handle_auto_populate_da(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-populate DA from sales order + available inventory."""
    logger.info(f"[DRY RUN] Would auto-populate DA from order {payload.get('order_id')}")
    return {"action": "auto_populate_da_from_order", "dry_run": True}


@register_handler("production", "auto_template_timecycle")
async def handle_auto_template_timecycle(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-template timecycle fields from last batch of same product."""
    # batch_id = payload["batch_id"]
    # product_name = payload.get("product_name")
    # Query last completed batch for same product, copy timecycle values
    logger.info(f"[DRY RUN] Would auto-template timecycle for batch {payload.get('batch_id')}")
    return {"action": "auto_template_timecycle", "dry_run": True}


@register_handler("procurement", "auto_create_payment_from_bill")
async def handle_auto_create_payment(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-create payment request from approved bill."""
    logger.info(f"[DRY RUN] Would auto-create payment from bill {payload.get('bill_id')}")
    return {"action": "auto_create_payment_from_bill", "dry_run": True}


@register_handler("production", "auto_generate_requisition_from_recipe")
async def handle_auto_generate_requisition(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-generate requisition slip from batch + recipe on batch creation."""
    # batch_id = payload["batch_id"]
    # recipe_id = payload.get("recipe_id")
    # from app.modules.production.services import ProductionService
    # svc = ProductionService(db)
    # await svc.create_requisition_slip(...)
    logger.info(f"[DRY RUN] Would auto-generate requisition for batch {payload.get('batch_id')}")
    return {"action": "auto_generate_requisition", "dry_run": True}


@register_handler("operations", "auto_create_transport_log")
async def handle_auto_create_transport_log(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-create transport log from dispatch + transporter."""
    logger.info(f"[DRY RUN] Would auto-create transport log for DA {payload.get('da_id')}")
    return {"action": "auto_create_transport_log", "dry_run": True}


@register_handler("operations", "auto_populate_transporter")
async def handle_auto_populate_transporter(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-populate transporter from contract on dispatch."""
    logger.info(f"[DRY RUN] Would auto-populate transporter for DA {payload.get('da_id')}")
    return {"action": "auto_populate_transporter", "dry_run": True}


@register_handler("samples", "auto_create_gate_pass_for_sample")
async def handle_auto_create_sample_gate_pass(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-create gate pass for sample dispatch."""
    logger.info(f"[DRY RUN] Would auto-create gate pass for sample {payload.get('sample_id')}")
    return {"action": "auto_create_sample_gate_pass", "dry_run": True}


@register_handler("samples", "auto_track_courier")
async def handle_auto_track_courier(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-track sample delivery via courier API."""
    logger.info(f"[DRY RUN] Would auto-track courier for sample {payload.get('sample_id')}")
    return {"action": "auto_track_courier", "dry_run": True}


@register_handler("sales", "auto_create_lead_from_sample_po")
async def handle_auto_create_lead(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-create sales lead from sample PO follow-up."""
    logger.info(f"[DRY RUN] Would auto-create lead from sample PO {payload.get('sample_id')}")
    return {"action": "auto_create_lead_from_sample_po", "dry_run": True}


@register_handler("production", "auto_generate_batch_number")
async def handle_auto_generate_batch_number(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-generate batch number from plan + recipe."""
    logger.info(f"[DRY RUN] Would auto-generate batch number for product {payload.get('product_name')}")
    return {"action": "auto_generate_batch_number", "dry_run": True}


@register_handler("production", "auto_calculate_rm_cost")
async def handle_auto_calculate_rm_cost(db: AsyncSession, payload: dict, rule: AutomationRule):
    """Auto-calculate RM cost from recipe + latest PO prices."""
    logger.info(f"[DRY RUN] Would auto-calculate RM cost for batch {payload.get('batch_id')}")
    return {"action": "auto_calculate_rm_cost", "dry_run": True}
