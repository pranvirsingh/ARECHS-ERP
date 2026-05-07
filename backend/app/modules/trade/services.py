# backend/app/modules/trade/services.py
"""
Trade module business logic.
Source references:
  - Import lifecycle: Alpha ERP/Import/AddImportDetails.aspx.vb (16-step UpdateLevel workflow)
  - Import CRUD: Alpha ERP/Import/AddImport.aspx.vb
  - Role-per-step: Alpha ERP BackColour() method maps Designation -> UpdateLevel
"""
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.trade.models import (
    TradeImportShipment, TradeImportShipmentDetail, TradeExportShipment,
    TradeLc, TradeCustomsDoc, TradeForexRate, TradeLandedCost,
)


# 16-step role mapping from Alpha ERP/Import/AddImportDetails.aspx.vb BackColour()
STEP_ROLE_MAP: dict[int, str] = {
    1: "Purchase Executive",
    2: "Purchase Manager",
    3: "Finance Manager",
    4: "Purchase Executive",
    5: "Finance Manager",
    6: "Finance Manager",
    7: "Purchase Executive",
    8: "Purchase Manager",
    9: "Account Executive",
    10: "Purchase Executive",
    11: "Purchase Executive",
    12: "Logistic Manager",
    13: "Stores Manager",
    14: "Excise Manager",
    15: "Purchase Executive",
    16: "Excise Manager",
}

STEP_FIELD_MAP: dict[int, list[str]] = {
    1: ["draft_application_doc"],
    2: ["supplier_approved_lc_doc"],
    3: ["transmitted_lc_copy_doc"],
    4: ["supplier_confirmation_lc_received", "estimated_dispatch_date"],
    5: ["nn_copy_doc", "eta", "vendor_invoice_date", "vendor_invoice_number"],
    6: ["document_retired"],
    7: ["duty_clearing_mechanism_doc", "adc_submitted", "adc_approval"],
    8: ["filed_be_doc"],
    9: ["duty_payment_challan_doc"],
    10: ["duty_paid", "docs_submitted_to_cha", "retained_copy_of_bl",
         "paid_shipping_co_bill", "given_bond", "paid_sd", "do_received"],
    11: ["shipping_bill_doc", "eway_bill_doc", "transporter_name",
         "transport_date", "empty_letter_date"],
    12: ["factory_distribution_date", "container_return_confirmation"],
    13: ["destuffing_date", "invoicing_qty", "damage"],
    14: ["high_seas", "space_availability_received", "rewarehousing_certificate"],
    15: ["triple_bond_submitted", "rewarehousing_certificate_received",
         "triple_bond_received"],
    16: ["bonding_interest_free_date", "custom_duty_clearing_mechanism",
         "bonding_if_date", "bonding_date"],
}


class TradeService:

    def __init__(self, db: AsyncSession):
        self.db = db

    # ------------------------------------------------------------------ #
    # Import Shipments                                                     #
    # ------------------------------------------------------------------ #

    async def create_import_shipment(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> TradeImportShipment:
        shipment = TradeImportShipment(
            org_node_id=org_node_id,
            status="draft",
            current_step=1,
            created_by=user_id,
            **data,
        )
        self.db.add(shipment)
        await self.db.flush()

        # Create detail record for the 16-step workflow
        detail = TradeImportShipmentDetail(
            import_shipment_id=shipment.id,
            org_node_id=org_node_id,
            update_level=1,
            created_by=user_id,
        )
        self.db.add(detail)
        await self.db.flush()
        return shipment

    async def get_import_shipment(
        self, shipment_id: uuid.UUID
    ) -> TradeImportShipment | None:
        result = await self.db.execute(
            select(TradeImportShipment)
            .where(TradeImportShipment.id == shipment_id)
            .options(
                selectinload(TradeImportShipment.details),
                selectinload(TradeImportShipment.lc),
                selectinload(TradeImportShipment.documents),
            )
        )
        return result.scalar_one_or_none()

    async def list_import_shipments(
        self,
        org_node_ids: list[uuid.UUID],
        status: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[TradeImportShipment], int]:
        query = select(TradeImportShipment).where(
            TradeImportShipment.org_node_id.in_(org_node_ids)
        )
        if status:
            query = query.where(TradeImportShipment.status == status)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(TradeImportShipment.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def update_import_shipment(
        self, shipment_id: uuid.UUID, data: dict, user_id: uuid.UUID
    ) -> TradeImportShipment | None:
        shipment = await self.get_import_shipment(shipment_id)
        if not shipment or shipment.status not in ("draft",):
            return None
        for key, value in data.items():
            if value is not None:
                setattr(shipment, key, value)
        shipment.updated_by = user_id
        await self.db.flush()
        return shipment

    async def advance_import_step(
        self, shipment_id: uuid.UUID, step: int, step_data: dict, user_id: uuid.UUID
    ) -> TradeImportShipment | None:
        """Advance import shipment to the next step.
        Enforces sequential step advancement (cannot skip steps).
        Source: Alpha ERP/Import/AddImportDetails.aspx.vb - BackColour() + btn*_Click handlers
        """
        shipment = await self.get_import_shipment(shipment_id)
        if not shipment:
            return None

        # Enforce sequential: requested step must equal current step
        if step != shipment.current_step:
            return None

        if step < 1 or step > 16:
            return None

        # Get or create the detail record
        detail = shipment.details[0] if shipment.details else None
        if not detail:
            return None

        # Update only the fields allowed for this step
        allowed_fields = STEP_FIELD_MAP.get(step, [])
        for field_name in allowed_fields:
            if field_name in step_data and step_data[field_name] is not None:
                setattr(detail, field_name, step_data[field_name])

        # Advance to next step
        next_step = step + 1
        detail.update_level = next_step
        detail.updated_by = user_id

        shipment.current_step = next_step
        if next_step > 16:
            shipment.status = "closed"
            shipment.current_step = 16
        elif next_step > 10:
            shipment.status = "customs_clearing"
        elif next_step > 1:
            shipment.status = "in_progress"
        shipment.updated_by = user_id

        await self.db.flush()
        return shipment

    async def get_shipment_status(self, shipment_id: uuid.UUID) -> dict | None:
        """Cross-module: return lightweight status dict."""
        shipment = await self.get_import_shipment(shipment_id)
        if not shipment:
            return None
        return {
            "id": shipment.id,
            "po_number": shipment.po_number,
            "status": shipment.status,
            "current_step": shipment.current_step,
        }

    # ------------------------------------------------------------------ #
    # Export Shipments                                                      #
    # ------------------------------------------------------------------ #

    async def create_export_shipment(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> TradeExportShipment:
        shipment = TradeExportShipment(
            org_node_id=org_node_id,
            status="draft",
            created_by=user_id,
            **data,
        )
        self.db.add(shipment)
        await self.db.flush()
        return shipment

    async def get_export_shipment(
        self, shipment_id: uuid.UUID
    ) -> TradeExportShipment | None:
        result = await self.db.execute(
            select(TradeExportShipment)
            .where(TradeExportShipment.id == shipment_id)
            .options(selectinload(TradeExportShipment.documents))
        )
        return result.scalar_one_or_none()

    async def list_export_shipments(
        self,
        org_node_ids: list[uuid.UUID],
        status: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[TradeExportShipment], int]:
        query = select(TradeExportShipment).where(
            TradeExportShipment.org_node_id.in_(org_node_ids)
        )
        if status:
            query = query.where(TradeExportShipment.status == status)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(TradeExportShipment.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def update_export_shipment(
        self, shipment_id: uuid.UUID, data: dict, user_id: uuid.UUID
    ) -> TradeExportShipment | None:
        shipment = await self.get_export_shipment(shipment_id)
        if not shipment:
            return None
        for key, value in data.items():
            if value is not None:
                setattr(shipment, key, value)
        shipment.updated_by = user_id
        await self.db.flush()
        return shipment

    # ------------------------------------------------------------------ #
    # LC Tracking                                                          #
    # ------------------------------------------------------------------ #

    async def create_lc(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> TradeLc:
        lc = TradeLc(
            org_node_id=org_node_id,
            status="draft",
            created_by=user_id,
            **data,
        )
        self.db.add(lc)
        await self.db.flush()
        return lc

    async def get_lc(self, lc_id: uuid.UUID, org_node_ids: list[uuid.UUID] | None = None) -> TradeLc | None:
        query = select(TradeLc).where(TradeLc.id == lc_id)
        if org_node_ids is not None:
            query = query.where(TradeLc.org_node_id.in_(org_node_ids))
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def list_lcs(
        self,
        org_node_ids: list[uuid.UUID],
        status: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[TradeLc], int]:
        query = select(TradeLc).where(TradeLc.org_node_id.in_(org_node_ids))
        if status:
            query = query.where(TradeLc.status == status)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(TradeLc.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def update_lc(
        self, lc_id: uuid.UUID, data: dict, user_id: uuid.UUID
    ) -> TradeLc | None:
        lc = await self.get_lc(lc_id)
        if not lc:
            return None
        for key, value in data.items():
            if value is not None:
                setattr(lc, key, value)
        lc.updated_by = user_id
        await self.db.flush()
        return lc

    # ------------------------------------------------------------------ #
    # Forex Rates                                                          #
    # ------------------------------------------------------------------ #

    async def create_forex_rate(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> TradeForexRate:
        rate = TradeForexRate(
            org_node_id=org_node_id,
            created_by=user_id,
            **data,
        )
        self.db.add(rate)
        await self.db.flush()
        return rate

    async def list_forex_rates(
        self,
        org_node_ids: list[uuid.UUID],
        currency_from: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[TradeForexRate], int]:
        query = select(TradeForexRate).where(
            TradeForexRate.org_node_id.in_(org_node_ids)
        )
        if currency_from:
            query = query.where(TradeForexRate.currency_from == currency_from)

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(TradeForexRate.rate_date.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    async def get_latest_forex_rates(
        self, org_node_ids: list[uuid.UUID]
    ) -> list[TradeForexRate]:
        """Get the most recent rate for each currency pair."""
        # Subquery for max date per currency_from
        sub = (
            select(
                TradeForexRate.currency_from,
                func.max(TradeForexRate.rate_date).label("max_date"),
            )
            .where(TradeForexRate.org_node_id.in_(org_node_ids))
            .group_by(TradeForexRate.currency_from)
            .subquery()
        )
        query = (
            select(TradeForexRate)
            .join(sub, and_(
                TradeForexRate.currency_from == sub.c.currency_from,
                TradeForexRate.rate_date == sub.c.max_date,
            ))
            .where(TradeForexRate.org_node_id.in_(org_node_ids))
        )
        result = await self.db.execute(query)
        return list(result.scalars().all())

    # ------------------------------------------------------------------ #
    # Landed Cost                                                          #
    # ------------------------------------------------------------------ #

    async def calculate_landed_cost(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> TradeLandedCost:
        cif_value = data["fob_value"] + data.get("freight", 0) + data.get("insurance", 0)
        total = (
            cif_value
            + data.get("basic_customs_duty", 0)
            + data.get("social_welfare_surcharge", 0)
            + data.get("igst", 0)
            + data.get("compensation_cess", 0)
            + data.get("clearing_charges", 0)
            + data.get("transport_to_factory", 0)
            + data.get("other_charges", 0)
        )

        # Compute cost per unit if we have a linked shipment
        cost_per_unit = None
        if data.get("import_shipment_id"):
            shipment = await self.get_import_shipment(data["import_shipment_id"])
            if shipment and shipment.quantity > 0:
                cost_per_unit = total / shipment.quantity

        lc = TradeLandedCost(
            org_node_id=org_node_id,
            cif_value=cif_value,
            total_landed_cost=total,
            cost_per_unit=cost_per_unit,
            created_by=user_id,
            **{k: v for k, v in data.items() if k != "import_shipment_id" or v is not None},
        )
        # Set import_shipment_id separately if present
        if data.get("import_shipment_id"):
            lc.import_shipment_id = data["import_shipment_id"]
        self.db.add(lc)
        await self.db.flush()
        return lc

    # ------------------------------------------------------------------ #
    # Customs Documents                                                    #
    # ------------------------------------------------------------------ #

    async def create_customs_doc(
        self, data: dict, org_node_id: uuid.UUID, user_id: uuid.UUID
    ) -> TradeCustomsDoc:
        doc = TradeCustomsDoc(
            org_node_id=org_node_id,
            created_by=user_id,
            **data,
        )
        self.db.add(doc)
        await self.db.flush()
        return doc

    async def list_customs_docs(
        self,
        org_node_ids: list[uuid.UUID],
        import_shipment_id: uuid.UUID | None = None,
        export_shipment_id: uuid.UUID | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[TradeCustomsDoc], int]:
        query = select(TradeCustomsDoc).where(
            TradeCustomsDoc.org_node_id.in_(org_node_ids)
        )
        if import_shipment_id:
            query = query.where(
                TradeCustomsDoc.import_shipment_id == import_shipment_id
            )
        if export_shipment_id:
            query = query.where(
                TradeCustomsDoc.export_shipment_id == export_shipment_id
            )

        count_q = select(func.count()).select_from(query.subquery())
        total = (await self.db.execute(count_q)).scalar_one()

        query = query.order_by(TradeCustomsDoc.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(query)
        return list(result.scalars().all()), total

    # ------------------------------------------------------------------ #
    # Dashboard                                                            #
    # ------------------------------------------------------------------ #

    async def get_dashboard_stats(
        self, org_node_ids: list[uuid.UUID]
    ) -> dict:
        base = TradeImportShipment.org_node_id.in_(org_node_ids)

        active_imports = (await self.db.execute(
            select(func.count()).where(
                base,
                TradeImportShipment.status.in_(["draft", "in_progress", "customs_clearing"]),
            )
        )).scalar_one()

        active_exports = (await self.db.execute(
            select(func.count()).where(
                TradeExportShipment.org_node_id.in_(org_node_ids),
                TradeExportShipment.status.in_(["draft", "shipped"]),
            )
        )).scalar_one()

        active_lcs = (await self.db.execute(
            select(func.count()).where(
                TradeLc.org_node_id.in_(org_node_ids),
                TradeLc.status.in_(["draft", "transmitted", "confirmed"]),
            )
        )).scalar_one()

        return {
            "active_imports": active_imports,
            "active_exports": active_exports,
            "active_lcs": active_lcs,
        }
