import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.models.approval import ApprovalChainConfig
from app.core.services.approval_service import submit_for_approval, take_action
from app.core.services.event_bus import emit_event
from app.core.services.notification_service import create_notification
from app.modules.operations.models import (
    DADispatchDetail,
    DADocument,
    DAFactoryApproval,
    DALineItem,
    DispatchAdvice,
    DispatchSchedule,
    GatePass,
    OpsInvoice,
    TransportLog,
)
from app.modules.operations.schemas import (
    DACreateRequest,
    DALineItemCreate,
    DAUpdateRequest,
    FactoryApprovalRequest,
    GatePassCreateRequest,
    InvoiceCreateRequest,
    ScheduleCreateRequest,
    TransportBillSubmitRequest,
    TransportBillActionRequest,
    TransportLogCreateRequest,
)


class OperationsService:

    def __init__(self, db: AsyncSession):
        self.db = db
        self._create_notification = create_notification

    # --- DA Number Generation ---
    async def _generate_da_number(self, org_node_id: uuid.UUID) -> str:
        """Generate sequential DA number per org node per fiscal year.
        Legacy format: {CompanyPrefix}-{SEQ}-{FiscalYearCode}
        e.g. RM-054-2627, SJ-019-2627
        CompanyPrefix comes from the org node's code (e.g. RM for RMCPL, SJ for SCPL).
        FiscalYearCode is derived from the current fiscal year (Apr-Mar):
          April 2026 -> March 2027 = "2627"
        """
        today = date.today()
        # Determine fiscal year code (Indian fiscal year: Apr-Mar)
        if today.month >= 4:
            fy_start = today.year
        else:
            fy_start = today.year - 1
        fy_end = fy_start + 1
        fiscal_year_code = f"{fy_start % 100}{fy_end % 100}"  # e.g. "2627"

        # Get company prefix from org node
        from app.core.models.org import OrgNode
        org_result = await self.db.execute(
            select(OrgNode.code).where(OrgNode.id == org_node_id)
        )
        org_code = org_result.scalar_one_or_none() or "DA"
        prefix = org_code[:2].upper()  # e.g. "RM", "SJ", "RR"

        # Count existing DAs in this fiscal year for this org
        fy_start_date = date(fy_start, 4, 1)
        fy_end_date = date(fy_end, 3, 31)
        result = await self.db.execute(
            select(func.count(DispatchAdvice.id)).where(
                DispatchAdvice.org_node_id == org_node_id,
                DispatchAdvice.da_date >= fy_start_date,
                DispatchAdvice.da_date <= fy_end_date,
            )
        )
        seq = result.scalar_one() + 1
        return f"{prefix}-{seq:03d}-{fiscal_year_code}"

    # --- CRUD ---
    async def create_da(
        self, data: DACreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> DispatchAdvice:
        da_number = await self._generate_da_number(org_node_id)
        # Separate line_items from DA-level fields
        da_fields = data.model_dump(exclude_unset=True, exclude={"line_items"})
        da = DispatchAdvice(
            org_node_id=org_node_id,
            da_number=da_number,
            status="draft",
            created_by=user_id,
            **da_fields,
        )
        self.db.add(da)
        await self.db.flush()

        # Add line items
        for idx, item_data in enumerate(data.line_items, start=1):
            item = DALineItem(
                org_node_id=org_node_id,
                dispatch_advice_id=da.id,
                line_number=idx,
                created_by=user_id,
                **item_data.model_dump(exclude_unset=True),
            )
            self.db.add(item)

        await self.db.flush()

        # Recompute total from line items
        await self.db.refresh(da, attribute_names=["line_items"])
        da.recompute_total()
        await self.db.flush()
        return da

    async def get_da(self, da_id: uuid.UUID) -> DispatchAdvice | None:
        result = await self.db.execute(
            select(DispatchAdvice)
            .where(DispatchAdvice.id == da_id)
            .options(selectinload(DispatchAdvice.line_items))
        )
        return result.scalar_one_or_none()

    async def list_das(
        self,
        org_node_ids: list[uuid.UUID],
        status: str | None = None,
        page: int = 1,
        page_size: int = 25,
        created_by_in: list[uuid.UUID] | None = None,
    ) -> tuple[list[DispatchAdvice], int]:
        query = select(DispatchAdvice).where(
            DispatchAdvice.org_node_id.in_(org_node_ids)
        )
        if status:
            query = query.where(DispatchAdvice.status == status)
        if created_by_in is not None:
            query = query.where(DispatchAdvice.created_by.in_(created_by_in))

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(DispatchAdvice.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        query = query.options(selectinload(DispatchAdvice.line_items))
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def update_da(
        self, da_id: uuid.UUID, data: DAUpdateRequest, user_id: uuid.UUID
    ) -> DispatchAdvice | None:
        da = await self.get_da(da_id)
        if not da or da.status not in ("draft",):
            return None
        da_fields = data.model_dump(exclude_unset=True, exclude={"line_items"})
        for key, value in da_fields.items():
            setattr(da, key, value)
        da.updated_by = user_id

        # Replace line items if provided
        if data.line_items:
            # Remove old items
            for old_item in da.line_items:
                await self.db.delete(old_item)
            await self.db.flush()

            # Add new items
            for idx, item_data in enumerate(data.line_items, start=1):
                item = DALineItem(
                    org_node_id=da.org_node_id,
                    dispatch_advice_id=da.id,
                    line_number=idx,
                    created_by=user_id,
                    **item_data.model_dump(exclude_unset=True),
                )
                self.db.add(item)

            await self.db.flush()
            await self.db.refresh(da, attribute_names=["line_items"])
            da.recompute_total()

        await self.db.flush()
        return da

    # --- Workflow ---
    async def submit_for_approval(
        self, da_id: uuid.UUID, user_id: uuid.UUID
    ) -> DispatchAdvice | None:
        da = await self.get_da(da_id)
        if not da or da.status != "draft":
            return None
        da.status = "pending_approval"
        da.updated_by = user_id
        await submit_for_approval(
            self.db,
            company_id=da.org_node_id,
            entity_type="dispatch_advice",
            entity_id=da.id,
            submitted_by=user_id,
        )
        await self.db.flush()
        return da

    async def factory_approve(
        self,
        da_id: uuid.UUID,
        data: FactoryApprovalRequest,
        user_id: uuid.UUID,
    ) -> DispatchAdvice | None:
        da = await self.get_da(da_id)
        if not da or da.status != "pending_approval":
            return None
        approval = DAFactoryApproval(
            org_node_id=da.org_node_id,
            dispatch_advice_id=da.id,
            created_by=user_id,
            **data.model_dump(),
        )
        self.db.add(approval)
        da.factory_approved = True
        da.status = "factory_approved"
        da.updated_by = user_id
        await self._create_notification(
            self.db,
            user_id=da.created_by,
            title=f"DA {da.da_number} approved by factory",
            body=f"Estimated dispatch: {data.estimated_dispatch_date}",
            module="operations",
            entity_type="dispatch_advice",
            entity_id=da.id,
            channel="both",
        )
        await self.db.flush()
        return da

    async def record_dispatch(
        self,
        da_id: uuid.UUID,
        mode_of_dispatch: str | None,
        lr_copy: str | None,
        invoice_number: str | None,
        invoice_date: date | None,
        user_id: uuid.UUID,
        remarks: str | None = None,
        vehicle_number: str | None = None,
        transporter_name: str | None = None,
    ) -> DispatchAdvice | None:
        da = await self.get_da(da_id)
        if not da or da.status != "factory_approved":
            return None
        detail = DADispatchDetail(
            org_node_id=da.org_node_id,
            dispatch_advice_id=da.id,
            mode_of_dispatch=mode_of_dispatch,
            lr_copy=lr_copy,
            invoice_number=invoice_number,
            invoice_date=invoice_date,
            remarks=remarks,
            created_by=user_id,
        )
        self.db.add(detail)
        da.status = "dispatched"
        da.updated_by = user_id
        # vehicle_number and transporter_name are accepted from the frontend
        # but DADispatchDetail does not have these columns yet.
        # Store on the parent DA transport fields if provided.
        if vehicle_number:
            da.dispatch_through = vehicle_number
        if transporter_name:
            da.transport = transporter_name
        await self.db.flush()

        # Emit automation event: DA dispatched
        await emit_event(self.db, "operations", "da.dispatched", {
            "da_id": str(da.id),
            "org_node_id": str(da.org_node_id),
            "user_id": str(user_id),
            "da_number": da.da_number,
            "vehicle_number": vehicle_number,
            "transporter_name": transporter_name,
        })

        return da

    async def cancel_da(
        self, da_id: uuid.UUID, remark: str, user_id: uuid.UUID
    ) -> DispatchAdvice | None:
        da = await self.get_da(da_id)
        if not da or da.status in ("cancelled", "invoiced"):
            return None
        da.status = "cancelled"
        da.cancel_status = "cancelled"
        da.cancel_remark = remark
        da.cancel_date = datetime.now()
        da.updated_by = user_id
        await self.db.flush()
        return da

    # --- Invoice ---
    async def create_invoice(
        self, data: InvoiceCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> OpsInvoice:
        inv = OpsInvoice(
            org_node_id=org_node_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(inv)
        if data.dispatch_advice_id:
            da = await self.get_da(data.dispatch_advice_id)
            if da and da.status == "dispatched":
                da.status = "invoiced"
                da.updated_by = user_id
        await self.db.flush()

        # Emit automation event: invoice created
        await emit_event(self.db, "operations", "invoice.created", {
            "invoice_id": str(inv.id),
            "org_node_id": str(org_node_id),
            "user_id": str(user_id),
            "invoice_number": inv.invoice_number,
            "dispatch_advice_id": str(data.dispatch_advice_id) if data.dispatch_advice_id else None,
        })

        return inv

    # --- Schedule ---
    async def create_schedule(
        self, data: ScheduleCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> DispatchSchedule:
        sched = DispatchSchedule(
            org_node_id=org_node_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(sched)
        await self.db.flush()
        return sched

    # --- Transport ---
    async def create_transport_log(
        self, data: TransportLogCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> TransportLog:
        log = TransportLog(
            org_node_id=org_node_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(log)
        await self.db.flush()
        return log

    async def submit_transport_bill(
        self,
        transport_log_id: uuid.UUID,
        data: TransportBillSubmitRequest,
        user_id: uuid.UUID,
    ) -> TransportLog | None:
        """Submit a transport bill for approval through the 4-step billing workflow.
        Maps to Alpha ERP OutwardBillApproval.InsertOutwardBillApproval().
        Uses the Phase 0 approval engine with entity_type='transport_bill'.
        """
        result = await self.db.execute(
            select(TransportLog).where(TransportLog.id == transport_log_id)
        )
        log = result.scalar_one_or_none()
        if not log or log.bill_status != "no_bill":
            return None

        # Populate bill fields from request
        log.nature_of_bill_approval = data.nature_of_bill_approval
        log.lr_amount = data.lr_amount
        log.open_rate = data.open_rate
        log.contract_rate = data.contract_rate
        log.effective_rate_per_kg = data.effective_rate_per_kg
        log.approved_amount = data.approved_amount
        log.pod_attached = data.pod_attached
        log.doer_name = data.doer_name
        log.remarks = data.remarks if data.remarks else log.remarks
        log.bill_status = "pending_approval"
        log.updated_by = user_id

        # Submit to approval engine
        instance = await submit_for_approval(
            self.db,
            company_id=log.org_node_id,
            entity_type="transport_bill",
            entity_id=log.id,
            submitted_by=user_id,
        )
        if instance:
            log.approval_instance_id = instance.id

        await self.db.flush()
        return log

    async def approve_transport_bill(
        self,
        transport_log_id: uuid.UUID,
        data: TransportBillActionRequest,
        user_id: uuid.UUID,
    ) -> TransportLog | None:
        """Advance transport bill through billing stages.
        Each call to take_action moves to the next step in the chain:
          Step 1 approved -> bill_status = 'approved' (OutwardBillApproval done)
          Step 2 approved -> bill_status = 'approved' (OutwardChargesPaid done)
          Step 3 approved -> bill_status = 'payment_released' (OutwardReleasePayment done)
          Step 4 approved -> bill_status = 'cheque_handed_over' (OutwardChequeHandOver done)
        """
        result = await self.db.execute(
            select(TransportLog).where(TransportLog.id == transport_log_id)
        )
        log = result.scalar_one_or_none()
        if not log or not log.approval_instance_id:
            return None

        # Record optional payment fields
        if data.cheque_no:
            log.cheque_no = data.cheque_no
        if data.nature_of_payment:
            log.nature_of_payment = data.nature_of_payment
        if data.payment_mode:
            log.payment_mode = data.payment_mode
        log.updated_by = user_id

        # Advance approval engine
        instance = await take_action(
            self.db,
            instance_id=log.approval_instance_id,
            acted_by=user_id,
            action=data.action,
            remarks=data.remarks,
        )

        # Map approval engine status to bill_status
        if instance.status == "rejected":
            log.bill_status = "no_bill"  # Reset on rejection
        elif instance.status == "approved":
            log.bill_status = "cheque_handed_over"  # Final step complete
            log.handover_date = datetime.now()
        elif instance.status == "pending":
            # Still in progress, map step to status
            step = instance.current_step
            if step == 2:
                log.bill_status = "approved"
            elif step == 3:
                log.bill_status = "approved"
            elif step == 4:
                log.bill_status = "payment_released"

        await self.db.flush()
        return log

    # --- Gate Pass ---
    async def create_gate_pass(
        self, data: GatePassCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> GatePass:
        today = date.today()
        result = await self.db.execute(
            select(func.count(GatePass.id)).where(
                GatePass.org_node_id == org_node_id,
                func.extract("year", GatePass.created_at) == today.year,
            )
        )
        seq = result.scalar_one() + 1
        gp = GatePass(
            org_node_id=org_node_id,
            pass_number=f"GP-{today.strftime('%y')}-{seq:05d}",
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(gp)
        await self.db.flush()
        return gp

    # --- PDF Generation ---
    async def build_da_pdf_data(self, da_id: uuid.UUID) -> dict | None:
        """Build the data structure for DA PDF generation."""
        da = await self.get_da(da_id)
        if not da:
            return None
        return {
            "template": "dispatch_advice",
            "da_number": da.da_number,
            "da_date": da.da_date.isoformat(),
            "dispatch_to": {
                "name": da.dispatch_to_name,
                "address": da.dispatch_to_address,
                "city": da.dispatch_to_city,
                "country": da.dispatch_to_country,
                "pincode": da.dispatch_to_pincode,
            },
            "invoice_to": {
                "name": da.invoice_to_name,
                "address": da.invoice_to_address,
                "city": da.invoice_to_city,
                "country": da.invoice_to_country,
                "pincode": da.invoice_to_pincode,
            },
            "terms": {
                "payment": da.terms_of_payment,
                "delivery": da.terms_of_delivery,
                "buyers_reference": da.buyers_reference,
                "po_date": da.po_date.isoformat() if da.po_date else None,
            },
            "transport": {
                "dispatch_through": da.dispatch_through,
                "destination": da.destination,
                "lr_basis": da.lr_basis,
                "delivery_basis": da.delivery_basis,
            },
            "line_items": [
                {
                    "line_number": item.line_number,
                    "product_id": item.product_id,
                    "description": item.description_of_goods,
                    "packing": item.packing,
                    "quantity": str(item.quantity) if item.quantity else None,
                    "rate": str(item.rate) if item.rate else None,
                    "basic_value": str(item.basic_value) if item.basic_value else None,
                    "excise_duty": str(item.excise_duty) if item.excise_duty else None,
                    "sales_tax": str(item.sales_tax) if item.sales_tax else None,
                    "amount": str(item.amount_charged_to_customer) if item.amount_charged_to_customer else None,
                }
                for item in da.line_items
            ],
            "total_value": str(da.total_value) if da.total_value else "0",
            "remarks": da.remarks,
        }

    async def build_invoice_pdf_data(self, invoice_id: uuid.UUID, org_node_ids: list[uuid.UUID] | None = None) -> dict | None:
        """Build the data structure for Invoice PDF generation."""
        query = select(OpsInvoice).where(OpsInvoice.id == invoice_id)
        if org_node_ids is not None:
            query = query.where(OpsInvoice.org_node_id.in_(org_node_ids))
        result = await self.db.execute(query)
        inv = result.scalar_one_or_none()
        if not inv:
            return None

        da_data = None
        if inv.dispatch_advice_id:
            da = await self.get_da(inv.dispatch_advice_id)
            if da:
                da_data = {
                    "da_number": da.da_number,
                    "dispatch_to_name": da.dispatch_to_name,
                    "invoice_to_name": da.invoice_to_name,
                }

        return {
            "template": "invoice",
            "invoice_number": inv.invoice_number,
            "invoice_date": inv.invoice_date.isoformat(),
            "total_amount": str(inv.total_amount) if inv.total_amount else "0",
            "doer_name": inv.doer_name,
            "da": da_data,
        }
