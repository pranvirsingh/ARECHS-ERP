# backend/app/modules/production/services.py
import uuid
from datetime import date, time
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.services.event_bus import emit_event
from app.core.services.notification_service import create_notification
from app.modules.production.models import (
    Batch,
    BatchRawMaterial,
    BatchRawMaterialParam,
    BatchSampleTest,
    BatchTimeCycle,
    FinishedProductCode,
    MaterialIssue,
    MaterialIssueItem,
    MSBatchDetail,
    ProductionHistory,
    ProductSpec,
    ProductSpecDetail,
    Reactor,
    Recipe,
    RecipeItem,
    RequisitionSlip,
    RequisitionSlipItem,
    RMIssueVoucher,
    SOP,
    SOPRawMaterial,
)
from app.modules.production.schemas import (
    BatchCreateRequest,
    BatchRawMaterialCreate,
    BatchRMParamCreate,
    BatchSampleTestCreate,
    BatchUpdateRequest,
    FPCodeCreateRequest,
    FPCodeUpdateRequest,
    MaterialIssueCreate,
    MSBatchDetailCreate,
    ProductSpecCreateRequest,
    ProductSpecDetailCreate,
    ReactorCreateRequest,
    ReactorUpdateRequest,
    RecipeCreateRequest,
    RecipeItemCreate,
    RecordOutputRequest,
    RequisitionSlipCreate,
    SOPCreateRequest,
    SOPRawMaterialCreate,
    SOPUpdateRequest,
    TimecycleCreateRequest,
)


def _parse_time(s: str | None) -> time | None:
    if not s:
        return None
    try:
        parts = s.split(":")
        if len(parts) < 2:
            return None
        hour, minute = int(parts[0]), int(parts[1])
        if not (0 <= hour < 24 and 0 <= minute < 60):
            return None
        return time(hour, minute)
    except (ValueError, TypeError):
        return None


class ProductionService:

    def __init__(self, db: AsyncSession):
        self.db = db
        self._create_notification = create_notification

    # --- Reactor CRUD ---

    async def create_reactor(
        self, data: ReactorCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> Reactor:
        reactor = Reactor(
            org_node_id=org_node_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(reactor)
        await self.db.flush()
        return reactor

    async def get_reactor(self, reactor_id: uuid.UUID) -> Reactor | None:
        result = await self.db.execute(select(Reactor).where(Reactor.id == reactor_id))
        return result.scalar_one_or_none()

    async def list_reactors(
        self, org_node_ids: list[uuid.UUID], plant_type: str | None = None
    ) -> list[Reactor]:
        query = select(Reactor).where(Reactor.org_node_id.in_(org_node_ids))
        if plant_type:
            query = query.where(Reactor.plant_type == plant_type)
        result = await self.db.execute(query.order_by(Reactor.reactor_name))
        return list(result.scalars().all())

    async def update_reactor(
        self, reactor_id: uuid.UUID, data: ReactorUpdateRequest, user_id: uuid.UUID
    ) -> Reactor | None:
        reactor = await self.get_reactor(reactor_id)
        if not reactor:
            return None
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(reactor, key, value)
        reactor.updated_by = user_id
        await self.db.flush()
        return reactor

    # --- SOP CRUD ---

    async def create_sop(
        self, data: SOPCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> SOP:
        sop = SOP(
            org_node_id=org_node_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(sop)
        await self.db.flush()
        return sop

    async def get_sop(self, sop_id: uuid.UUID) -> SOP | None:
        result = await self.db.execute(
            select(SOP).where(SOP.id == sop_id).options(selectinload(SOP.raw_materials))
        )
        return result.scalar_one_or_none()

    async def list_sops(
        self, org_node_ids: list[uuid.UUID], reactor_id: uuid.UUID | None = None
    ) -> list[SOP]:
        query = select(SOP).where(SOP.org_node_id.in_(org_node_ids))
        if reactor_id:
            query = query.where(SOP.reactor_id == reactor_id)
        result = await self.db.execute(query.order_by(SOP.sop_name))
        return list(result.scalars().all())

    async def add_sop_raw_material(
        self, sop_id: uuid.UUID, data: SOPRawMaterialCreate,
        org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> SOPRawMaterial:
        rm = SOPRawMaterial(
            org_node_id=org_node_id,
            sop_id=sop_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(rm)
        await self.db.flush()
        return rm

    # --- Recipe CRUD + Cost Rollup ---

    async def create_recipe(
        self, data: RecipeCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> Recipe:
        recipe = Recipe(
            org_node_id=org_node_id,
            recipe_code=data.recipe_code,
            product_id=data.product_id,
            product_name=data.product_name,
            fp_code=data.fp_code,
            total_finished_good=data.total_finished_good,
            power_fuel=data.power_fuel,
            labor=data.labor,
            packing_cost=data.packing_cost,
            other_overhead=data.other_overhead,
            created_by=user_id,
        )
        self.db.add(recipe)
        await self.db.flush()

        for idx, item_data in enumerate(data.items, start=1):
            item = RecipeItem(
                org_node_id=org_node_id,
                recipe_id=recipe.id,
                item_order=idx,
                created_by=user_id,
                **item_data.model_dump(exclude_unset=True),
            )
            self.db.add(item)

        await self.db.flush()
        return recipe

    async def list_recipes(self, org_nodes: list[uuid.UUID]) -> list[Recipe]:
        result = await self.db.execute(
            select(Recipe)
            .where(Recipe.org_node_id.in_(org_nodes))
            .options(selectinload(Recipe.items))
            .order_by(Recipe.recipe_code)
        )
        return list(result.scalars().all())

    async def get_recipe(self, recipe_id: uuid.UUID, org_node_ids: list[uuid.UUID] | None = None) -> Recipe | None:
        query = select(Recipe).where(Recipe.id == recipe_id).options(selectinload(Recipe.items))
        if org_node_ids is not None:
            query = query.where(Recipe.org_node_id.in_(org_node_ids))
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def get_recipe_items(self, recipe_id: uuid.UUID) -> list[RecipeItem]:
        """Get recipe items. Also called from procurement.api for cost sheet calculation."""
        result = await self.db.execute(
            select(RecipeItem)
            .where(RecipeItem.recipe_id == recipe_id)
            .order_by(RecipeItem.item_order)
        )
        return list(result.scalars().all())

    async def get_recipe_items_for_product(self, product_id: str) -> list[RecipeItem]:
        """Get recipe items for a product by product_id. Called by Procurement for cost sheets."""
        result = await self.db.execute(
            select(Recipe).where(Recipe.product_id == product_id, Recipe.is_active == True)
        )
        recipe = result.scalar_one_or_none()
        if not recipe:
            return []
        return await self.get_recipe_items(recipe.id)

    # --- Batch Lifecycle ---

    async def create_batch(
        self, data: BatchCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> Batch:
        batch = Batch(
            org_node_id=org_node_id,
            status="planned",
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(batch)
        await self.db.flush()

        # Emit automation event: batch created
        await emit_event(self.db, "production", "batch.created", {
            "batch_id": str(batch.id),
            "org_node_id": str(org_node_id),
            "user_id": str(user_id),
            "batch_no": batch.batch_no,
            "product_name": batch.product_name,
            "recipe_id": str(batch.recipe_id) if batch.recipe_id else None,
        })

        return batch

    async def get_batch(self, batch_id: uuid.UUID) -> Batch | None:
        result = await self.db.execute(
            select(Batch)
            .where(Batch.id == batch_id)
            .options(
                selectinload(Batch.raw_material_usage),
                selectinload(Batch.timecycle),
            )
        )
        return result.scalar_one_or_none()

    async def list_batches(
        self,
        org_node_ids: list[uuid.UUID],
        status: str | None = None,
        reactor_id: uuid.UUID | None = None,
        page: int = 1,
        page_size: int = 25,
        created_by_in: list[uuid.UUID] | None = None,
    ) -> tuple[list[Batch], int]:
        query = select(Batch).where(Batch.org_node_id.in_(org_node_ids))
        if status:
            query = query.where(Batch.status == status)
        if reactor_id:
            query = query.where(Batch.reactor_id == reactor_id)
        if created_by_in is not None:
            query = query.where(Batch.created_by.in_(created_by_in))

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(Batch.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def update_batch(
        self, batch_id: uuid.UUID, data: BatchUpdateRequest, user_id: uuid.UUID
    ) -> Batch | None:
        batch = await self.get_batch(batch_id)
        if not batch or batch.status not in ("planned",):
            return None
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(batch, key, value)
        batch.updated_by = user_id
        await self.db.flush()
        return batch

    async def start_production(self, batch_id: uuid.UUID, user_id: uuid.UUID) -> Batch | None:
        batch = await self.get_batch(batch_id)
        if not batch or batch.status != "planned":
            return None
        batch.status = "in_progress"
        batch.updated_by = user_id
        await self.db.flush()

        # Emit automation event: batch started
        await emit_event(self.db, "production", "batch.started", {
            "batch_id": str(batch.id),
            "org_node_id": str(batch.org_node_id),
            "user_id": str(user_id),
            "product_name": batch.product_name,
        })

        return batch

    async def record_output(
        self, batch_id: uuid.UUID, data: RecordOutputRequest, user_id: uuid.UUID
    ) -> Batch | None:
        batch = await self.get_batch(batch_id)
        if not batch or batch.status != "in_progress":
            return None
        batch.actual_produced = data.actual_produced
        batch.production_date = data.production_date or date.today()
        batch.status = "produced"
        batch.updated_by = user_id

        # Calculate yield
        if batch.planned_qty and batch.planned_qty > 0:
            batch.yield_percent = (data.actual_produced / batch.planned_qty) * 100

        # Create production history with variance
        variance = (data.actual_produced - batch.planned_qty) if batch.planned_qty else None
        history = ProductionHistory(
            org_node_id=batch.org_node_id,
            batch_id=batch.id,
            production_date=batch.production_date,
            planned_qty=batch.planned_qty,
            actual_qty=data.actual_produced,
            variance=variance,
            created_by=user_id,
        )
        self.db.add(history)
        await self.db.flush()

        # Emit automation event: batch output recorded
        await emit_event(self.db, "production", "batch.output_recorded", {
            "batch_id": str(batch.id),
            "org_node_id": str(batch.org_node_id),
            "user_id": str(user_id),
            "actual_produced": str(data.actual_produced),
        })

        return batch

    async def send_to_qc(self, batch_id: uuid.UUID, user_id: uuid.UUID) -> Batch | None:
        batch = await self.get_batch(batch_id)
        if not batch or batch.status != "produced":
            return None
        batch.status = "sent_to_qc"
        batch.is_batch_created_in_qc = True
        batch.updated_by = user_id
        await self.db.flush()

        # Emit automation event: batch sent to QC
        await emit_event(self.db, "production", "batch.sent_to_qc", {
            "batch_id": str(batch.id),
            "org_node_id": str(batch.org_node_id),
            "user_id": str(user_id),
            "batch_no": batch.batch_no,
            "product_name": batch.product_name,
        })

        return batch

    # --- Batch Raw Material Usage ---

    async def add_raw_material_usage(
        self, batch_id: uuid.UUID, data: BatchRawMaterialCreate,
        org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> BatchRawMaterial:
        rm = BatchRawMaterial(
            org_node_id=org_node_id,
            batch_id=batch_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(rm)
        await self.db.flush()
        return rm

    # --- Timecycle Recording ---

    async def record_timecycle(
        self, batch_id: uuid.UUID, data: TimecycleCreateRequest,
        org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> BatchTimeCycle:
        tc = BatchTimeCycle(
            org_node_id=org_node_id,
            batch_id=batch_id,
            batch_date=data.batch_date,
            charging_start=_parse_time(data.charging_start),
            charging_end=_parse_time(data.charging_end),
            charging_duration=data.charging_duration,
            heating_start=_parse_time(data.heating_start),
            heating_end=_parse_time(data.heating_end),
            heating_duration=data.heating_duration,
            reflux_start=_parse_time(data.reflux_start),
            reflux_end=_parse_time(data.reflux_end),
            reflux_duration=data.reflux_duration,
            testing_start=_parse_time(data.testing_start),
            testing_end=_parse_time(data.testing_end),
            testing_duration=data.testing_duration,
            recovery_start=_parse_time(data.recovery_start),
            recovery_end=_parse_time(data.recovery_end),
            recovery_duration=data.recovery_duration,
            cooling_start=_parse_time(data.cooling_start),
            cooling_end=_parse_time(data.cooling_end),
            cooling_duration=data.cooling_duration,
            spac_start=_parse_time(data.spac_start),
            spac_end=_parse_time(data.spac_end),
            spac_duration=data.spac_duration,
            unloading_start=_parse_time(data.unloading_start),
            unloading_end=_parse_time(data.unloading_end),
            unloading_duration=data.unloading_duration,
            total_time=data.total_time,
            delay=data.delay,
            details=data.details,
            created_by=user_id,
        )
        self.db.add(tc)
        await self.db.flush()
        return tc

    # --- Requisition Slip ---

    async def create_requisition_from_recipe(
        self, batch_id: uuid.UUID, user_id: uuid.UUID
    ) -> list[BatchRawMaterial]:
        """Create material requisition from a batch's recipe.
        Source: Alpha ERP/Production/RequisitionSlipAdd.aspx.vb
        """
        batch = await self.get_batch(batch_id)
        if not batch or not batch.recipe_id:
            return []
        items = await self.get_recipe_items(batch.recipe_id)
        created = []
        for item in items:
            rm = BatchRawMaterial(
                org_node_id=batch.org_node_id,
                batch_id=batch.id,
                raw_material_name=item.raw_material_name or "",
                raw_material_id=item.raw_material_id,
                quantity=item.quantity,
                unit=item.unit,
                created_by=user_id,
            )
            self.db.add(rm)
            created.append(rm)
        await self.db.flush()
        return created

    # --- Finished Product Code CRUD ---

    async def create_fp_code(
        self, data: FPCodeCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> FinishedProductCode:
        fp = FinishedProductCode(
            org_node_id=org_node_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(fp)
        await self.db.flush()
        return fp

    async def list_fp_codes(self, org_node_ids: list[uuid.UUID]) -> list[FinishedProductCode]:
        query = (
            select(FinishedProductCode)
            .where(FinishedProductCode.org_node_id.in_(org_node_ids))
            .order_by(FinishedProductCode.fp_code)
        )
        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def update_fp_code(
        self, fp_id: uuid.UUID, data: FPCodeUpdateRequest, user_id: uuid.UUID
    ) -> FinishedProductCode | None:
        result = await self.db.execute(
            select(FinishedProductCode).where(FinishedProductCode.id == fp_id)
        )
        fp = result.scalar_one_or_none()
        if not fp:
            return None
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(fp, key, value)
        fp.updated_by = user_id
        await self.db.flush()
        return fp

    # --- Product Spec CRUD ---

    async def create_product_spec(
        self, data: ProductSpecCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> ProductSpec:
        spec = ProductSpec(
            org_node_id=org_node_id,
            fp_id=data.fp_id,
            factory_spec_param_id=data.factory_spec_param_id,
            marketing_spec_param_id=data.marketing_spec_param_id,
            shelf_life=data.shelf_life,
            created_by=user_id,
        )
        self.db.add(spec)
        await self.db.flush()

        for line_data in data.detail_lines:
            detail = ProductSpecDetail(
                org_node_id=org_node_id,
                spec_id=spec.id,
                created_by=user_id,
                **line_data.model_dump(exclude_unset=True),
            )
            self.db.add(detail)

        await self.db.flush()
        return spec

    async def get_product_spec(self, spec_id: uuid.UUID) -> ProductSpec | None:
        result = await self.db.execute(
            select(ProductSpec)
            .where(ProductSpec.id == spec_id)
            .options(selectinload(ProductSpec.detail_lines))
        )
        return result.scalar_one_or_none()

    async def list_product_specs(
        self, org_node_ids: list[uuid.UUID]
    ) -> list[ProductSpec]:
        query = (
            select(ProductSpec)
            .where(ProductSpec.org_node_id.in_(org_node_ids))
            .options(selectinload(ProductSpec.detail_lines))
            .order_by(ProductSpec.created_at.desc())
        )
        result = await self.db.execute(query)
        return list(result.scalars().all())

    # --- Batch Raw Material Params ---

    async def add_batch_rm_params(
        self, batch_id: uuid.UUID, params: list[BatchRMParamCreate],
        org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> list[BatchRawMaterialParam]:
        created = []
        for p in params:
            rm_param = BatchRawMaterialParam(
                org_node_id=org_node_id,
                batch_id=batch_id,
                created_by=user_id,
                **p.model_dump(exclude_unset=True),
            )
            self.db.add(rm_param)
            created.append(rm_param)
        await self.db.flush()
        return created

    async def list_batch_rm_params(self, batch_id: uuid.UUID) -> list[BatchRawMaterialParam]:
        result = await self.db.execute(
            select(BatchRawMaterialParam)
            .where(BatchRawMaterialParam.batch_id == batch_id)
            .order_by(BatchRawMaterialParam.created_at)
        )
        return list(result.scalars().all())

    # --- Batch Sample Tests ---

    async def add_batch_sample_test(
        self, batch_id: uuid.UUID, data: BatchSampleTestCreate,
        org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> BatchSampleTest:
        test = BatchSampleTest(
            org_node_id=org_node_id,
            batch_id=batch_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(test)
        await self.db.flush()
        return test

    async def list_batch_sample_tests(self, batch_id: uuid.UUID) -> list[BatchSampleTest]:
        result = await self.db.execute(
            select(BatchSampleTest)
            .where(BatchSampleTest.batch_id == batch_id)
            .order_by(BatchSampleTest.created_at)
        )
        return list(result.scalars().all())

    # --- MS Batch Detail ---

    async def create_ms_batch_detail(
        self, batch_id: uuid.UUID, data: MSBatchDetailCreate,
        org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> MSBatchDetail:
        detail = MSBatchDetail(
            org_node_id=org_node_id,
            batch_id=batch_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(detail)
        await self.db.flush()
        return detail

    async def get_ms_batch_detail(self, batch_id: uuid.UUID) -> MSBatchDetail | None:
        result = await self.db.execute(
            select(MSBatchDetail).where(MSBatchDetail.batch_id == batch_id)
        )
        return result.scalar_one_or_none()

    # --- Recipe Cost (with overhead fields) ---

    async def get_recipe_with_cost(self, recipe_id: uuid.UUID) -> Recipe | None:
        """Get recipe with cost overhead fields. Used by Procurement cost sheet."""
        result = await self.db.execute(
            select(Recipe)
            .where(Recipe.id == recipe_id)
            .options(selectinload(Recipe.items))
        )
        return result.scalar_one_or_none()

    # --- Requisition Slip CRUD ---

    async def _generate_slip_no(self, org_node_id: uuid.UUID) -> str:
        year = date.today().year
        count_q = select(func.count()).select_from(
            select(RequisitionSlip.id).where(
                RequisitionSlip.org_node_id == org_node_id,
                func.extract("year", RequisitionSlip.slip_date) == year,
            ).subquery()
        )
        count = (await self.db.execute(count_q)).scalar_one()
        return f"REQ-{year}-{count + 1:04d}"

    async def create_requisition_slip(
        self, data: RequisitionSlipCreate, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> RequisitionSlip:
        slip_no = await self._generate_slip_no(org_node_id)
        slip = RequisitionSlip(
            org_node_id=org_node_id,
            slip_no=slip_no,
            batch_id=data.batch_id,
            recipe_id=data.recipe_id,
            status="pending",
            remarks=data.remarks,
            created_by=user_id,
        )
        self.db.add(slip)
        await self.db.flush()

        for item_data in data.items:
            item = RequisitionSlipItem(
                org_node_id=org_node_id,
                slip_id=slip.id,
                raw_material_name=item_data.raw_material_name,
                raw_material_id=item_data.raw_material_id,
                required_qty=item_data.required_qty,
                unit=item_data.unit,
                created_by=user_id,
            )
            self.db.add(item)

        await self.db.flush()

        # Emit automation event: requisition slip created
        await emit_event(self.db, "production", "requisition_slip.created", {
            "slip_id": str(slip.id),
            "org_node_id": str(org_node_id),
            "user_id": str(user_id),
            "batch_id": str(data.batch_id) if data.batch_id else None,
        })

        # Re-fetch with items loaded
        result = await self.db.execute(
            select(RequisitionSlip)
            .where(RequisitionSlip.id == slip.id)
            .options(selectinload(RequisitionSlip.items))
        )
        return result.scalar_one()

    async def list_requisition_slips(
        self,
        org_node_ids: list[uuid.UUID],
        batch_id: uuid.UUID | None = None,
        status: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[RequisitionSlip], int]:
        query = select(RequisitionSlip).where(
            RequisitionSlip.org_node_id.in_(org_node_ids)
        )
        if batch_id:
            query = query.where(RequisitionSlip.batch_id == batch_id)
        if status:
            query = query.where(RequisitionSlip.status == status)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = (
            query.options(selectinload(RequisitionSlip.items))
            .order_by(RequisitionSlip.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def get_requisition_slip(self, slip_id: uuid.UUID) -> RequisitionSlip | None:
        result = await self.db.execute(
            select(RequisitionSlip)
            .where(RequisitionSlip.id == slip_id)
            .options(selectinload(RequisitionSlip.items))
        )
        return result.scalar_one_or_none()

    async def acknowledge_slip(
        self, slip_id: uuid.UUID, user_id: uuid.UUID
    ) -> RequisitionSlip | None:
        slip = await self.get_requisition_slip(slip_id)
        if not slip or slip.status != "pending":
            return None
        slip.status = "acknowledged"
        slip.acknowledged_by = user_id
        slip.acknowledged_at = func.now()
        slip.updated_by = user_id
        await self.db.flush()
        return slip

    # --- Material Issue CRUD ---

    async def _generate_issue_no(self, org_node_id: uuid.UUID) -> str:
        year = date.today().year
        count_q = select(func.count()).select_from(
            select(MaterialIssue.id).where(
                MaterialIssue.org_node_id == org_node_id,
                func.extract("year", MaterialIssue.issue_date) == year,
            ).subquery()
        )
        count = (await self.db.execute(count_q)).scalar_one()
        return f"MI-{year}-{count + 1:04d}"

    async def _generate_voucher_no(self, org_node_id: uuid.UUID) -> str:
        year = date.today().year
        count_q = select(func.count()).select_from(
            select(RMIssueVoucher.id).where(
                RMIssueVoucher.org_node_id == org_node_id,
                func.extract("year", RMIssueVoucher.voucher_date) == year,
            ).subquery()
        )
        count = (await self.db.execute(count_q)).scalar_one()
        return f"RMV-{year}-{count + 1:04d}"

    async def create_material_issue(
        self, data: MaterialIssueCreate, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> MaterialIssue:
        # Validate slip exists and is acknowledged
        slip = await self.get_requisition_slip(data.slip_id)
        if not slip:
            raise ValueError("Requisition slip not found")
        if slip.status not in ("acknowledged", "issued"):
            raise ValueError(
                f"Requisition slip must be acknowledged before issuing materials (current status: {slip.status})"
            )

        issue_no = await self._generate_issue_no(org_node_id)
        issue = MaterialIssue(
            org_node_id=org_node_id,
            issue_no=issue_no,
            slip_id=data.slip_id,
            batch_id=data.batch_id,
            godown_id=data.godown_id,
            remarks=data.remarks,
            status="draft",
            created_by=user_id,
        )
        self.db.add(issue)
        await self.db.flush()

        for item_data in data.items:
            item = MaterialIssueItem(
                org_node_id=org_node_id,
                issue_id=issue.id,
                raw_material_name=item_data.raw_material_name,
                raw_material_id=item_data.raw_material_id,
                issued_qty=item_data.issued_qty,
                unit=item_data.unit,
                ar_number=item_data.ar_number,
                created_by=user_id,
            )
            self.db.add(item)

        await self.db.flush()
        # Re-fetch with items loaded
        result = await self.db.execute(
            select(MaterialIssue)
            .where(MaterialIssue.id == issue.id)
            .options(selectinload(MaterialIssue.items))
        )
        return result.scalar_one()

    async def confirm_material_issue(
        self, issue_id: uuid.UUID, user_id: uuid.UUID
    ) -> MaterialIssue | None:
        result = await self.db.execute(
            select(MaterialIssue)
            .where(MaterialIssue.id == issue_id)
            .options(selectinload(MaterialIssue.items))
        )
        issue = result.scalar_one_or_none()
        if not issue or issue.status != "draft":
            return None

        issue.status = "confirmed"
        issue.issued_by = user_id
        issue.confirmed_at = func.now()
        issue.updated_by = user_id

        # Update the requisition slip status and issued_qty on slip items
        slip = await self.get_requisition_slip(issue.slip_id)
        if slip:
            slip.status = "issued"
            slip.updated_by = user_id
            # Update issued_qty on matching slip items
            for mi_item in issue.items:
                for slip_item in slip.items:
                    if slip_item.raw_material_id == mi_item.raw_material_id and \
                       slip_item.raw_material_name == mi_item.raw_material_name:
                        current = slip_item.issued_qty or Decimal("0")
                        slip_item.issued_qty = current + mi_item.issued_qty
                        break

        # Auto-create RM Issue Voucher
        voucher_no = await self._generate_voucher_no(issue.org_node_id)
        voucher = RMIssueVoucher(
            org_node_id=issue.org_node_id,
            voucher_no=voucher_no,
            material_issue_id=issue.id,
            voucher_type="Material Issue",
            created_by=user_id,
        )
        self.db.add(voucher)

        await self.db.flush()

        # Emit automation event: material issue confirmed
        await emit_event(self.db, "production", "material_issue.confirmed", {
            "issue_id": str(issue.id),
            "org_node_id": str(issue.org_node_id),
            "user_id": str(user_id),
            "batch_id": str(issue.batch_id) if issue.batch_id else None,
        })

        return issue

    async def list_material_issues(
        self,
        org_node_ids: list[uuid.UUID],
        batch_id: uuid.UUID | None = None,
        status: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[MaterialIssue], int]:
        query = select(MaterialIssue).where(
            MaterialIssue.org_node_id.in_(org_node_ids)
        )
        if batch_id:
            query = query.where(MaterialIssue.batch_id == batch_id)
        if status:
            query = query.where(MaterialIssue.status == status)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = (
            query.options(selectinload(MaterialIssue.items))
            .order_by(MaterialIssue.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        result = await self.db.execute(query)
        return list(result.scalars().all()), total
