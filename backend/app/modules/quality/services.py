# backend/app/modules/quality/services.py
"""
Quality module business logic.
Source references:
  - Batch approval: Alpha ERP/QA/ApproveBatches.aspx.vb (UpdateIsQAApproved, COA2 command)
  - Customer complaints: Alpha ERP/QA/CustomerComplaints.aspx.vb (RC-number gen, department routing)
  - Spec compliance: Alpha ERP/App_Code/DAL/QualityControl/FactorySpecification.vb (RANGE_FROM, RANGE_TO, RANGE_RULE)
"""
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.services.event_bus import emit_event
from app.modules.quality.models import (
    QcParameter, QcSpecification, QcSpecificationParameter,
    QcBatchTest, QcBatchTestResult, QcCoa, QcNonConformance, QcCapa,
    QcCustomerComplaint, QcPdsMsds, QcRdProject, QcRdProjectComment,
    QcVendorRating,
)


class QualityService:

    def __init__(self, db: AsyncSession):
        self.db = db

    # ------------------------------------------------------------------ #
    # Parameters                                                           #
    # ------------------------------------------------------------------ #

    async def create_parameter(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcParameter:
        param = QcParameter(
            org_node_id=org_node_id,
            created_by=user_id,
            **data,
        )
        self.db.add(param)
        await self.db.flush()
        return param

    async def list_parameters(
        self,
        org_node_ids: list[uuid.UUID],
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[QcParameter], int]:
        query = select(QcParameter).where(
            QcParameter.org_node_id.in_(org_node_ids),
            QcParameter.is_active.is_(True),
        )
        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(QcParameter.parameter_name)
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def get_parameter(self, parameter_id: uuid.UUID) -> QcParameter | None:
        result = await self.db.execute(
            select(QcParameter).where(QcParameter.id == parameter_id)
        )
        return result.scalar_one_or_none()

    # ------------------------------------------------------------------ #
    # Specifications                                                       #
    # ------------------------------------------------------------------ #

    async def create_specification(
        self, data: dict, parameters: list[dict],
        org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcSpecification:
        spec = QcSpecification(
            org_node_id=org_node_id,
            created_by=user_id,
            **data,
        )
        self.db.add(spec)
        await self.db.flush()

        for p_data in parameters:
            sp = QcSpecificationParameter(
                specification_id=spec.id,
                created_by=user_id,
                **p_data,
            )
            self.db.add(sp)
        await self.db.flush()
        return spec

    async def get_specification(self, spec_id: uuid.UUID) -> QcSpecification | None:
        result = await self.db.execute(
            select(QcSpecification)
            .where(QcSpecification.id == spec_id)
            .options(selectinload(QcSpecification.parameters))
        )
        return result.scalar_one_or_none()

    async def list_specifications(
        self,
        org_node_ids: list[uuid.UUID],
        spec_type: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[QcSpecification], int]:
        query = select(QcSpecification).where(
            QcSpecification.org_node_id.in_(org_node_ids),
            QcSpecification.is_active.is_(True),
        )
        if spec_type:
            query = query.where(QcSpecification.spec_type == spec_type)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(QcSpecification.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        query = query.options(selectinload(QcSpecification.parameters))
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    # ------------------------------------------------------------------ #
    # Batch Testing - Two-Level Approval (QC then QA)                      #
    # Source: Alpha ERP/QA/ApproveBatches.aspx.vb                          #
    # ------------------------------------------------------------------ #

    async def create_batch_test(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcBatchTest:
        batch_test = QcBatchTest(
            org_node_id=org_node_id,
            status="pending",
            created_by=user_id,
            **data,
        )
        self.db.add(batch_test)
        await self.db.flush()

        # Emit automation event: batch test created
        await emit_event(self.db, "quality", "batch_test.created", {
            "batch_test_id": str(batch_test.id),
            "org_node_id": str(org_node_id),
            "user_id": str(user_id),
            "batch_id": str(batch_test.batch_id) if batch_test.batch_id else None,
        })

        return batch_test

    async def get_batch_test(self, batch_test_id: uuid.UUID) -> QcBatchTest | None:
        result = await self.db.execute(
            select(QcBatchTest)
            .where(QcBatchTest.id == batch_test_id)
            .options(
                selectinload(QcBatchTest.test_results),
                selectinload(QcBatchTest.coa),
            )
        )
        return result.scalar_one_or_none()

    async def list_batch_tests(
        self,
        org_node_ids: list[uuid.UUID],
        status: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[QcBatchTest], int]:
        query = select(QcBatchTest).where(
            QcBatchTest.org_node_id.in_(org_node_ids)
        )
        if status:
            query = query.where(QcBatchTest.status == status)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(QcBatchTest.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        query = query.options(selectinload(QcBatchTest.test_results))
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def submit_test_results(
        self,
        batch_test_id: uuid.UUID,
        results: list[dict],
        org_node_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> QcBatchTest | None:
        """Submit test results and auto-check spec compliance.
        Source: Alpha ERP/App_Code/DAL/QualityControl/FactorySpecification.vb
        range_rule: between, min, max, exact, nmt (not more than), nlt (not less than)
        """
        batch_test = await self.get_batch_test(batch_test_id)
        if not batch_test:
            return None

        # Load specification parameters for compliance checking
        spec_params: dict[uuid.UUID, QcSpecificationParameter] = {}
        if batch_test.specification_id:
            spec = await self.get_specification(batch_test.specification_id)
            if spec:
                for sp in spec.parameters:
                    spec_params[sp.parameter_id] = sp

        for result_data in results:
            is_within_spec = self._check_compliance(
                result_data.get("numeric_value"),
                result_data.get("observed_value"),
                spec_params.get(result_data["parameter_id"]),
            )
            tr = QcBatchTestResult(
                org_node_id=org_node_id,
                batch_test_id=batch_test_id,
                is_within_spec=is_within_spec,
                created_by=user_id,
                **result_data,
            )
            self.db.add(tr)

        await self.db.flush()
        await self.db.refresh(batch_test, attribute_names=["test_results"])

        # Emit automation event: test results submitted
        await emit_event(self.db, "quality", "batch_test.results_submitted", {
            "batch_test_id": str(batch_test.id),
            "org_node_id": str(org_node_id),
            "user_id": str(user_id),
        })

        return batch_test

    def _check_compliance(
        self,
        numeric_value: Decimal | None,
        observed_value: str | None,
        spec_param: QcSpecificationParameter | None,
    ) -> bool | None:
        """Check if observed value is within specification range.
        Returns None if no spec to compare against.
        """
        if not spec_param:
            return None

        # Text comparison
        if spec_param.text_value and observed_value:
            return observed_value.strip().lower() == spec_param.text_value.strip().lower()

        if numeric_value is None:
            return None

        rule = (spec_param.range_rule or "").lower()
        try:
            range_from = Decimal(spec_param.range_from) if spec_param.range_from else None
            range_to = Decimal(spec_param.range_to) if spec_param.range_to else None
        except (InvalidOperation, TypeError):
            return None

        if rule == "between" and range_from is not None and range_to is not None:
            return range_from <= numeric_value <= range_to
        elif rule == "min" and range_from is not None:
            return numeric_value >= range_from
        elif rule in ("max", "nmt") and range_to is not None:
            return numeric_value <= range_to
        elif rule == "nlt" and range_from is not None:
            return numeric_value >= range_from
        elif rule == "exact" and range_from is not None:
            return numeric_value == range_from
        elif range_from is not None and range_to is not None:
            return range_from <= numeric_value <= range_to

        return None

    async def qc_approve_batch(
        self, batch_test_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcBatchTest | None:
        """QC manager approves batch. First level of two-level approval."""
        batch_test = await self.get_batch_test(batch_test_id)
        if not batch_test or batch_test.status != "pending":
            return None
        batch_test.status = "approved"
        batch_test.approved_by = user_id
        batch_test.approval_date = datetime.now(timezone.utc)
        batch_test.updated_by = user_id
        await self.db.flush()

        # Emit automation event: QC approved
        await emit_event(self.db, "quality", "batch_test.qc_approved", {
            "batch_test_id": str(batch_test.id),
            "org_node_id": str(batch_test.org_node_id),
            "user_id": str(user_id),
            "batch_id": str(batch_test.batch_id) if batch_test.batch_id else None,
        })

        return batch_test

    async def qc_reject_batch(
        self, batch_test_id: uuid.UUID, rejection_reason: str, user_id: uuid.UUID
    ) -> QcBatchTest | None:
        """QC manager rejects batch. Auto-creates a non-conformance report."""
        batch_test = await self.get_batch_test(batch_test_id)
        if not batch_test or batch_test.status != "pending":
            return None
        batch_test.status = "rejected"
        batch_test.rejection_reason = rejection_reason
        batch_test.approved_by = user_id
        batch_test.approval_date = datetime.now(timezone.utc)
        batch_test.updated_by = user_id
        await self.db.flush()

        # Auto-create NC report on rejection
        nc_number = await self._generate_nc_number(batch_test.org_node_id)
        nc = QcNonConformance(
            org_node_id=batch_test.org_node_id,
            nc_number=nc_number,
            batch_test_id=batch_test.id,
            nc_type="product",
            severity="major",
            description=f"Batch {batch_test.batch_number} rejected: {rejection_reason}",
            detected_by=user_id,
            detected_date=date.today(),
            status="open",
            created_by=user_id,
        )
        self.db.add(nc)
        await self.db.flush()
        return batch_test

    async def qa_approve_batch(
        self, batch_test_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcBatchTest | None:
        """QA manager gives final approval. Second level.
        Source: Alpha ERP/QA/ApproveBatches.aspx.vb - Case "Approve" -> UpdateIsQAApproved()
        For incoming RM tests, auto-generates an AR (Analytical Report) number.
        """
        batch_test = await self.get_batch_test(batch_test_id)
        if not batch_test or batch_test.status != "approved":
            return None
        batch_test.is_qa_approved = True
        batch_test.qa_approved_by = user_id
        batch_test.qa_approval_date = datetime.now(timezone.utc)
        batch_test.updated_by = user_id

        # Auto-generate AR number for incoming RM tests on QA approval
        if batch_test.test_type == "incoming_rm" and not batch_test.ar_number:
            batch_test.ar_number = await self._generate_ar_number()

        await self.db.flush()

        # Emit automation event: QA approved
        await emit_event(self.db, "quality", "batch_test.qa_approved", {
            "batch_test_id": str(batch_test.id),
            "org_node_id": str(batch_test.org_node_id),
            "user_id": str(user_id),
            "batch_id": str(batch_test.batch_id) if batch_test.batch_id else None,
        })

        return batch_test

    async def _generate_ar_number(self) -> str:
        """Generate AR-YYYY-NNNN format Analytical Report number.
        Sequence resets per calendar year.
        """
        now = datetime.now(timezone.utc)
        result = await self.db.execute(
            select(func.count(QcBatchTest.id)).where(
                QcBatchTest.test_type == "incoming_rm",
                QcBatchTest.ar_number.isnot(None),
                func.extract("year", QcBatchTest.created_at) == now.year,
            )
        )
        seq = result.scalar_one() + 1
        return f"AR-{now.year}-{seq:04d}"

    async def list_incoming_rm_tests(
        self,
        org_node_ids: list[uuid.UUID],
        grn_id: uuid.UUID | None = None,
        status: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[QcBatchTest], int]:
        """List batch tests filtered to incoming RM type."""
        query = select(QcBatchTest).where(
            QcBatchTest.org_node_id.in_(org_node_ids),
            QcBatchTest.test_type == "incoming_rm",
        )
        if grn_id:
            query = query.where(QcBatchTest.grn_id == grn_id)
        if status:
            query = query.where(QcBatchTest.status == status)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(QcBatchTest.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        query = query.options(selectinload(QcBatchTest.test_results))
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def get_batch_test_status(self, batch_id: uuid.UUID) -> dict | None:
        """Cross-module: get QC/QA status for a production batch."""
        result = await self.db.execute(
            select(QcBatchTest).where(QcBatchTest.batch_id == batch_id)
        )
        bt = result.scalar_one_or_none()
        if not bt:
            return None
        return {
            "batch_test_id": bt.id,
            "status": bt.status,
            "is_qa_approved": bt.is_qa_approved,
        }

    async def is_batch_fully_approved(self, batch_id: uuid.UUID, org_node_id: uuid.UUID | None = None) -> bool:
        """Cross-module: check if batch passed both QC and QA."""
        query = select(QcBatchTest).where(
            QcBatchTest.batch_id == batch_id,
            QcBatchTest.status == "approved",
            QcBatchTest.is_qa_approved.is_(True),
        )
        if org_node_id is not None:
            query = query.where(QcBatchTest.org_node_id == org_node_id)
        result = await self.db.execute(query)
        return result.scalar_one_or_none() is not None

    # ------------------------------------------------------------------ #
    # COA                                                                  #
    # ------------------------------------------------------------------ #

    async def generate_coa(
        self, batch_test_id: uuid.UUID, customer_name: str | None,
        org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcCoa | None:
        """Generate COA record. Batch must be QA-approved."""
        batch_test = await self.get_batch_test(batch_test_id)
        if not batch_test or not batch_test.is_qa_approved:
            return None

        coa_number = await self._generate_coa_number(org_node_id)
        coa = QcCoa(
            org_node_id=org_node_id,
            batch_test_id=batch_test_id,
            coa_number=coa_number,
            generation_date=date.today(),
            customer_name=customer_name,
            created_by=user_id,
        )
        self.db.add(coa)
        await self.db.flush()

        # Generate PDF and store path
        from app.modules.quality.coa_service import generate_coa_pdf
        pdf_path = await generate_coa_pdf(self.db, coa, batch_test)
        coa.pdf_path = pdf_path
        await self.db.flush()
        return coa

    async def get_coa(self, batch_id: uuid.UUID) -> dict | None:
        """Cross-module: get COA for a batch."""
        result = await self.db.execute(
            select(QcCoa)
            .join(QcBatchTest, QcCoa.batch_test_id == QcBatchTest.id)
            .where(QcBatchTest.batch_id == batch_id)
        )
        coa = result.scalar_one_or_none()
        if not coa:
            return None
        return {"coa_id": coa.id, "coa_number": coa.coa_number, "pdf_path": coa.pdf_path}

    async def get_coa_by_id(self, coa_id: uuid.UUID) -> QcCoa | None:
        result = await self.db.execute(
            select(QcCoa).where(QcCoa.id == coa_id)
        )
        return result.scalar_one_or_none()

    async def list_coas(
        self,
        org_node_ids: list[uuid.UUID],
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[QcCoa], int]:
        query = select(QcCoa).where(QcCoa.org_node_id.in_(org_node_ids))
        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(QcCoa.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    # ------------------------------------------------------------------ #
    # Non-Conformance                                                      #
    # ------------------------------------------------------------------ #

    async def _generate_nc_number(self, org_node_id: uuid.UUID) -> str:
        today = date.today()
        result = await self.db.execute(
            select(func.count(QcNonConformance.id)).where(
                QcNonConformance.org_node_id == org_node_id,
                func.extract("year", QcNonConformance.created_at) == today.year,
            )
        )
        seq = result.scalar_one() + 1
        return f"NC-{today.strftime('%y')}-{seq:04d}"

    async def create_non_conformance(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcNonConformance:
        nc_number = await self._generate_nc_number(org_node_id)
        nc = QcNonConformance(
            org_node_id=org_node_id,
            nc_number=nc_number,
            detected_by=user_id,
            status="open",
            created_by=user_id,
            **data,
        )
        self.db.add(nc)
        await self.db.flush()
        return nc

    async def get_non_conformance(self, nc_id: uuid.UUID) -> QcNonConformance | None:
        result = await self.db.execute(
            select(QcNonConformance)
            .where(QcNonConformance.id == nc_id)
            .options(selectinload(QcNonConformance.capas))
        )
        return result.scalar_one_or_none()

    async def list_non_conformances(
        self,
        org_node_ids: list[uuid.UUID],
        batch_test_id: uuid.UUID | None = None,
        status: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[QcNonConformance], int]:
        query = select(QcNonConformance).where(
            QcNonConformance.org_node_id.in_(org_node_ids)
        )
        if batch_test_id:
            query = query.where(QcNonConformance.batch_test_id == batch_test_id)
        if status:
            query = query.where(QcNonConformance.status == status)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(QcNonConformance.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def update_non_conformance(
        self, nc_id: uuid.UUID, data: dict, user_id: uuid.UUID
    ) -> QcNonConformance | None:
        nc = await self.get_non_conformance(nc_id)
        if not nc:
            return None
        for key, value in data.items():
            if value is not None:
                setattr(nc, key, value)
        nc.updated_by = user_id
        if data.get("status") == "closed":
            nc.closed_by = user_id
            nc.closed_date = date.today()
        await self.db.flush()
        return nc

    # ------------------------------------------------------------------ #
    # CAPA                                                                 #
    # ------------------------------------------------------------------ #

    async def _generate_capa_number(self, org_node_id: uuid.UUID) -> str:
        today = date.today()
        result = await self.db.execute(
            select(func.count(QcCapa.id)).where(
                QcCapa.org_node_id == org_node_id,
                func.extract("year", QcCapa.created_at) == today.year,
            )
        )
        seq = result.scalar_one() + 1
        return f"CAPA-{today.strftime('%y')}-{seq:04d}"

    async def create_capa(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcCapa:
        capa_number = await self._generate_capa_number(org_node_id)
        capa = QcCapa(
            org_node_id=org_node_id,
            capa_number=capa_number,
            status="open",
            created_by=user_id,
            **data,
        )
        self.db.add(capa)
        await self.db.flush()
        return capa

    async def list_capas(
        self,
        org_node_ids: list[uuid.UUID],
        nc_id: uuid.UUID | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[QcCapa], int]:
        query = select(QcCapa).where(QcCapa.org_node_id.in_(org_node_ids))
        if nc_id:
            query = query.where(QcCapa.nc_id == nc_id)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(QcCapa.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def update_capa(
        self, capa_id: uuid.UUID, data: dict, user_id: uuid.UUID
    ) -> QcCapa | None:
        result = await self.db.execute(
            select(QcCapa).where(QcCapa.id == capa_id)
        )
        capa = result.scalar_one_or_none()
        if not capa:
            return None
        for key, value in data.items():
            if value is not None:
                setattr(capa, key, value)
        capa.updated_by = user_id
        await self.db.flush()
        return capa

    # ------------------------------------------------------------------ #
    # Customer Complaints                                                  #
    # Source: Alpha ERP/QA/CustomerComplaints.aspx.vb                      #
    # ------------------------------------------------------------------ #

    async def _generate_complaint_number(self, org_node_id: uuid.UUID) -> str:
        """Generate RC-prefixed complaint number matching Alpha ERP pattern.
        Source: CustomerComplaints.aspx.vb line 19:
          "RC" & (CustomerComplaint2.GetMaxCustomercomplaintID() + 1).PadLeft(3, "0")
        """
        result = await self.db.execute(
            select(func.count(QcCustomerComplaint.id)).where(
                QcCustomerComplaint.org_node_id == org_node_id
            )
        )
        seq = result.scalar_one() + 1
        return f"RC{seq:03d}"

    async def create_complaint(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcCustomerComplaint:
        complaint_number = await self._generate_complaint_number(org_node_id)
        complaint = QcCustomerComplaint(
            org_node_id=org_node_id,
            complaint_number=complaint_number,
            is_closed=False,
            created_by=user_id,
            **data,
        )
        self.db.add(complaint)
        await self.db.flush()
        return complaint

    async def get_complaint(self, complaint_id: uuid.UUID) -> QcCustomerComplaint | None:
        result = await self.db.execute(
            select(QcCustomerComplaint)
            .where(QcCustomerComplaint.id == complaint_id)
            .options(selectinload(QcCustomerComplaint.capas))
        )
        return result.scalar_one_or_none()

    async def list_complaints(
        self,
        org_node_ids: list[uuid.UUID],
        is_closed: bool | None = None,
        page: int = 1,
        page_size: int = 25,
        created_by_in: list[uuid.UUID] | None = None,
    ) -> tuple[list[QcCustomerComplaint], int]:
        query = select(QcCustomerComplaint).where(
            QcCustomerComplaint.org_node_id.in_(org_node_ids)
        )
        if is_closed is not None:
            query = query.where(QcCustomerComplaint.is_closed == is_closed)
        if created_by_in is not None:
            query = query.where(QcCustomerComplaint.created_by.in_(created_by_in))

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(QcCustomerComplaint.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def update_complaint(
        self, complaint_id: uuid.UUID, data: dict, user_id: uuid.UUID
    ) -> QcCustomerComplaint | None:
        complaint = await self.get_complaint(complaint_id)
        if not complaint:
            return None
        for key, value in data.items():
            if value is not None:
                setattr(complaint, key, value)
        complaint.updated_by = user_id
        await self.db.flush()
        return complaint

    async def close_complaint(
        self, complaint_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcCustomerComplaint | None:
        complaint = await self.get_complaint(complaint_id)
        if not complaint or complaint.is_closed:
            return None
        complaint.is_closed = True
        complaint.closed_by = user_id
        complaint.closed_date = date.today()
        complaint.updated_by = user_id
        await self.db.flush()
        return complaint

    # ------------------------------------------------------------------ #
    # PDS/MSDS                                                             #
    # ------------------------------------------------------------------ #

    async def create_pds_msds(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcPdsMsds:
        doc = QcPdsMsds(
            org_node_id=org_node_id,
            created_by=user_id,
            **data,
        )
        self.db.add(doc)
        await self.db.flush()
        return doc

    async def list_pds_msds(
        self,
        org_node_ids: list[uuid.UUID],
        doc_type: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[QcPdsMsds], int]:
        query = select(QcPdsMsds).where(
            QcPdsMsds.org_node_id.in_(org_node_ids),
            QcPdsMsds.is_current.is_(True),
        )
        if doc_type:
            query = query.where(QcPdsMsds.doc_type == doc_type)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(QcPdsMsds.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    # ------------------------------------------------------------------ #
    # R&D Projects                                                         #
    # ------------------------------------------------------------------ #

    async def create_rd_project(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcRdProject:
        project = QcRdProject(
            org_node_id=org_node_id,
            status="active",
            created_by=user_id,
            **data,
        )
        self.db.add(project)
        await self.db.flush()
        return project

    async def get_rd_project(self, project_id: uuid.UUID) -> QcRdProject | None:
        result = await self.db.execute(
            select(QcRdProject)
            .where(QcRdProject.id == project_id)
            .options(selectinload(QcRdProject.comments))
        )
        return result.scalar_one_or_none()

    async def list_rd_projects(
        self,
        org_node_ids: list[uuid.UUID],
        status: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[QcRdProject], int]:
        query = select(QcRdProject).where(
            QcRdProject.org_node_id.in_(org_node_ids)
        )
        if status:
            query = query.where(QcRdProject.status == status)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(QcRdProject.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def update_rd_project(
        self, project_id: uuid.UUID, data: dict, user_id: uuid.UUID
    ) -> QcRdProject | None:
        project = await self.get_rd_project(project_id)
        if not project:
            return None
        for key, value in data.items():
            if value is not None:
                setattr(project, key, value)
        project.updated_by = user_id
        await self.db.flush()
        return project

    async def add_rd_comment(
        self, project_id: uuid.UUID, data: dict, user_id: uuid.UUID
    ) -> QcRdProjectComment | None:
        project = await self.get_rd_project(project_id)
        if not project:
            return None
        comment = QcRdProjectComment(
            project_id=project_id,
            created_by=user_id,
            **data,
        )
        self.db.add(comment)
        await self.db.flush()
        return comment

    async def close_rd_project(
        self, project_id: uuid.UUID, close_reason: str, user_id: uuid.UUID
    ) -> QcRdProject | None:
        project = await self.get_rd_project(project_id)
        if not project or project.status in ("completed", "cancelled"):
            return None
        project.status = "completed"
        project.close_reason = close_reason
        project.actual_completion_date = date.today()
        project.updated_by = user_id
        await self.db.flush()
        return project

    # ------------------------------------------------------------------ #
    # Vendor Ratings                                                       #
    # ------------------------------------------------------------------ #

    async def create_vendor_rating(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> QcVendorRating:
        rating = QcVendorRating(
            org_node_id=org_node_id,
            created_by=user_id,
            **data,
        )
        self.db.add(rating)
        await self.db.flush()
        return rating

    async def list_vendor_ratings(
        self,
        org_node_ids: list[uuid.UUID],
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[QcVendorRating], int]:
        query = select(QcVendorRating).where(
            QcVendorRating.org_node_id.in_(org_node_ids)
        )
        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(QcVendorRating.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    # ------------------------------------------------------------------ #
    # Dashboard                                                            #
    # ------------------------------------------------------------------ #

    async def get_dashboard_stats(self, org_node_ids: list[uuid.UUID]) -> dict:
        pending_batches = (await self.db.execute(
            select(func.count()).where(
                QcBatchTest.org_node_id.in_(org_node_ids),
                QcBatchTest.status == "pending",
            )
        )).scalar_one()

        open_ncs = (await self.db.execute(
            select(func.count()).where(
                QcNonConformance.org_node_id.in_(org_node_ids),
                QcNonConformance.status.in_(["open", "investigating"]),
            )
        )).scalar_one()

        open_complaints = (await self.db.execute(
            select(func.count()).where(
                QcCustomerComplaint.org_node_id.in_(org_node_ids),
                QcCustomerComplaint.is_closed.is_(False),
            )
        )).scalar_one()

        overdue_capas = (await self.db.execute(
            select(func.count()).where(
                QcCapa.org_node_id.in_(org_node_ids),
                QcCapa.status.in_(["open", "in_progress"]),
                QcCapa.due_date < date.today(),
            )
        )).scalar_one()

        return {
            "pending_batches": pending_batches,
            "open_non_conformances": open_ncs,
            "open_complaints": open_complaints,
            "overdue_capas": overdue_capas,
        }

    # ------------------------------------------------------------------ #
    # Number Generators                                                    #
    # ------------------------------------------------------------------ #

    async def _generate_coa_number(self, org_node_id: uuid.UUID) -> str:
        today = date.today()
        result = await self.db.execute(
            select(func.count(QcCoa.id)).where(
                QcCoa.org_node_id == org_node_id,
                func.extract("year", QcCoa.created_at) == today.year,
            )
        )
        seq = result.scalar_one() + 1
        return f"COA-{today.strftime('%y%m')}-{seq:04d}"
