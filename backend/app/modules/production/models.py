# backend/app/modules/production/models.py
import uuid
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (
    Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, Time,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models.base import Base, TimestampMixin, UUIDMixin


class Reactor(Base, UUIDMixin, TimestampMixin):
    """
    Reactor master (Polymer plant + MS Plant).
    Source: Alpha ERP/App_Code/DAL/QC/Reactor.vb (Mst_Reactors)
           + Alpha ERP/App_Code/DAL/QC/MSReactor.vb (MS Plant reactors)
    """
    __tablename__ = "prod_reactor"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    reactor_name: Mapped[str] = mapped_column(String(100))
    plant_type: Mapped[str] = mapped_column(String(50))  # polymer, ms_plant
    description: Mapped[str | None] = mapped_column(Text)
    capacity: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    capacity_unit: Mapped[str | None] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    legacy_reactor_id: Mapped[int | None] = mapped_column(Integer)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    sops = relationship("SOP", back_populates="reactor")


class SOP(Base, UUIDMixin, TimestampMixin):
    """
    Standard Operating Procedure. Links a reactor to a product.
    Source: Alpha ERP/App_Code/DAL/QC/SOP.vb (Mst_SOP)
           + Alpha ERP/App_Code/DAL/QC/MSSOP.vb (MS Plant SOPs)
    """
    __tablename__ = "prod_sop"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    reactor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_reactor.id")
    )
    product_id: Mapped[str | None] = mapped_column(String(50))
    product_name: Mapped[str | None] = mapped_column(String(255))
    sop_name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    plant_type: Mapped[str] = mapped_column(String(50))  # polymer, ms_plant
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    legacy_sop_id: Mapped[int | None] = mapped_column(Integer)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    reactor = relationship("Reactor", back_populates="sops")
    raw_materials = relationship("SOPRawMaterial", back_populates="sop")
    batches = relationship("Batch", back_populates="sop")


class SOPRawMaterial(Base, UUIDMixin, TimestampMixin):
    """
    Raw material spec for an SOP (what RM goes in, with parameter ranges).
    Source: Alpha ERP/App_Code/DAL/QC/SOPRawMaterial.vb (Mst_SOPRawMaterials)
    """
    __tablename__ = "prod_sop_raw_material"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    sop_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_sop.id")
    )
    product_id: Mapped[str | None] = mapped_column(String(50))
    raw_material_id: Mapped[str | None] = mapped_column(String(50))
    raw_material_name: Mapped[str | None] = mapped_column(String(255))
    parameter_id: Mapped[str | None] = mapped_column(String(50))
    parameter_name: Mapped[str | None] = mapped_column(String(255))
    param_range_min: Mapped[str | None] = mapped_column(String(50))
    param_range_max: Mapped[str | None] = mapped_column(String(50))

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    sop = relationship("SOP", back_populates="raw_materials")


class Batch(Base, UUIDMixin, TimestampMixin):
    """
    Production batch. Central entity for production tracking.
    Source: Alpha ERP/App_Code/DAL/Production.vb (t_Productions)
           + Alpha ERP/App_Code/DAL/QC/SOPData.vb (t_SOPData)
    """
    __tablename__ = "prod_batch"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    batch_no: Mapped[str] = mapped_column(String(100), index=True)
    sop_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_sop.id")
    )
    reactor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_reactor.id")
    )
    recipe_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_recipe.id")
    )
    product_id: Mapped[str | None] = mapped_column(String(50))
    product_name: Mapped[str | None] = mapped_column(String(255))
    planned_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    actual_produced: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    yield_percent: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    production_date: Mapped[date | None] = mapped_column(Date)
    sample_date: Mapped[date | None] = mapped_column(Date)
    batch_description: Mapped[str | None] = mapped_column(Text)

    # Lifecycle status
    status: Mapped[str] = mapped_column(
        String(30), default="planned", index=True
    )  # planned, in_progress, produced, sent_to_qc, approved, rejected

    is_batch_created_in_qc: Mapped[bool] = mapped_column(Boolean, default=False)
    req_status: Mapped[str | None] = mapped_column(String(50))

    # Batch inventory & QA tracking (from legacy MST_BatchNoI)
    location: Mapped[str | None] = mapped_column(String(255))
    fp_id: Mapped[str | None] = mapped_column(String(50))  # Finished product ID
    dispatched_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    total_issued_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    shelf_life_date: Mapped[date | None] = mapped_column(Date)
    date_of_mfg: Mapped[date | None] = mapped_column(Date)
    qa_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    qa_approval_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    qa_approved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    appr_or_reject: Mapped[str | None] = mapped_column(String(30))  # approved, rejected

    rd_project_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), index=True  # soft FK to qc_rd_project, no hard FK to avoid circular deps
    )

    legacy_prodn_id: Mapped[int | None] = mapped_column(Integer)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    sop = relationship("SOP", back_populates="batches")
    raw_material_usage = relationship("BatchRawMaterial", back_populates="batch")
    timecycle = relationship("BatchTimeCycle", back_populates="batch", uselist=False)


class BatchRawMaterial(Base, UUIDMixin, TimestampMixin):
    """
    Actual raw material consumed in a batch.
    Source: Alpha ERP/App_Code/DAL/Production.vb (t_ProductionRawMaterials)
    """
    __tablename__ = "prod_batch_raw_material"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_batch.id")
    )
    raw_material_name: Mapped[str] = mapped_column(String(255))
    product_name: Mapped[str | None] = mapped_column(String(255))  # Legacy: PRODUCT_NAME denormalized
    raw_material_id: Mapped[str | None] = mapped_column(String(50))
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    unit: Mapped[str | None] = mapped_column(String(20))

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    batch = relationship("Batch", back_populates="raw_material_usage")


class BatchTimeCycle(Base, UUIDMixin, TimestampMixin):
    """
    Detailed time tracking for batch processing stages (MS Plant).
    Source: Alpha ERP/App_Code/DAL/QC/MSBatchTime.vb (t_MSBatchTime)

    Stages: Charging, Heating, Reflux, Testing, Recovery, Cooling, SPAC, Unloading
    Each stage has start_time, end_time, duration.
    """
    __tablename__ = "prod_batch_timecycle"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_batch.id"), unique=True
    )
    batch_date: Mapped[date | None] = mapped_column(Date)

    charging_start: Mapped[time | None] = mapped_column(Time)
    charging_end: Mapped[time | None] = mapped_column(Time)
    charging_duration: Mapped[str | None] = mapped_column(String(20))

    heating_start: Mapped[time | None] = mapped_column(Time)
    heating_end: Mapped[time | None] = mapped_column(Time)
    heating_duration: Mapped[str | None] = mapped_column(String(20))

    reflux_start: Mapped[time | None] = mapped_column(Time)
    reflux_end: Mapped[time | None] = mapped_column(Time)
    reflux_duration: Mapped[str | None] = mapped_column(String(20))

    testing_start: Mapped[time | None] = mapped_column(Time)
    testing_end: Mapped[time | None] = mapped_column(Time)
    testing_duration: Mapped[str | None] = mapped_column(String(20))

    recovery_start: Mapped[time | None] = mapped_column(Time)
    recovery_end: Mapped[time | None] = mapped_column(Time)
    recovery_duration: Mapped[str | None] = mapped_column(String(20))

    cooling_start: Mapped[time | None] = mapped_column(Time)
    cooling_end: Mapped[time | None] = mapped_column(Time)
    cooling_duration: Mapped[str | None] = mapped_column(String(20))

    spac_start: Mapped[time | None] = mapped_column(Time)
    spac_end: Mapped[time | None] = mapped_column(Time)
    spac_duration: Mapped[str | None] = mapped_column(String(20))

    unloading_start: Mapped[time | None] = mapped_column(Time)
    unloading_end: Mapped[time | None] = mapped_column(Time)
    unloading_duration: Mapped[str | None] = mapped_column(String(20))

    total_time: Mapped[str | None] = mapped_column(String(20))
    delay: Mapped[str | None] = mapped_column(String(255))
    details: Mapped[str | None] = mapped_column(Text)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    batch = relationship("Batch", back_populates="timecycle")


class Recipe(Base, UUIDMixin, TimestampMixin):
    """
    Product recipe (bill of materials for production).
    Stays in Production module: defines WHAT raw materials go into a product.
    Cost calculation happens in Procurement (proc_cost_sheet) which calls
    production.api.get_recipe_items() to get RM quantities, then applies pricing.

    Source: Alpha ERP/App_Code/DAL/ProductPricing/Config_Recipe.vb (Config_Recipe)
           + ProductRecipe.vb (t_ProductRecipe)
    """
    __tablename__ = "prod_recipe"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    recipe_code: Mapped[str] = mapped_column(String(50), index=True)
    product_id: Mapped[str | None] = mapped_column(String(50))
    product_name: Mapped[str | None] = mapped_column(String(255))
    fp_code: Mapped[str | None] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    # Production overhead cost factors (from legacy ProductRecipe.vb)
    total_finished_good: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    power_fuel: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    labor: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    packing_cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    other_overhead: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))

    legacy_recipe_id: Mapped[int | None] = mapped_column(Integer)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    items = relationship("RecipeItem", back_populates="recipe")


class RecipeItem(Base, UUIDMixin, TimestampMixin):
    """
    Individual line item in a recipe (raw material + quantity).
    Source: Config_Recipe table (CONFIG_RECIPE_ITEM_ID, RAW_MATERIAL_ID, QUANTITY)
    See: Alpha ERP/App_Code/DAL/ProductPricing/Config_Recipe.vb
    """
    __tablename__ = "prod_recipe_item"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    recipe_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_recipe.id")
    )
    item_order: Mapped[int] = mapped_column(Integer)
    raw_material_id: Mapped[str | None] = mapped_column(String(50))
    raw_material_name: Mapped[str | None] = mapped_column(String(255))
    product_id: Mapped[str | None] = mapped_column(String(50))
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 4))
    unit: Mapped[str | None] = mapped_column(String(20))

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    recipe = relationship("Recipe", back_populates="items")


class ProductionHistory(Base, UUIDMixin, TimestampMixin):
    """
    Production output recording and variance tracking.
    Source: Alpha ERP/Production/ProductionHistory.aspx.vb, Addvariance.aspx.vb
    """
    __tablename__ = "prod_production_history"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_batch.id")
    )
    production_date: Mapped[date] = mapped_column(Date)
    planned_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    actual_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    variance: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    variance_reason: Mapped[str | None] = mapped_column(Text)
    remarks: Mapped[str | None] = mapped_column(Text)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class FinishedProductCode(Base, UUIDMixin, TimestampMixin):
    """Finished product code master. Source: Alpha ERP MST_FPCode"""
    __tablename__ = "prod_fp_code"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    fp_code: Mapped[str] = mapped_column(String(50), index=True)
    sample_code: Mapped[str | None] = mapped_column(String(50))  # Legacy: RMCPL_SAMPLE_CD
    product_name: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    legacy_fp_id: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class ProductSpec(Base, UUIDMixin, TimestampMixin):
    """Product specification header. Source: Alpha ERP MST_ProductSpecStepI"""
    __tablename__ = "prod_product_spec"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    fp_id: Mapped[str | None] = mapped_column(String(50))
    factory_spec_param_id: Mapped[str | None] = mapped_column(String(50))  # ParaIDFactSpec
    marketing_spec_param_id: Mapped[str | None] = mapped_column(String(50))  # ParaIDMktgSpec
    shelf_life: Mapped[int | None] = mapped_column(Integer)  # In days
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    # Relationships
    detail_lines = relationship("ProductSpecDetail", back_populates="product_spec", cascade="all, delete-orphan")

    legacy_spec_id: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class ProductSpecDetail(Base, UUIDMixin, TimestampMixin):
    """Product specification detail line with parameter ranges and test methods.
    Source: Alpha ERP MST_ProductSpecStepII"""
    __tablename__ = "prod_product_spec_detail"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    spec_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_product_spec.id"), index=True
    )
    # Factory spec parameter
    factory_param_id: Mapped[str | None] = mapped_column(String(50))
    factory_spec_type: Mapped[str | None] = mapped_column(String(100))  # FactSpecT
    factory_spec_range_from: Mapped[str | None] = mapped_column(String(50))  # FactSpecRFrm
    factory_spec_range_to: Mapped[str | None] = mapped_column(String(50))  # FactSpecRTo
    # Marketing spec parameter
    marketing_param_id: Mapped[str | None] = mapped_column(String(50))
    marketing_spec_type: Mapped[str | None] = mapped_column(String(100))  # MktgSpecT
    marketing_spec_range_from: Mapped[str | None] = mapped_column(String(50))  # MktgSpecRFrm
    marketing_spec_range_to: Mapped[str | None] = mapped_column(String(50))  # MktgSpecRTo
    test_method: Mapped[str | None] = mapped_column(String(255))

    product_spec = relationship("ProductSpec", back_populates="detail_lines")

    legacy_spec_detail_id: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class BatchRawMaterialParam(Base, UUIDMixin, TimestampMixin):
    """Actual QC parameter readings for raw materials used in a batch.
    Source: Alpha ERP t_SOPDataRawMaterial"""
    __tablename__ = "prod_batch_rm_param"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_batch.id"), index=True
    )
    raw_material_id: Mapped[str | None] = mapped_column(String(50))
    parameter_id: Mapped[str | None] = mapped_column(String(50))
    parameter_name: Mapped[str | None] = mapped_column(String(255))
    parameter_value: Mapped[str | None] = mapped_column(String(255))

    legacy_sop_data_rm_id: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class BatchSampleTest(Base, UUIDMixin, TimestampMixin):
    """In-process sample test results taken during production.
    Source: Alpha ERP t_SOPDataSampleTest"""
    __tablename__ = "prod_batch_sample_test"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_batch.id"), index=True
    )
    sop_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_sop.id")
    )
    product_id: Mapped[str | None] = mapped_column(String(50))
    sample_name: Mapped[str | None] = mapped_column(String(255))
    sample_time: Mapped[str | None] = mapped_column(String(50))
    parameter_id: Mapped[str | None] = mapped_column(String(50))
    parameter_name: Mapped[str | None] = mapped_column(String(255))
    parameter_value: Mapped[str | None] = mapped_column(String(255))
    parameter_unit: Mapped[str | None] = mapped_column(String(50))

    legacy_sample_test_id: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class MSBatchDetail(Base, UUIDMixin, TimestampMixin):
    """MS Plant (Methyl Salicylate) batch chemical process detail sheet.
    Source: Alpha ERP t_MSBatchDetails (74 fields covering Reaction, Acid Wash,
    Caustic Wash, Final Wash, and Distillation stages).
    Stored as structured JSONB due to the highly domain-specific nature of the fields."""
    __tablename__ = "prod_ms_batch_detail"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_batch.id"), unique=True, index=True
    )
    batch_no: Mapped[str | None] = mapped_column(String(50))
    batch_date: Mapped[date | None] = mapped_column(Date)
    description: Mapped[str | None] = mapped_column(Text)

    # Reaction stage inputs
    sa_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))  # Salicylic Acid
    methanol_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    sulphuric_acid_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    reaction_water_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))  # RBW
    reaction_total_input: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    crude_ms: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))  # CMS
    reaction_method: Mapped[str | None] = mapped_column(String(100))
    spent_acid: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    reaction_water_output: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))  # ORBW
    cms_from_water: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))  # CMSFromRBW
    sample_cms: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    reaction_total_output: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    reaction_loss: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    reaction_loss_pct: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))

    # Acid Wash stage
    aw_crude_cms: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    aw_cms_from_rbm: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    aw_from_sample: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    aw_colour_cms: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    aw_ammonia: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    aw_water: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    aw_total_input: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    aw_washed_cms: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    aw_emulsion: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    aw_water_output: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    aw_total_output: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    aw_loss: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    aw_loss_ms: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    aw_gain_in_water: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    aw_exp_per_rsa: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))
    aw_operational_loss: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    aw_per_ms_loss: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))

    # Caustic Wash stage
    cw_crude_cms: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    cw_caustic: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    cw_water: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    cw_total_input: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    cw_washed_cms: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    cw_emulsion: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    cw_water_output: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    cw_total_output: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    cw_loss: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    cw_loss_in_ms: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    cw_gain_in_water: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    cw_exp_per_rsa: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))
    cw_operational_loss: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    cw_per_ms_loss: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))

    # Final Wash stage
    fw_crude_cms: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    fw_water: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    fw_total_input: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    fw_washed_cms: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    fw_emulsion: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    fw_water_output: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    fw_total_output: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    fw_loss: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    fw_loss_in_ms: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    fw_gain_in_water: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    fw_operational_loss: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    fw_per_ms_loss: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))

    # Distillation stage
    dist_cms: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    dist_distilled_ms: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    dist_coloured_ms: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    dist_trap_ms: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    dist_sludge: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    dist_total_output: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    dist_loss: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    dist_ms_loss: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    dist_yield_pct: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))

    # Summary
    actual_rsa_recovered: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    avg_rsa: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    pit_cms_avg: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    yield_with_rsa: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))

    legacy_ms_batch_detail_id: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))


class RequisitionSlip(Base, UUIDMixin, TimestampMixin):
    """
    Formal requisition slip sent from production to stores for raw materials.
    Created from a batch's recipe. Stores acknowledges and issues materials against it.
    """
    __tablename__ = "prod_requisition_slip"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    slip_no: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_batch.id"), index=True
    )
    recipe_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_recipe.id")
    )
    status: Mapped[str] = mapped_column(
        String(30), default="draft", index=True
    )  # draft, pending, acknowledged, issued, fulfilled, cancelled
    slip_date: Mapped[date] = mapped_column(Date, default=func.current_date())
    remarks: Mapped[str | None] = mapped_column(Text)
    acknowledged_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    items = relationship("RequisitionSlipItem", back_populates="slip", cascade="all, delete-orphan")
    batch = relationship("Batch")


class RequisitionSlipItem(Base, UUIDMixin, TimestampMixin):
    """Individual line item on a requisition slip."""
    __tablename__ = "prod_requisition_slip_item"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    slip_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_requisition_slip.id"), index=True
    )
    raw_material_name: Mapped[str] = mapped_column(String(255))
    raw_material_id: Mapped[str | None] = mapped_column(String(50))
    required_qty: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    issued_qty: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    unit: Mapped[str | None] = mapped_column(String(20))

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    slip = relationship("RequisitionSlip", back_populates="items")


class MaterialIssue(Base, UUIDMixin, TimestampMixin):
    """
    Stores department issuing raw materials against a requisition slip.
    This is the handoff between stores and production.
    """
    __tablename__ = "prod_material_issue"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    issue_no: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    slip_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_requisition_slip.id"), index=True
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_batch.id"), index=True
    )
    issue_date: Mapped[date] = mapped_column(Date, default=func.current_date())
    status: Mapped[str] = mapped_column(
        String(30), default="draft"
    )  # draft, confirmed, cancelled
    godown_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True)  # FK to inv_godown, no hard FK to avoid circular dep
    )
    remarks: Mapped[str | None] = mapped_column(Text)

    issued_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    items = relationship("MaterialIssueItem", back_populates="issue", cascade="all, delete-orphan")
    slip = relationship("RequisitionSlip")
    batch = relationship("Batch")
    voucher = relationship("RMIssueVoucher", back_populates="material_issue", uselist=False)


class MaterialIssueItem(Base, UUIDMixin, TimestampMixin):
    """Individual line item on a material issue."""
    __tablename__ = "prod_material_issue_item"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False
    )
    issue_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_material_issue.id"), index=True
    )
    raw_material_name: Mapped[str] = mapped_column(String(255))
    raw_material_id: Mapped[str | None] = mapped_column(String(50))
    issued_qty: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    unit: Mapped[str | None] = mapped_column(String(20))
    ar_number: Mapped[str | None] = mapped_column(String(50))  # AR reference of the RM batch used

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    issue = relationship("MaterialIssue", back_populates="items")


class RMIssueVoucher(Base, UUIDMixin, TimestampMixin):
    """
    Local voucher record for raw material issuance from stores to production.
    Mirrors what would be entered in Tally as a Material Issue / Journal voucher.
    """
    __tablename__ = "prod_rm_issue_voucher"

    org_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("org_node.id"), nullable=False, index=True
    )
    voucher_no: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    material_issue_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("prod_material_issue.id"), unique=True
    )
    voucher_date: Mapped[date] = mapped_column(Date, default=func.current_date())
    voucher_type: Mapped[str] = mapped_column(String(50), default="Material Issue")
    total_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    in_tally: Mapped[bool] = mapped_column(Boolean, default=False)
    tally_voucher_number: Mapped[str | None] = mapped_column(String(100))
    remarks: Mapped[str | None] = mapped_column(Text)

    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("user.id"))

    material_issue = relationship("MaterialIssue", back_populates="voucher")
