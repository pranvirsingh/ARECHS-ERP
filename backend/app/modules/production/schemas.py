# backend/app/modules/production/schemas.py
import uuid
from datetime import date, datetime, time
from decimal import Decimal

from pydantic import BaseModel


# --- Reactor ---

class ReactorCreateRequest(BaseModel):
    reactor_name: str
    plant_type: str  # polymer, ms_plant
    description: str | None = None
    capacity: Decimal | None = None
    capacity_unit: str | None = None


class ReactorUpdateRequest(ReactorCreateRequest):
    is_active: bool | None = None


class ReactorResponse(BaseModel):
    id: uuid.UUID
    reactor_name: str
    plant_type: str
    description: str | None
    capacity: Decimal | None
    capacity_unit: str | None
    is_active: bool

    class Config:
        from_attributes = True


# --- SOP ---

class SOPCreateRequest(BaseModel):
    reactor_id: uuid.UUID
    product_id: str | None = None
    product_name: str | None = None
    sop_name: str
    description: str | None = None
    plant_type: str  # polymer, ms_plant


class SOPUpdateRequest(SOPCreateRequest):
    is_active: bool | None = None


class SOPResponse(BaseModel):
    id: uuid.UUID
    reactor_id: uuid.UUID
    product_id: str | None
    product_name: str | None
    sop_name: str
    plant_type: str
    is_active: bool

    class Config:
        from_attributes = True


# --- SOP Raw Material ---

class SOPRawMaterialCreate(BaseModel):
    raw_material_id: str | None = None
    raw_material_name: str | None = None
    parameter_id: str | None = None
    parameter_name: str | None = None
    param_range_min: str | None = None
    param_range_max: str | None = None


# --- Batch ---

class BatchCreateRequest(BaseModel):
    batch_no: str
    sop_id: uuid.UUID | None = None
    reactor_id: uuid.UUID | None = None
    recipe_id: uuid.UUID | None = None
    rd_project_id: uuid.UUID | None = None
    product_id: str | None = None
    product_name: str | None = None
    planned_qty: Decimal | None = None
    batch_description: str | None = None
    location: str | None = None
    fp_id: str | None = None
    date_of_mfg: date | None = None
    shelf_life_date: date | None = None


class BatchUpdateRequest(BaseModel):
    product_name: str | None = None
    planned_qty: Decimal | None = None
    batch_description: str | None = None


class BatchResponse(BaseModel):
    id: uuid.UUID
    batch_no: str
    sop_id: uuid.UUID | None
    reactor_id: uuid.UUID | None
    recipe_id: uuid.UUID | None
    rd_project_id: uuid.UUID | None = None
    product_id: str | None
    product_name: str | None
    planned_qty: Decimal | None
    actual_produced: Decimal | None
    yield_percent: Decimal | None
    production_date: date | None
    status: str
    is_batch_created_in_qc: bool
    location: str | None = None
    fp_id: str | None = None
    dispatched_qty: Decimal | None = None
    total_issued_qty: Decimal | None = None
    shelf_life_date: date | None = None
    date_of_mfg: date | None = None
    qa_approved: bool = False
    qa_approval_date: datetime | None = None
    appr_or_reject: str | None = None

    class Config:
        from_attributes = True


class BatchListResponse(BaseModel):
    items: list[BatchResponse]
    total: int
    page: int
    page_size: int


class RecordOutputRequest(BaseModel):
    actual_produced: Decimal
    production_date: date | None = None


# --- Batch Raw Material ---

class BatchRawMaterialCreate(BaseModel):
    raw_material_name: str
    raw_material_id: str | None = None
    quantity: Decimal
    unit: str | None = None


# --- Timecycle ---

class TimecycleCreateRequest(BaseModel):
    batch_date: date | None = None
    charging_start: str | None = None  # "HH:MM" string, parsed to time
    charging_end: str | None = None
    charging_duration: str | None = None
    heating_start: str | None = None
    heating_end: str | None = None
    heating_duration: str | None = None
    reflux_start: str | None = None
    reflux_end: str | None = None
    reflux_duration: str | None = None
    testing_start: str | None = None
    testing_end: str | None = None
    testing_duration: str | None = None
    recovery_start: str | None = None
    recovery_end: str | None = None
    recovery_duration: str | None = None
    cooling_start: str | None = None
    cooling_end: str | None = None
    cooling_duration: str | None = None
    spac_start: str | None = None
    spac_end: str | None = None
    spac_duration: str | None = None
    unloading_start: str | None = None
    unloading_end: str | None = None
    unloading_duration: str | None = None
    total_time: str | None = None
    delay: str | None = None
    details: str | None = None


# --- Recipe ---

class RecipeItemCreate(BaseModel):
    raw_material_id: str | None = None
    raw_material_name: str | None = None
    product_id: str | None = None
    quantity: Decimal
    unit: str | None = None


class RecipeCreateRequest(BaseModel):
    recipe_code: str
    product_id: str | None = None
    product_name: str | None = None
    fp_code: str | None = None
    total_finished_good: Decimal | None = None
    power_fuel: Decimal | None = None
    labor: Decimal | None = None
    packing_cost: Decimal | None = None
    other_overhead: Decimal | None = None
    items: list[RecipeItemCreate] = []


class RecipeResponse(BaseModel):
    id: uuid.UUID
    recipe_code: str
    product_id: str | None
    product_name: str | None
    fp_code: str | None
    is_active: bool
    total_finished_good: Decimal | None = None
    power_fuel: Decimal | None = None
    labor: Decimal | None = None
    packing_cost: Decimal | None = None
    other_overhead: Decimal | None = None
    items: list["RecipeItemResponse"] = []

    class Config:
        from_attributes = True


class RecipeItemResponse(BaseModel):
    id: uuid.UUID
    item_order: int = 0
    raw_material_id: str | None = None
    raw_material_name: str | None = None
    product_id: str | None = None
    quantity: Decimal = Decimal("0")
    unit: str | None = None

    class Config:
        from_attributes = True


RecipeResponse.model_rebuild()


class RecipeCostResponse(BaseModel):
    recipe_id: uuid.UUID
    product_id: str | None
    items: list[dict]  # [{rm_name, quantity, unit_price, line_cost}]
    total_rm_cost: Decimal


# --- Finished Product Code ---

class FPCodeCreateRequest(BaseModel):
    fp_code: str
    sample_code: str | None = None
    product_name: str | None = None


class FPCodeUpdateRequest(BaseModel):
    fp_code: str | None = None
    sample_code: str | None = None
    product_name: str | None = None
    is_active: bool | None = None


class FPCodeResponse(BaseModel):
    id: uuid.UUID
    fp_code: str
    sample_code: str | None
    product_name: str | None
    is_active: bool

    class Config:
        from_attributes = True


# --- Product Spec ---

class ProductSpecDetailCreate(BaseModel):
    factory_param_id: str | None = None
    factory_spec_type: str | None = None
    factory_spec_range_from: str | None = None
    factory_spec_range_to: str | None = None
    marketing_param_id: str | None = None
    marketing_spec_type: str | None = None
    marketing_spec_range_from: str | None = None
    marketing_spec_range_to: str | None = None
    test_method: str | None = None


class ProductSpecDetailResponse(BaseModel):
    id: uuid.UUID
    factory_param_id: str | None
    factory_spec_type: str | None
    factory_spec_range_from: str | None
    factory_spec_range_to: str | None
    marketing_param_id: str | None
    marketing_spec_type: str | None
    marketing_spec_range_from: str | None
    marketing_spec_range_to: str | None
    test_method: str | None

    class Config:
        from_attributes = True


class ProductSpecCreateRequest(BaseModel):
    fp_id: str | None = None
    factory_spec_param_id: str | None = None
    marketing_spec_param_id: str | None = None
    shelf_life: int | None = None
    detail_lines: list[ProductSpecDetailCreate] = []


class ProductSpecResponse(BaseModel):
    id: uuid.UUID
    fp_id: str | None
    factory_spec_param_id: str | None
    marketing_spec_param_id: str | None
    shelf_life: int | None
    is_active: bool
    detail_lines: list[ProductSpecDetailResponse] = []

    class Config:
        from_attributes = True


# --- Batch Raw Material Param ---

class BatchRMParamCreate(BaseModel):
    raw_material_id: str | None = None
    parameter_id: str | None = None
    parameter_name: str | None = None
    parameter_value: str | None = None


class BatchRMParamResponse(BaseModel):
    id: uuid.UUID
    batch_id: uuid.UUID
    raw_material_id: str | None
    parameter_id: str | None
    parameter_name: str | None
    parameter_value: str | None

    class Config:
        from_attributes = True


# --- Batch Sample Test ---

class BatchSampleTestCreate(BaseModel):
    sop_id: uuid.UUID | None = None
    product_id: str | None = None
    sample_name: str | None = None
    sample_time: str | None = None
    parameter_id: str | None = None
    parameter_name: str | None = None
    parameter_value: str | None = None
    parameter_unit: str | None = None


class BatchSampleTestResponse(BaseModel):
    id: uuid.UUID
    batch_id: uuid.UUID
    sop_id: uuid.UUID | None
    product_id: str | None
    sample_name: str | None
    sample_time: str | None
    parameter_id: str | None
    parameter_name: str | None
    parameter_value: str | None
    parameter_unit: str | None

    class Config:
        from_attributes = True


# --- MS Batch Detail ---

class MSBatchDetailCreate(BaseModel):
    batch_no: str | None = None
    batch_date: date | None = None
    description: str | None = None
    # Reaction stage inputs
    sa_qty: Decimal | None = None
    methanol_qty: Decimal | None = None
    sulphuric_acid_qty: Decimal | None = None
    reaction_water_qty: Decimal | None = None
    reaction_total_input: Decimal | None = None
    crude_ms: Decimal | None = None
    reaction_method: str | None = None
    spent_acid: Decimal | None = None
    reaction_water_output: Decimal | None = None
    cms_from_water: Decimal | None = None
    sample_cms: Decimal | None = None
    reaction_total_output: Decimal | None = None
    reaction_loss: Decimal | None = None
    reaction_loss_pct: Decimal | None = None
    # Acid Wash stage
    aw_crude_cms: Decimal | None = None
    aw_cms_from_rbm: Decimal | None = None
    aw_from_sample: Decimal | None = None
    aw_colour_cms: Decimal | None = None
    aw_ammonia: Decimal | None = None
    aw_water: Decimal | None = None
    aw_total_input: Decimal | None = None
    aw_washed_cms: Decimal | None = None
    aw_emulsion: Decimal | None = None
    aw_water_output: Decimal | None = None
    aw_total_output: Decimal | None = None
    aw_loss: Decimal | None = None
    aw_loss_ms: Decimal | None = None
    aw_gain_in_water: Decimal | None = None
    aw_exp_per_rsa: Decimal | None = None
    aw_operational_loss: Decimal | None = None
    aw_per_ms_loss: Decimal | None = None
    # Caustic Wash stage
    cw_crude_cms: Decimal | None = None
    cw_caustic: Decimal | None = None
    cw_water: Decimal | None = None
    cw_total_input: Decimal | None = None
    cw_washed_cms: Decimal | None = None
    cw_emulsion: Decimal | None = None
    cw_water_output: Decimal | None = None
    cw_total_output: Decimal | None = None
    cw_loss: Decimal | None = None
    cw_loss_in_ms: Decimal | None = None
    cw_gain_in_water: Decimal | None = None
    cw_exp_per_rsa: Decimal | None = None
    cw_operational_loss: Decimal | None = None
    cw_per_ms_loss: Decimal | None = None
    # Final Wash stage
    fw_crude_cms: Decimal | None = None
    fw_water: Decimal | None = None
    fw_total_input: Decimal | None = None
    fw_washed_cms: Decimal | None = None
    fw_emulsion: Decimal | None = None
    fw_water_output: Decimal | None = None
    fw_total_output: Decimal | None = None
    fw_loss: Decimal | None = None
    fw_loss_in_ms: Decimal | None = None
    fw_gain_in_water: Decimal | None = None
    fw_operational_loss: Decimal | None = None
    fw_per_ms_loss: Decimal | None = None
    # Distillation stage
    dist_cms: Decimal | None = None
    dist_distilled_ms: Decimal | None = None
    dist_coloured_ms: Decimal | None = None
    dist_trap_ms: Decimal | None = None
    dist_sludge: Decimal | None = None
    dist_total_output: Decimal | None = None
    dist_loss: Decimal | None = None
    dist_ms_loss: Decimal | None = None
    dist_yield_pct: Decimal | None = None
    # Summary
    actual_rsa_recovered: Decimal | None = None
    avg_rsa: Decimal | None = None
    pit_cms_avg: Decimal | None = None
    yield_with_rsa: Decimal | None = None


class MSBatchDetailResponse(BaseModel):
    id: uuid.UUID
    batch_id: uuid.UUID
    batch_no: str | None
    batch_date: date | None
    description: str | None
    # Reaction stage inputs
    sa_qty: Decimal | None
    methanol_qty: Decimal | None
    sulphuric_acid_qty: Decimal | None
    reaction_water_qty: Decimal | None
    reaction_total_input: Decimal | None
    crude_ms: Decimal | None
    reaction_method: str | None
    spent_acid: Decimal | None
    reaction_water_output: Decimal | None
    cms_from_water: Decimal | None
    sample_cms: Decimal | None
    reaction_total_output: Decimal | None
    reaction_loss: Decimal | None
    reaction_loss_pct: Decimal | None
    # Acid Wash stage
    aw_crude_cms: Decimal | None
    aw_cms_from_rbm: Decimal | None
    aw_from_sample: Decimal | None
    aw_colour_cms: Decimal | None
    aw_ammonia: Decimal | None
    aw_water: Decimal | None
    aw_total_input: Decimal | None
    aw_washed_cms: Decimal | None
    aw_emulsion: Decimal | None
    aw_water_output: Decimal | None
    aw_total_output: Decimal | None
    aw_loss: Decimal | None
    aw_loss_ms: Decimal | None
    aw_gain_in_water: Decimal | None
    aw_exp_per_rsa: Decimal | None
    aw_operational_loss: Decimal | None
    aw_per_ms_loss: Decimal | None
    # Caustic Wash stage
    cw_crude_cms: Decimal | None
    cw_caustic: Decimal | None
    cw_water: Decimal | None
    cw_total_input: Decimal | None
    cw_washed_cms: Decimal | None
    cw_emulsion: Decimal | None
    cw_water_output: Decimal | None
    cw_total_output: Decimal | None
    cw_loss: Decimal | None
    cw_loss_in_ms: Decimal | None
    cw_gain_in_water: Decimal | None
    cw_exp_per_rsa: Decimal | None
    cw_operational_loss: Decimal | None
    cw_per_ms_loss: Decimal | None
    # Final Wash stage
    fw_crude_cms: Decimal | None
    fw_water: Decimal | None
    fw_total_input: Decimal | None
    fw_washed_cms: Decimal | None
    fw_emulsion: Decimal | None
    fw_water_output: Decimal | None
    fw_total_output: Decimal | None
    fw_loss: Decimal | None
    fw_loss_in_ms: Decimal | None
    fw_gain_in_water: Decimal | None
    fw_operational_loss: Decimal | None
    fw_per_ms_loss: Decimal | None
    # Distillation stage
    dist_cms: Decimal | None
    dist_distilled_ms: Decimal | None
    dist_coloured_ms: Decimal | None
    dist_trap_ms: Decimal | None
    dist_sludge: Decimal | None
    dist_total_output: Decimal | None
    dist_loss: Decimal | None
    dist_ms_loss: Decimal | None
    dist_yield_pct: Decimal | None
    # Summary
    actual_rsa_recovered: Decimal | None
    avg_rsa: Decimal | None
    pit_cms_avg: Decimal | None
    yield_with_rsa: Decimal | None

    class Config:
        from_attributes = True


# --- Requisition Slip ---

class RequisitionSlipItemCreate(BaseModel):
    raw_material_name: str
    raw_material_id: str | None = None
    required_qty: Decimal
    unit: str | None = None


class RequisitionSlipCreate(BaseModel):
    batch_id: uuid.UUID
    recipe_id: uuid.UUID | None = None
    remarks: str | None = None
    items: list[RequisitionSlipItemCreate] = []


class RequisitionSlipItemResponse(BaseModel):
    id: uuid.UUID
    raw_material_name: str
    raw_material_id: str | None
    required_qty: Decimal
    issued_qty: Decimal | None
    unit: str | None

    class Config:
        from_attributes = True


class RequisitionSlipResponse(BaseModel):
    id: uuid.UUID
    slip_no: str
    batch_id: uuid.UUID
    recipe_id: uuid.UUID | None
    status: str
    slip_date: date
    remarks: str | None
    acknowledged_by: uuid.UUID | None
    acknowledged_at: datetime | None
    items: list[RequisitionSlipItemResponse] = []
    created_at: datetime
    created_by: uuid.UUID | None

    class Config:
        from_attributes = True


class RequisitionSlipListResponse(BaseModel):
    items: list[RequisitionSlipResponse]
    total: int
    page: int
    page_size: int


# --- Material Issue ---

class MaterialIssueItemCreate(BaseModel):
    raw_material_name: str
    raw_material_id: str | None = None
    issued_qty: Decimal
    unit: str | None = None
    ar_number: str | None = None


class MaterialIssueCreate(BaseModel):
    slip_id: uuid.UUID
    batch_id: uuid.UUID
    godown_id: uuid.UUID | None = None
    remarks: str | None = None
    items: list[MaterialIssueItemCreate] = []


class MaterialIssueItemResponse(BaseModel):
    id: uuid.UUID
    raw_material_name: str
    raw_material_id: str | None
    issued_qty: Decimal
    unit: str | None
    ar_number: str | None

    class Config:
        from_attributes = True


class MaterialIssueResponse(BaseModel):
    id: uuid.UUID
    issue_no: str
    slip_id: uuid.UUID
    batch_id: uuid.UUID
    issue_date: date
    status: str
    godown_id: uuid.UUID | None
    remarks: str | None
    issued_by: uuid.UUID | None
    confirmed_at: datetime | None
    items: list[MaterialIssueItemResponse] = []
    created_at: datetime
    created_by: uuid.UUID | None

    class Config:
        from_attributes = True


class MaterialIssueListResponse(BaseModel):
    items: list[MaterialIssueResponse]
    total: int
    page: int
    page_size: int
