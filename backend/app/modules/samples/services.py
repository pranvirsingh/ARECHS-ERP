# backend/app/modules/samples/services.py
"""
Sample Requisition module business logic.
Source: Alpha ERP SampleRequisition/ (22 ASPX pages, 10-step workflow)

Workflow:
  1. Sales creates requisition
  2. HOD approves (or rejects)
  3. QC approves sample spec
  4. QC prepares sample
  5. QC attaches COA
  6. Stores packs and labels
  7. Operations dispatches
  8. Sales confirms customer received
  9. Sales tracks PO follow-up
  10. Close
"""
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import select, func, extract
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.services.event_bus import emit_event
from app.modules.samples.models import SampleRequisition


# Step number -> (expected current_step, next status, next step)
_STEP_TRANSITIONS = {
    "hod_approve":      (2, "pending_qc_spec",  3),
    "qc_spec_approve":  (3, "pending_qc_prep",  4),
    "qc_prepare":       (4, "pending_coa",       5),
    "attach_coa":       (5, "pending_packing",   6),
    "stores_pack":      (6, "pending_dispatch",  7),
    "dispatch":         (7, "pending_receipt",    8),
    "confirm_receipt":  (8, "pending_po",         9),
    "record_po":        (9, "closed",            10),
}


class SampleRequisitionService:

    def __init__(self, db: AsyncSession):
        self.db = db

    # ------------------------------------------------------------------ #
    # Number generation: SR-{YYMM}-{SEQ}                                  #
    # ------------------------------------------------------------------ #

    async def _next_requisition_number(self, org_node_id: uuid.UUID) -> str:
        now = datetime.now(timezone.utc)
        prefix = f"SR-{now.strftime('%y%m')}-"
        query = (
            select(func.count())
            .select_from(SampleRequisition)
            .where(
                SampleRequisition.org_node_id == org_node_id,
                extract("year", SampleRequisition.created_at) == now.year,
                extract("month", SampleRequisition.created_at) == now.month,
            )
        )
        count = (await self.db.execute(query)).scalar_one()
        return f"{prefix}{count + 1:04d}"

    # ------------------------------------------------------------------ #
    # Step 1: Create requisition                                           #
    # ------------------------------------------------------------------ #

    async def create_requisition(
        self,
        data: dict,
        org_node_id: uuid.UUID,
        user_id: uuid.UUID,
        user_name: str | None = None,
    ) -> SampleRequisition:
        number = await self._next_requisition_number(org_node_id)
        req = SampleRequisition(
            org_node_id=org_node_id,
            requisition_number=number,
            requested_by=user_id,
            requested_by_name=user_name,
            current_step=2,
            status="pending_hod",
            created_by=user_id,
            **data,
        )
        self.db.add(req)
        await self.db.flush()
        return req

    # ------------------------------------------------------------------ #
    # Step 2: HOD approve / reject                                         #
    # ------------------------------------------------------------------ #

    async def hod_approve(
        self, requisition_id: uuid.UUID, data: dict, user_id: uuid.UUID
    ) -> SampleRequisition:
        req = await self._get_and_validate_step(requisition_id, 2)
        req.hod_approved = True
        req.hod_approved_by = user_id
        req.hod_approved_date = datetime.now(timezone.utc)
        req.hod_remarks = data.get("remarks")
        req.current_step = 3
        req.status = "pending_qc_spec"
        req.updated_by = user_id
        await self.db.flush()
        return req

    async def hod_reject(
        self, requisition_id: uuid.UUID, remarks: str | None, user_id: uuid.UUID
    ) -> SampleRequisition:
        req = await self._get_and_validate_step(requisition_id, 2)
        req.hod_approved = False
        req.hod_approved_by = user_id
        req.hod_approved_date = datetime.now(timezone.utc)
        req.hod_remarks = remarks
        req.status = "rejected"
        req.updated_by = user_id
        await self.db.flush()
        return req

    # ------------------------------------------------------------------ #
    # Step 3: QC approve spec                                              #
    # ------------------------------------------------------------------ #

    async def qc_approve_spec(
        self, requisition_id: uuid.UUID, data: dict, user_id: uuid.UUID
    ) -> SampleRequisition:
        req = await self._get_and_validate_step(requisition_id, 3)
        req.qc_spec_approved = True
        req.qc_spec_approved_by = user_id
        req.qc_spec_approved_date = datetime.now(timezone.utc)
        req.qc_grade = data.get("qc_grade")
        req.qc_batch_no = data.get("qc_batch_no")
        req.qc_spec_remarks = data.get("remarks")
        req.current_step = 4
        req.status = "pending_qc_prep"
        req.updated_by = user_id
        await self.db.flush()
        return req

    # ------------------------------------------------------------------ #
    # Step 4: QC prepare                                                   #
    # ------------------------------------------------------------------ #

    async def qc_prepare(
        self, requisition_id: uuid.UUID, data: dict, user_id: uuid.UUID
    ) -> SampleRequisition:
        req = await self._get_and_validate_step(requisition_id, 4)
        req.qc_prepared = True
        req.qc_prepared_by = user_id
        req.qc_prepared_date = datetime.now(timezone.utc)
        req.qc_preparation_remarks = data.get("preparation_remarks")
        req.current_step = 5
        req.status = "pending_coa"
        req.updated_by = user_id
        await self.db.flush()

        # Emit automation event: sample pending COA
        await emit_event(self.db, "samples", "sample.pending_coa", {
            "sample_id": str(req.id),
            "org_node_id": str(req.org_node_id),
            "user_id": str(user_id),
            "product_name": req.product_name,
        })

        return req

    # ------------------------------------------------------------------ #
    # Step 5: Attach COA                                                   #
    # ------------------------------------------------------------------ #

    async def attach_coa(
        self, requisition_id: uuid.UUID, data: dict, user_id: uuid.UUID
    ) -> SampleRequisition:
        req = await self._get_and_validate_step(requisition_id, 5)
        req.coa_attached = True
        req.coa_file_path = data.get("coa_file_path")
        req.coa_attached_by = user_id
        req.coa_attached_date = datetime.now(timezone.utc)
        req.current_step = 6
        req.status = "pending_packing"
        req.updated_by = user_id
        await self.db.flush()
        return req

    # ------------------------------------------------------------------ #
    # Step 6: Stores pack                                                  #
    # ------------------------------------------------------------------ #

    async def stores_pack(
        self, requisition_id: uuid.UUID, data: dict, user_id: uuid.UUID
    ) -> SampleRequisition:
        req = await self._get_and_validate_step(requisition_id, 6)
        req.stores_packed = True
        req.stores_packed_by = user_id
        req.stores_packed_date = datetime.now(timezone.utc)
        req.packing_details = data.get("packing_details")
        req.label_printed = data.get("label_printed", True)
        req.current_step = 7
        req.status = "pending_dispatch"
        req.updated_by = user_id
        await self.db.flush()

        # Emit automation event: sample ready for dispatch
        await emit_event(self.db, "samples", "sample.dispatching", {
            "sample_id": str(req.id),
            "org_node_id": str(req.org_node_id),
            "user_id": str(user_id),
        })

        return req

    # ------------------------------------------------------------------ #
    # Step 7: Dispatch                                                     #
    # ------------------------------------------------------------------ #

    async def dispatch(
        self, requisition_id: uuid.UUID, data: dict, user_id: uuid.UUID
    ) -> SampleRequisition:
        req = await self._get_and_validate_step(requisition_id, 7)
        req.dispatched = True
        req.dispatched_by = user_id
        req.dispatched_date = datetime.now(timezone.utc)
        req.courier_name = data.get("courier_name")
        req.tracking_number = data.get("tracking_number")
        req.dispatch_remarks = data.get("remarks")
        req.current_step = 8
        req.status = "pending_receipt"
        req.updated_by = user_id
        await self.db.flush()

        # Emit automation event: sample dispatched
        await emit_event(self.db, "samples", "sample.dispatched", {
            "sample_id": str(req.id),
            "org_node_id": str(req.org_node_id),
            "user_id": str(user_id),
            "tracking_number": data.get("tracking_number"),
        })

        return req

    # ------------------------------------------------------------------ #
    # Step 8: Confirm receipt                                              #
    # ------------------------------------------------------------------ #

    async def confirm_receipt(
        self, requisition_id: uuid.UUID, data: dict, user_id: uuid.UUID
    ) -> SampleRequisition:
        req = await self._get_and_validate_step(requisition_id, 8)
        req.customer_received = True
        req.customer_received_date = data.get("received_date")
        req.receipt_confirmed_by = user_id
        req.current_step = 9
        req.status = "pending_po"
        req.updated_by = user_id
        await self.db.flush()
        return req

    # ------------------------------------------------------------------ #
    # Step 9: Record PO                                                    #
    # ------------------------------------------------------------------ #

    async def record_po(
        self, requisition_id: uuid.UUID, data: dict, user_id: uuid.UUID
    ) -> SampleRequisition:
        req = await self._get_and_validate_step(requisition_id, 9)
        req.po_received = bool(data.get("po_number"))
        req.po_number = data.get("po_number")
        req.po_date = data.get("po_date")
        req.po_value = data.get("po_value")
        req.follow_up_remarks = data.get("remarks")
        req.current_step = 10
        req.status = "closed"
        req.updated_by = user_id
        await self.db.flush()

        # Emit automation event: sample PO recorded
        await emit_event(self.db, "samples", "sample.po_recorded", {
            "sample_id": str(req.id),
            "org_node_id": str(req.org_node_id),
            "user_id": str(user_id),
            "po_number": data.get("po_number"),
            "customer_name": req.customer_name,
        })

        return req

    # ------------------------------------------------------------------ #
    # Queries                                                              #
    # ------------------------------------------------------------------ #

    async def get_requisition(self, requisition_id: uuid.UUID, org_node_ids: list[uuid.UUID] | None = None) -> SampleRequisition | None:
        query = select(SampleRequisition).where(SampleRequisition.id == requisition_id)
        if org_node_ids is not None:
            query = query.where(SampleRequisition.org_node_id.in_(org_node_ids))
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def list_requisitions(
        self,
        org_node_ids: list[uuid.UUID],
        status: str | None = None,
        current_step: int | None = None,
        page: int = 1,
        page_size: int = 50,
        created_by_in: list[uuid.UUID] | None = None,
    ) -> tuple[list[SampleRequisition], int]:
        query = select(SampleRequisition).where(
            SampleRequisition.org_node_id.in_(org_node_ids)
        )
        if status:
            query = query.where(SampleRequisition.status == status)
        if current_step is not None:
            query = query.where(SampleRequisition.current_step == current_step)
        if created_by_in is not None:
            query = query.where(SampleRequisition.created_by.in_(created_by_in))

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(SampleRequisition.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def get_sample_status(self, requisition_id: uuid.UUID) -> str | None:
        result = await self.db.execute(
            select(SampleRequisition.status).where(
                SampleRequisition.id == requisition_id
            )
        )
        return result.scalar_one_or_none()

    async def get_pending_samples_for_step(
        self, step: int, org_node_ids: list[uuid.UUID]
    ) -> list[dict]:
        query = select(SampleRequisition).where(
            SampleRequisition.org_node_id.in_(org_node_ids),
            SampleRequisition.current_step == step,
        ).order_by(SampleRequisition.created_at.asc())
        result = await self.db.execute(query)
        rows = result.scalars().all()
        return [
            {
                "id": str(r.id),
                "requisition_number": r.requisition_number,
                "customer_name": r.customer_name,
                "product_name": r.product_name,
                "quantity": float(r.quantity) if r.quantity else None,
                "unit": r.unit,
                "status": r.status,
                "current_step": r.current_step,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]

    # ------------------------------------------------------------------ #
    # Internal helpers                                                     #
    # ------------------------------------------------------------------ #

    async def _get_and_validate_step(
        self, requisition_id: uuid.UUID, expected_step: int
    ) -> SampleRequisition:
        req = await self.get_requisition(requisition_id)
        if req is None:
            raise ValueError(f"Sample requisition {requisition_id} not found")
        if req.current_step != expected_step:
            raise ValueError(
                f"Requisition is at step {req.current_step}, expected step {expected_step}"
            )
        if req.status == "rejected":
            raise ValueError("Cannot advance a rejected requisition")
        return req
