# backend/app/modules/procurement/services.py
import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.services.approval_service import submit_for_approval, take_action
from app.core.services.event_bus import emit_event
from app.core.services.notification_service import create_notification
from app.modules.procurement.models import (
    BillApproval,
    ChequeHandover,
    CostSheet,
    EntryReleasePayment,
    FreightApproval,
    GoodsAcceptance,
    GoodsAcceptanceItem,
    GoodsReceiptNote,
    GRNItem,
    GRNItemLot,
    Indent,
    IndentItem,
    MDChequeApproval,
    PaymentApproval,
    POItem,
    ProcurementHelpTicket,
    PurchaseOrder,
    QualityInspection,
    QualityInspectionItem,
    RejectedMaterialReturn,
    RejectedReturnItem,
    SupplierFollowUp,
    Vendor,
    VendorRating,
)
from app.modules.procurement.schemas import (
    BillApprovalCreate,
    BillApprovalStatusUpdate,
    ChequeHandoverCreate,
    ConvertToPORequest,
    CostSheetCreateRequest,
    EntryReleaseCreate,
    FollowUpCreate,
    FreightApprovalCreate,
    GoodsAcceptanceCreate,
    GRNCreateRequest,
    HelpTicketCreate,
    HelpTicketResolveClose,
    IndentCreateRequest,
    IndentUpdateRequest,
    MDChequeCreate,
    PaymentApprovalCreate,
    PaymentApprovalStatusUpdate,
    POCreateRequest,
    POItemCreate,
    QCInspectionCreate,
    RejectedReturnCreate,
    VendorCreateRequest,
    VendorRatingRequest,
    VendorUpdateRequest,
)


class ProcurementService:

    def __init__(self, db: AsyncSession):
        self.db = db
        self._create_notification = create_notification

    # --- Indent Number Generation ---
    async def _generate_indent_no(self, org_node_id: uuid.UUID) -> str:
        today = date.today()
        prefix = f"IND-{today.strftime('%y%m')}"
        result = await self.db.execute(
            select(func.count(Indent.id)).where(
                Indent.org_node_id == org_node_id,
                func.extract("year", Indent.created_at) == today.year,
                func.extract("month", Indent.created_at) == today.month,
            )
        )
        seq = result.scalar_one() + 1
        return f"{prefix}-{seq:04d}"

    async def _generate_po_number(self, org_node_id: uuid.UUID) -> str:
        today = date.today()
        prefix = f"PO-{today.strftime('%y%m')}"
        result = await self.db.execute(
            select(func.count(PurchaseOrder.id)).where(
                PurchaseOrder.org_node_id == org_node_id,
                func.extract("year", PurchaseOrder.created_at) == today.year,
                func.extract("month", PurchaseOrder.created_at) == today.month,
            )
        )
        seq = result.scalar_one() + 1
        return f"{prefix}-{seq:04d}"

    async def _generate_grn_number(self, org_node_id: uuid.UUID) -> str:
        today = date.today()
        prefix = f"GRN-{today.strftime('%y%m')}"
        result = await self.db.execute(
            select(func.count(GoodsReceiptNote.id)).where(
                GoodsReceiptNote.org_node_id == org_node_id,
                func.extract("year", GoodsReceiptNote.created_at) == today.year,
            )
        )
        seq = result.scalar_one() + 1
        return f"{prefix}-{seq:04d}"

    async def _generate_ticket_no(self, org_node_id: uuid.UUID) -> str:
        today = date.today()
        prefix = f"TKT-{today.strftime('%y%m')}"
        result = await self.db.execute(
            select(func.count(ProcurementHelpTicket.id)).where(
                ProcurementHelpTicket.org_node_id == org_node_id,
                func.extract("year", ProcurementHelpTicket.created_at) == today.year,
                func.extract("month", ProcurementHelpTicket.created_at) == today.month,
            )
        )
        seq = result.scalar_one() + 1
        return f"{prefix}-{seq:04d}"

    # --- Indent CRUD + Workflow ---

    async def create_indent(
        self, data: IndentCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> Indent:
        indent_no = await self._generate_indent_no(org_node_id)
        items_data = data.items
        indent_fields = data.model_dump(exclude_unset=True, exclude={"items"})
        indent = Indent(
            org_node_id=org_node_id,
            indent_no=indent_no,
            status="draft",
            created_by=user_id,
            **indent_fields,
        )
        self.db.add(indent)
        await self.db.flush()

        for item_data in items_data:
            item = IndentItem(
                org_node_id=org_node_id,
                indent_id=indent.id,
                created_by=user_id,
                **item_data.model_dump(exclude_unset=True),
            )
            self.db.add(item)

        await self.db.flush()

        # Emit automation event: indent created
        await emit_event(self.db, "procurement", "indent.created", {
            "indent_id": str(indent.id),
            "org_node_id": str(org_node_id),
            "user_id": str(user_id),
        })

        # Eagerly load items for the response (avoids MissingGreenlet)
        result = await self.db.execute(
            select(Indent)
            .where(Indent.id == indent.id)
            .options(selectinload(Indent.items))
        )
        return result.scalar_one()

    async def get_indent(self, indent_id: uuid.UUID) -> Indent | None:
        result = await self.db.execute(
            select(Indent)
            .where(Indent.id == indent_id)
            .options(selectinload(Indent.items))
        )
        return result.scalar_one_or_none()

    async def list_indents(
        self, org_node_ids: list[uuid.UUID], status: str | None = None,
        page: int = 1, page_size: int = 25,
        created_by_in: list[uuid.UUID] | None = None,
    ) -> tuple[list[Indent], int]:
        query = select(Indent).where(Indent.org_node_id.in_(org_node_ids))
        if status:
            query = query.where(Indent.status == status)
        if created_by_in is not None:
            query = query.where(Indent.created_by.in_(created_by_in))
        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()
        query = (
            query.order_by(Indent.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .options(selectinload(Indent.items))
        )
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def submit_indent(self, indent_id: uuid.UUID, user_id: uuid.UUID) -> Indent | None:
        indent = await self.get_indent(indent_id)
        if not indent or indent.status != "draft":
            return None
        indent.status = "pending_approval"
        indent.updated_by = user_id
        await submit_for_approval(
            self.db, company_id=indent.org_node_id,
            entity_type="indent", entity_id=indent.id, submitted_by=user_id,
        )
        await self.db.flush()
        return indent

    async def approve_indent(self, indent_id: uuid.UUID, user_id: uuid.UUID) -> Indent | None:
        indent = await self.get_indent(indent_id)
        if not indent or indent.status != "pending_approval":
            return None
        indent.status = "approved"
        indent.updated_by = user_id
        await self.db.flush()

        # Emit automation event: indent approved
        await emit_event(self.db, "procurement", "indent.approved", {
            "indent_id": str(indent.id),
            "org_node_id": str(indent.org_node_id),
            "user_id": str(user_id),
        })

        return indent

    async def convert_indent_to_po(
        self, indent_id: uuid.UUID, data: ConvertToPORequest,
        org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> PurchaseOrder | None:
        indent = await self.get_indent(indent_id)
        if not indent or indent.status != "approved":
            return None

        po_number = await self._generate_po_number(org_node_id)
        total = sum(
            (item.quantity * (item.unit_price or Decimal("0")))
            for item in data.items
        )
        po = PurchaseOrder(
            org_node_id=org_node_id,
            indent_id=indent_id,
            vendor_id=data.vendor_id,
            po_number=po_number,
            total_amount=total,
            status="draft",
            created_by=user_id,
        )
        self.db.add(po)
        await self.db.flush()

        for item_data in data.items:
            item = POItem(
                org_node_id=org_node_id,
                purchase_order_id=po.id,
                item_description=item_data.item_description,
                quantity=item_data.quantity,
                unit_price=item_data.unit_price,
                total_price=(item_data.quantity * (item_data.unit_price or Decimal("0"))),
                expected_delivery=item_data.expected_delivery,
                remark=item_data.remark,
                created_by=user_id,
            )
            self.db.add(item)

        indent.status = "converted_to_po"
        indent.updated_by = user_id
        await self.db.flush()
        return po

    # --- PO Workflow ---

    async def get_po(self, po_id: uuid.UUID) -> PurchaseOrder | None:
        result = await self.db.execute(
            select(PurchaseOrder)
            .where(PurchaseOrder.id == po_id)
            .options(selectinload(PurchaseOrder.items))
        )
        return result.scalar_one_or_none()

    async def list_pos(
        self, org_node_ids: list[uuid.UUID], status: str | None = None,
        page: int = 1, page_size: int = 25,
        created_by_in: list[uuid.UUID] | None = None,
    ) -> tuple[list[PurchaseOrder], int]:
        query = select(PurchaseOrder).where(PurchaseOrder.org_node_id.in_(org_node_ids))
        if status:
            query = query.where(PurchaseOrder.status == status)
        if created_by_in is not None:
            query = query.where(PurchaseOrder.created_by.in_(created_by_in))
        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()
        query = query.order_by(PurchaseOrder.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        query = query.options(selectinload(PurchaseOrder.items))
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def submit_po(self, po_id: uuid.UUID, user_id: uuid.UUID) -> PurchaseOrder | None:
        po = await self.get_po(po_id)
        if not po or po.status != "draft":
            return None
        po.status = "pending_approval"
        po.updated_by = user_id
        await submit_for_approval(
            self.db, company_id=po.org_node_id,
            entity_type="purchase_order", entity_id=po.id, submitted_by=user_id,
        )
        await self.db.flush()
        return po

    async def approve_po(self, po_id: uuid.UUID, user_id: uuid.UUID) -> PurchaseOrder | None:
        po = await self.get_po(po_id)
        if not po or po.status != "pending_approval":
            return None
        po.status = "approved"
        po.updated_by = user_id
        await self.db.flush()

        # Emit automation event: PO approved
        await emit_event(self.db, "procurement", "po.approved", {
            "po_id": str(po.id),
            "org_node_id": str(po.org_node_id),
            "user_id": str(user_id),
        })

        return po

    # --- GRN (3-way matching) ---

    async def create_grn(
        self, data: GRNCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> GoodsReceiptNote:
        grn_number = await self._generate_grn_number(org_node_id)
        items_data = data.items
        grn_fields = data.model_dump(exclude_unset=True, exclude={"items"})
        grn = GoodsReceiptNote(
            org_node_id=org_node_id,
            grn_number=grn_number,
            created_by=user_id,
            **grn_fields,
        )
        self.db.add(grn)
        await self.db.flush()

        for grn_item_data in items_data:
            lots_data = grn_item_data.lots
            grn_item = GRNItem(
                org_node_id=org_node_id,
                grn_id=grn.id,
                created_by=user_id,
                **grn_item_data.model_dump(exclude_unset=True, exclude={"lots"}),
            )
            self.db.add(grn_item)
            await self.db.flush()

            for lot_data in lots_data:
                lot = GRNItemLot(
                    org_node_id=org_node_id,
                    grn_item_id=grn_item.id,
                    created_by=user_id,
                    **lot_data.model_dump(exclude_unset=True),
                )
                self.db.add(lot)

        # Update PO item received status
        if data.po_item_id:
            item_result = await self.db.execute(
                select(POItem).where(POItem.id == data.po_item_id)
            )
            po_item = item_result.scalar_one_or_none()
            if po_item:
                po_item.received_qty = (po_item.received_qty or Decimal("0")) + data.quantity
                if po_item.received_qty >= po_item.quantity:
                    po_item.is_received = True

        # Check if all PO items received -> update PO status
        po = await self.get_po(data.purchase_order_id)
        if po:
            all_received = all(item.is_received for item in po.items)
            any_received = any(
                (item.received_qty or Decimal("0")) > 0 for item in po.items
            )
            if all_received:
                po.status = "fully_received"
            elif any_received:
                po.status = "partially_received"
            po.updated_by = user_id

        await self.db.flush()

        # Emit automation event: GRN created
        await emit_event(self.db, "procurement", "grn.created", {
            "grn_id": str(grn.id),
            "org_node_id": str(org_node_id),
            "user_id": str(user_id),
            "po_id": str(data.purchase_order_id) if data.purchase_order_id else None,
        })

        return grn

    async def get_grn(self, grn_id: uuid.UUID) -> GoodsReceiptNote | None:
        result = await self.db.execute(
            select(GoodsReceiptNote)
            .where(GoodsReceiptNote.id == grn_id)
            .options(
                selectinload(GoodsReceiptNote.items).selectinload(GRNItem.lots)
            )
        )
        return result.scalar_one_or_none()

    # --- Vendor CRUD ---

    async def create_vendor(
        self, data: VendorCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> Vendor:
        vendor = Vendor(
            org_node_id=org_node_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(vendor)
        await self.db.flush()
        return vendor

    async def get_vendor(self, vendor_id: uuid.UUID) -> Vendor | None:
        result = await self.db.execute(select(Vendor).where(Vendor.id == vendor_id))
        return result.scalar_one_or_none()

    async def list_vendors(
        self, org_node_ids: list[uuid.UUID]
    ) -> list[Vendor]:
        result = await self.db.execute(
            select(Vendor)
            .where(Vendor.org_node_id.in_(org_node_ids))
            .order_by(Vendor.company_name)
        )
        return list(result.scalars().all())

    async def rate_vendor(
        self, vendor_id: uuid.UUID, data: VendorRatingRequest,
        org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> VendorRating:
        overall = Decimal("0")
        count = 0
        for score in [data.delivery_score, data.quality_score, data.price_score]:
            if score is not None:
                overall += score
                count += 1
        overall_score = (overall / count) if count > 0 else None

        rating = VendorRating(
            org_node_id=org_node_id,
            vendor_id=vendor_id,
            overall_score=overall_score,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(rating)
        await self.db.flush()
        return rating

    # --- Cost Sheet (cross-module: imports recipe from Production) ---

    async def create_cost_sheet(
        self, data: CostSheetCreateRequest, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> CostSheet:
        # Mark previous cost sheets for this product as not current
        if data.product_id:
            result = await self.db.execute(
                select(CostSheet).where(
                    CostSheet.product_id == data.product_id,
                    CostSheet.org_node_id == org_node_id,
                    CostSheet.is_current == True,
                )
            )
            for old_cs in result.scalars().all():
                old_cs.is_current = False

        cs = CostSheet(
            org_node_id=org_node_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(cs)
        await self.db.flush()
        return cs

    async def calculate_cost_sheet(
        self, product_id: str, org_node_id: uuid.UUID
    ) -> dict:
        """Auto-calculate cost sheet from recipe data + RM market prices.

        Flow (matches Alpha ERP GeneratePricing.aspx):
          1. Find the recipe for this product (by recipe_code, fp_code, or product_name)
          2. Walk its recipe_items → each has raw_material_name + quantity
          3. Look up each RM's MarketValue from inv_stock_item.unit_cost
          4. RM Cost per batch = sum(qty × unit_cost)
          5. RM Cost per KG = RM Cost per batch / total_finished_good
          6. Add per-KG overheads from prod_recipe: power_fuel + labor + packing_cost + other_overhead
          7. = Finished Good Cost per KG
          8. Apply markup percentages for MSP, List Price, Recommended SP
        """
        from sqlalchemy import text as _text
        from app.modules.production.models import Recipe, RecipeItem

        # Find recipe by multiple lookup strategies
        recipe = None
        for col in ("recipe_code", "fp_code", "product_name", "product_id"):
            result = await self.db.execute(
                select(Recipe).where(
                    getattr(Recipe, col) == product_id,
                    Recipe.org_node_id == org_node_id,
                ).limit(1)
            )
            recipe = result.scalar_one_or_none()
            if recipe:
                break

        if not recipe:
            # Try partial match
            result = await self.db.execute(
                select(Recipe).where(
                    Recipe.product_name.ilike(f"%{product_id}%"),
                    Recipe.org_node_id == org_node_id,
                ).limit(1)
            )
            recipe = result.scalar_one_or_none()

        if not recipe:
            return {"error": f"No recipe found for product '{product_id}'", "rm_items": []}

        # Get recipe items
        items_result = await self.db.execute(
            select(RecipeItem).where(RecipeItem.recipe_id == recipe.id).order_by(RecipeItem.item_order)
        )
        recipe_items = list(items_result.scalars().all())

        # Look up RM prices from inv_stock_item.unit_cost
        rm_prices = {}
        if recipe_items:
            rm_names = [ri.raw_material_name for ri in recipe_items if ri.raw_material_name]
            if rm_names:
                price_result = await self.db.execute(_text(
                    "SELECT item_name, unit_cost FROM inv_stock_item WHERE item_name = ANY(:names) AND unit_cost IS NOT NULL"
                ), {"names": rm_names})
                rm_prices = {row[0]: row[1] for row in price_result.fetchall()}

        # Calculate RM costs
        total_rm_cost_batch = Decimal("0")
        priced_items = []
        missing_prices = []

        for ri in recipe_items:
            rm_name = ri.raw_material_name or f"RM-{ri.raw_material_id}"
            qty = Decimal(str(ri.quantity or 0))
            price = rm_prices.get(ri.raw_material_name)

            if price is not None:
                price = Decimal(str(price))
                line_cost = qty * price
            else:
                price = Decimal("0")
                line_cost = Decimal("0")
                missing_prices.append(rm_name)

            total_rm_cost_batch += line_cost
            priced_items.append({
                "raw_material_name": rm_name,
                "quantity": float(qty),
                "unit": ri.unit or "KG",
                "unit_price": float(price),
                "line_cost": float(line_cost),
                "price_available": price > 0,
            })

        # Per-KG calculation
        total_fg = Decimal(str(recipe.total_finished_good or 1000))
        rm_cost_per_kg = total_rm_cost_batch / total_fg if total_fg > 0 else Decimal("0")

        # Overhead costs (per KG, from recipe)
        power_fuel = Decimal(str(recipe.power_fuel or 0))
        labor = Decimal(str(recipe.labor or 0))
        packing = Decimal(str(recipe.packing_cost or 0))
        other = Decimal(str(recipe.other_overhead or 0))

        fg_cost = rm_cost_per_kg + power_fuel + labor + packing + other

        # Markup percentages (hardcoded for now — could come from a config table)
        msp = fg_cost * Decimal("1.10")   # +10%
        list_price = fg_cost * Decimal("1.25")  # +25%
        rsp = fg_cost * Decimal("1.20")   # +20%

        return {
            "product_id": product_id,
            "recipe_code": recipe.recipe_code,
            "product_name": recipe.product_name or recipe.fp_code or product_id,
            "batch_size": float(total_fg),
            "rm_items": priced_items,
            "missing_prices": missing_prices,
            "total_rm_cost_batch": float(total_rm_cost_batch),
            "rm_cost_per_kg": float(rm_cost_per_kg),
            "power_and_fuel": float(power_fuel),
            "labor": float(labor),
            "packing_cost": float(packing),
            "other_overhead": float(other),
            "finished_good_cost": float(fg_cost),
            "minimum_selling_price": float(msp),
            "list_price": float(list_price),
            "recommended_selling_price": float(rsp),
        }

    # --- Quality Inspection ---

    async def create_inspection(
        self, data: QCInspectionCreate, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> QualityInspection:
        items_data = data.items
        insp_fields = data.model_dump(exclude_unset=True, exclude={"items"})
        inspection = QualityInspection(
            org_node_id=org_node_id,
            created_by=user_id,
            **insp_fields,
        )
        self.db.add(inspection)
        await self.db.flush()

        for item_data in items_data:
            item = QualityInspectionItem(
                org_node_id=org_node_id,
                inspection_id=inspection.id,
                created_by=user_id,
                **item_data.model_dump(exclude_unset=True),
            )
            self.db.add(item)

        await self.db.flush()

        # Update GRN inspection status if grn_id provided
        if data.grn_id and data.quality_approval:
            grn_result = await self.db.execute(
                select(GoodsReceiptNote).where(GoodsReceiptNote.id == data.grn_id)
            )
            grn = grn_result.scalar_one_or_none()
            if grn:
                grn.inspection_status = data.quality_approval
                grn.updated_by = user_id
                await self.db.flush()

        return inspection

    async def list_inspections(
        self, org_node_ids: list[uuid.UUID], grn_id: uuid.UUID | None = None,
    ) -> list[QualityInspection]:
        query = (
            select(QualityInspection)
            .where(QualityInspection.org_node_id.in_(org_node_ids))
            .options(selectinload(QualityInspection.items))
        )
        if grn_id:
            query = query.where(QualityInspection.grn_id == grn_id)
        query = query.order_by(QualityInspection.created_at.desc())
        result = await self.db.execute(query)
        return list(result.scalars().all())

    # --- Goods Acceptance ---

    async def create_acceptance(
        self, data: GoodsAcceptanceCreate, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> GoodsAcceptance:
        items_data = data.items
        acc_fields = data.model_dump(exclude_unset=True, exclude={"items"})
        acceptance = GoodsAcceptance(
            org_node_id=org_node_id,
            created_by=user_id,
            **acc_fields,
        )
        self.db.add(acceptance)
        await self.db.flush()

        for item_data in items_data:
            item = GoodsAcceptanceItem(
                org_node_id=org_node_id,
                acceptance_id=acceptance.id,
                created_by=user_id,
                **item_data.model_dump(exclude_unset=True),
            )
            self.db.add(item)

        await self.db.flush()

        # Emit automation event: goods accepted
        await emit_event(self.db, "procurement", "goods.accepted", {
            "acceptance_id": str(acceptance.id),
            "org_node_id": str(org_node_id),
            "user_id": str(user_id),
            "grn_id": str(data.grn_id) if hasattr(data, "grn_id") and data.grn_id else None,
        })

        return acceptance

    async def list_acceptances(
        self, org_node_ids: list[uuid.UUID],
    ) -> list[GoodsAcceptance]:
        result = await self.db.execute(
            select(GoodsAcceptance)
            .where(GoodsAcceptance.org_node_id.in_(org_node_ids))
            .options(selectinload(GoodsAcceptance.items))
            .order_by(GoodsAcceptance.created_at.desc())
        )
        return list(result.scalars().all())

    # --- Rejected Material Return ---

    async def create_rejected_return(
        self, data: RejectedReturnCreate, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> RejectedMaterialReturn:
        items_data = data.items
        ret_fields = data.model_dump(exclude_unset=True, exclude={"items"})
        rejected_return = RejectedMaterialReturn(
            org_node_id=org_node_id,
            created_by=user_id,
            **ret_fields,
        )
        self.db.add(rejected_return)
        await self.db.flush()

        for item_data in items_data:
            item = RejectedReturnItem(
                org_node_id=org_node_id,
                rejected_return_id=rejected_return.id,
                created_by=user_id,
                **item_data.model_dump(exclude_unset=True),
            )
            self.db.add(item)

        await self.db.flush()
        return rejected_return

    async def list_rejected_returns(
        self, org_node_ids: list[uuid.UUID],
    ) -> list[RejectedMaterialReturn]:
        result = await self.db.execute(
            select(RejectedMaterialReturn)
            .where(RejectedMaterialReturn.org_node_id.in_(org_node_ids))
            .options(selectinload(RejectedMaterialReturn.items))
            .order_by(RejectedMaterialReturn.created_at.desc())
        )
        return list(result.scalars().all())

    # --- Bill Approval ---

    async def create_bill_approval(
        self, data: BillApprovalCreate, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> BillApproval:
        bill = BillApproval(
            org_node_id=org_node_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(bill)
        await self.db.flush()

        # Submit for approval workflow
        approval_inst = await submit_for_approval(
            self.db, company_id=org_node_id,
            entity_type="bill_approval", entity_id=bill.id, submitted_by=user_id,
        )
        if approval_inst:
            bill.approval_instance_id = approval_inst.id
            await self.db.flush()

        return bill

    async def update_bill_status(
        self, bill_id: uuid.UUID, data: BillApprovalStatusUpdate, user_id: uuid.UUID
    ) -> BillApproval | None:
        result = await self.db.execute(
            select(BillApproval).where(BillApproval.id == bill_id)
        )
        bill = result.scalar_one_or_none()
        if not bill:
            return None
        bill.bill_status = data.bill_status
        if data.remark:
            bill.remark = data.remark
        bill.updated_by = user_id
        await self.db.flush()

        # Emit automation event: bill approved
        if data.bill_status == "approved":
            await emit_event(self.db, "procurement", "bill.approved", {
                "bill_id": str(bill.id),
                "org_node_id": str(bill.org_node_id),
                "user_id": str(user_id),
            })

        return bill

    async def list_bill_approvals(
        self, org_node_ids: list[uuid.UUID],
    ) -> list[BillApproval]:
        result = await self.db.execute(
            select(BillApproval)
            .where(BillApproval.org_node_id.in_(org_node_ids))
            .order_by(BillApproval.created_at.desc())
        )
        return list(result.scalars().all())

    # --- Payment Approval ---

    async def create_payment_approval(
        self, data: PaymentApprovalCreate, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> PaymentApproval:
        payment = PaymentApproval(
            org_node_id=org_node_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(payment)
        await self.db.flush()
        return payment

    async def update_payment_status(
        self, payment_id: uuid.UUID, data: PaymentApprovalStatusUpdate, user_id: uuid.UUID
    ) -> PaymentApproval | None:
        result = await self.db.execute(
            select(PaymentApproval).where(PaymentApproval.id == payment_id)
        )
        payment = result.scalar_one_or_none()
        if not payment:
            return None
        payment.payment_status = data.payment_status
        if data.remarks:
            payment.remarks = data.remarks
        payment.updated_by = user_id
        await self.db.flush()
        return payment

    # --- MD Cheque Approval ---

    async def create_md_cheque(
        self, data: MDChequeCreate, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> MDChequeApproval:
        md_cheque = MDChequeApproval(
            org_node_id=org_node_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(md_cheque)
        await self.db.flush()
        return md_cheque

    async def sign_md_cheque(
        self, cheque_id: uuid.UUID, user_id: uuid.UUID
    ) -> MDChequeApproval | None:
        result = await self.db.execute(
            select(MDChequeApproval).where(MDChequeApproval.id == cheque_id)
        )
        md_cheque = result.scalar_one_or_none()
        if not md_cheque:
            return None
        md_cheque.signed_by_md = True
        md_cheque.cheque_signed_date = date.today()
        md_cheque.updated_by = user_id
        await self.db.flush()
        return md_cheque

    # --- Cheque Handover ---

    async def create_cheque_handover(
        self, data: ChequeHandoverCreate, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> ChequeHandover:
        handover = ChequeHandover(
            org_node_id=org_node_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(handover)
        await self.db.flush()
        return handover

    # --- Entry Release Payment ---

    async def create_entry_release(
        self, data: EntryReleaseCreate, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> EntryReleasePayment:
        entry = EntryReleasePayment(
            org_node_id=org_node_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(entry)
        await self.db.flush()
        return entry

    # --- Freight Approval ---

    async def create_freight_approval(
        self, data: FreightApprovalCreate, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> FreightApproval:
        freight = FreightApproval(
            org_node_id=org_node_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(freight)
        await self.db.flush()
        return freight

    async def approve_freight(
        self, freight_id: uuid.UUID, user_id: uuid.UUID
    ) -> FreightApproval | None:
        result = await self.db.execute(
            select(FreightApproval).where(FreightApproval.id == freight_id)
        )
        freight = result.scalar_one_or_none()
        if not freight:
            return None
        freight.is_approved = True
        freight.updated_by = user_id
        await self.db.flush()
        return freight

    # --- Supplier Follow Up ---

    async def create_follow_up(
        self, data: FollowUpCreate, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> SupplierFollowUp:
        follow_up = SupplierFollowUp(
            org_node_id=org_node_id,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(follow_up)
        await self.db.flush()
        return follow_up

    async def mark_follow_up_done(
        self, follow_up_id: uuid.UUID, user_id: uuid.UUID
    ) -> SupplierFollowUp | None:
        result = await self.db.execute(
            select(SupplierFollowUp).where(SupplierFollowUp.id == follow_up_id)
        )
        follow_up = result.scalar_one_or_none()
        if not follow_up:
            return None
        follow_up.follow_up_done = True
        follow_up.updated_by = user_id
        await self.db.flush()
        return follow_up

    # --- Procurement Help Ticket ---

    async def create_ticket(
        self, data: HelpTicketCreate, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> ProcurementHelpTicket:
        ticket_no = await self._generate_ticket_no(org_node_id)
        ticket = ProcurementHelpTicket(
            org_node_id=org_node_id,
            ticket_no=ticket_no,
            created_by=user_id,
            **data.model_dump(exclude_unset=True),
        )
        self.db.add(ticket)
        await self.db.flush()
        return ticket

    async def resolve_ticket(
        self, ticket_id: uuid.UUID, data: HelpTicketResolveClose, user_id: uuid.UUID
    ) -> ProcurementHelpTicket | None:
        result = await self.db.execute(
            select(ProcurementHelpTicket).where(ProcurementHelpTicket.id == ticket_id)
        )
        ticket = result.scalar_one_or_none()
        if not ticket:
            return None
        ticket.is_ticket_resolved = True
        ticket.ticket_status = "resolved"
        ticket.ticket_resolved_remark = data.remark
        ticket.updated_by = user_id
        await self.db.flush()
        return ticket

    async def close_ticket(
        self, ticket_id: uuid.UUID, data: HelpTicketResolveClose, user_id: uuid.UUID
    ) -> ProcurementHelpTicket | None:
        result = await self.db.execute(
            select(ProcurementHelpTicket).where(ProcurementHelpTicket.id == ticket_id)
        )
        ticket = result.scalar_one_or_none()
        if not ticket:
            return None
        ticket.ticket_status = "closed"
        ticket.ticket_closed_remark = data.remark
        ticket.updated_by = user_id
        await self.db.flush()
        return ticket

    async def list_tickets(
        self, org_node_ids: list[uuid.UUID],
    ) -> list[ProcurementHelpTicket]:
        result = await self.db.execute(
            select(ProcurementHelpTicket)
            .where(
                ProcurementHelpTicket.org_node_id.in_(org_node_ids),
                ProcurementHelpTicket.is_deleted == False,
            )
            .order_by(ProcurementHelpTicket.created_at.desc())
        )
        return list(result.scalars().all())
