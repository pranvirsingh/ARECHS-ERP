"""
Migrate quality specification data from Alpha ERP into qc_parameter,
qc_specification, and qc_specification_parameter.

Source: Alpha ERP SQL Server (203.115.112.61:1433)

Mapping:
  Mst_Parameter -> qc_parameter
    PARAMETER_ID -> (generate UUID, store old ID in mapping)
    PARAMETER_NAME -> parameter_name
    PARAMETER_UNIT -> parameter_unit
    PARAMTER_TEXT_METHOD -> test_method
    PARAMTER_VALUE_CONTAINING -> is_text_value

  t_ProductSpecification -> qc_specification (spec_type='factory')
    PROD_SPECIFICATION_ID -> (generate UUID)
    FP_CODE -> fp_code (lookup via t_ProductRecipe)
    SHELF_LIFE_INMONTH -> shelf_life_months
    SPECIAL_INSTRUCTION_ID -> special_instructions

  t_FactorySpecifications -> qc_specification_parameter
    PROD_SPECIFICATION_ID -> specification_id (via mapping)
    PARAMETER_ID -> parameter_id (via mapping)
    RANGE_FROM -> range_from
    RANGE_TO -> range_to
    RANGE_RULE -> range_rule
    FACTORY_SPECIFICATIONS_TEXTBOX -> text_value

  t_MarketingSpecifications -> qc_specification (spec_type='marketing') + qc_specification_parameter
  t_RawMaterialSpecifications -> qc_specification (spec_type='raw_material') + qc_specification_parameter
  t_RawFactorySpecifications -> qc_specification_parameter (linked to raw_material specs)

Run: python -m backend.migrations.data.015_quality_specifications
"""

import asyncio
import logging
import os
import uuid
from typing import Any

import pyodbc
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

logger = logging.getLogger(__name__)


def safe_str(val, max_len: int = 255) -> str | None:
    if val is None:
        return None
    s = str(val).strip()
    return s[:max_len] if s else None


def safe_bool(val) -> bool:
    if val is None:
        return False
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in ("1", "true", "yes", "y")


def safe_int(val) -> int | None:
    if val is None:
        return None
    try:
        return int(val)
    except (ValueError, TypeError):
        return None


# ---------------------------------------------------------------------------
# Extract parameters
# ---------------------------------------------------------------------------

def extract_parameters(cursor) -> tuple[list[dict[str, Any]], dict[int, str]]:
    """Extract Mst_Parameter. Returns (params_list, old_id->new_uuid mapping)."""
    params: list[dict[str, Any]] = []
    id_map: dict[int, str] = {}

    cursor.execute("""
        SELECT PARAMETER_ID, PARAMETER_NAME, PARAMETER_UNIT,
               PARAMTER_TEXT_METHOD, PARAMTER_VALUE_CONTAINING
        FROM Mst_Parameter
        WHERE ISNULL(PARAMETER_NAME, '') <> ''
        ORDER BY PARAMETER_ID
    """)

    for row in cursor.fetchall():
        new_id = str(uuid.uuid4())
        id_map[row.PARAMETER_ID] = new_id
        params.append({
            "id": new_id,
            "parameter_name": safe_str(row.PARAMETER_NAME) or "Unknown Parameter",
            "parameter_unit": safe_str(row.PARAMETER_UNIT, 50),
            "test_method": safe_str(row.PARAMTER_TEXT_METHOD),
            "is_text_value": safe_bool(row.PARAMTER_VALUE_CONTAINING),
            "is_active": True,
        })

    logger.info("Extracted %d parameters", len(params))
    return params, id_map


# ---------------------------------------------------------------------------
# Extract specifications (factory, marketing, raw_material)
# ---------------------------------------------------------------------------

def extract_factory_specifications(
    cursor, param_id_map: dict[int, str]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[int, str]]:
    """Extract t_ProductSpecification + t_FactorySpecifications."""
    specs: list[dict[str, Any]] = []
    spec_params: list[dict[str, Any]] = []
    spec_id_map: dict[int, str] = {}

    # Load special instructions lookup
    instructions_map: dict[int, str] = {}
    try:
        cursor.execute("SELECT SpecialInstructionID, SpecialInstruction FROM Mst_SpecialInstructions")
        for row in cursor.fetchall():
            instructions_map[row.SpecialInstructionID] = (row.SpecialInstruction or "").strip()
    except Exception:
        logger.warning("Could not load Mst_SpecialInstructions")

    # Load FP code lookup
    fp_code_map: dict[int, str] = {}
    try:
        cursor.execute("SELECT ProductRecipeID, FP_CODE FROM t_ProductRecipe")
        for row in cursor.fetchall():
            fp_code_map[row.ProductRecipeID] = (row.FP_CODE or "").strip()
    except Exception:
        logger.warning("Could not load t_ProductRecipe for FP codes")

    # Extract product specifications
    cursor.execute("""
        SELECT PROD_SPECIFICATION_ID, PRODUCT_RECIPE_ID,
               SHELF_LIFE_INMONTH, SPECIAL_INSTRUCTION_ID
        FROM t_ProductSpecification
        ORDER BY PROD_SPECIFICATION_ID
    """)

    for row in cursor.fetchall():
        new_id = str(uuid.uuid4())
        spec_id_map[row.PROD_SPECIFICATION_ID] = new_id

        fp_code = fp_code_map.get(row.PRODUCT_RECIPE_ID)
        special_instructions = instructions_map.get(row.SPECIAL_INSTRUCTION_ID)

        specs.append({
            "id": new_id,
            "fp_code": safe_str(fp_code, 20),
            "spec_type": "factory",
            "shelf_life_months": safe_int(row.SHELF_LIFE_INMONTH),
            "special_instructions": safe_str(special_instructions, 5000),
            "is_active": True,
        })

    logger.info("Extracted %d factory specifications", len(specs))

    # Extract factory specification parameters
    cursor.execute("""
        SELECT PROD_SPECIFICATION_ID, PARAMETER_ID,
               RANGE_FROM, RANGE_TO, RANGE_RULE,
               FACTORY_SPECIFICATIONS_TEXTBOX
        FROM t_FactorySpecifications
        ORDER BY PROD_SPECIFICATION_ID, PARAMETER_ID
    """)

    for row in cursor.fetchall():
        spec_uuid = spec_id_map.get(row.PROD_SPECIFICATION_ID)
        param_uuid = param_id_map.get(row.PARAMETER_ID)
        if not spec_uuid or not param_uuid:
            continue

        spec_params.append({
            "id": str(uuid.uuid4()),
            "specification_id": spec_uuid,
            "parameter_id": param_uuid,
            "range_from": safe_str(row.RANGE_FROM, 50),
            "range_to": safe_str(row.RANGE_TO, 50),
            "range_rule": safe_str(row.RANGE_RULE, 20),
            "text_value": safe_str(row.FACTORY_SPECIFICATIONS_TEXTBOX, 500),
        })

    logger.info("Extracted %d factory specification parameters", len(spec_params))
    return specs, spec_params, spec_id_map


def extract_marketing_specifications(
    cursor, param_id_map: dict[int, str]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Extract t_MarketingSpecifications as spec_type='marketing'."""
    specs: list[dict[str, Any]] = []
    spec_params: list[dict[str, Any]] = []

    try:
        cursor.execute("""
            SELECT DISTINCT PROD_SPECIFICATION_ID
            FROM t_MarketingSpecifications
            ORDER BY PROD_SPECIFICATION_ID
        """)
        mkt_spec_ids = [row.PROD_SPECIFICATION_ID for row in cursor.fetchall()]
    except Exception:
        logger.warning("Could not read t_MarketingSpecifications")
        return specs, spec_params

    mkt_spec_id_map: dict[int, str] = {}
    for old_id in mkt_spec_ids:
        new_id = str(uuid.uuid4())
        mkt_spec_id_map[old_id] = new_id
        specs.append({
            "id": new_id,
            "fp_code": None,
            "spec_type": "marketing",
            "shelf_life_months": None,
            "special_instructions": None,
            "is_active": True,
        })

    cursor.execute("""
        SELECT PROD_SPECIFICATION_ID, PARAMETER_ID,
               RANGE_FROM, RANGE_TO, RANGE_RULE,
               MARKETING_SPECIFICATIONS_TEXTBOX
        FROM t_MarketingSpecifications
        ORDER BY PROD_SPECIFICATION_ID, PARAMETER_ID
    """)

    for row in cursor.fetchall():
        spec_uuid = mkt_spec_id_map.get(row.PROD_SPECIFICATION_ID)
        param_uuid = param_id_map.get(row.PARAMETER_ID)
        if not spec_uuid or not param_uuid:
            continue

        spec_params.append({
            "id": str(uuid.uuid4()),
            "specification_id": spec_uuid,
            "parameter_id": param_uuid,
            "range_from": safe_str(row.RANGE_FROM, 50),
            "range_to": safe_str(row.RANGE_TO, 50),
            "range_rule": safe_str(row.RANGE_RULE, 20),
            "text_value": safe_str(row.MARKETING_SPECIFICATIONS_TEXTBOX, 500),
        })

    logger.info("Extracted %d marketing specs, %d params", len(specs), len(spec_params))
    return specs, spec_params


def extract_raw_material_specifications(
    cursor, param_id_map: dict[int, str]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Extract t_RawMaterialSpecifications + t_RawFactorySpecifications."""
    specs: list[dict[str, Any]] = []
    spec_params: list[dict[str, Any]] = []

    try:
        cursor.execute("""
            SELECT DISTINCT RAW_SPECIFICATION_ID
            FROM t_RawFactorySpecifications
            ORDER BY RAW_SPECIFICATION_ID
        """)
        raw_spec_ids = [row.RAW_SPECIFICATION_ID for row in cursor.fetchall()]
    except Exception:
        logger.warning("Could not read t_RawFactorySpecifications")
        return specs, spec_params

    raw_spec_id_map: dict[int, str] = {}
    for old_id in raw_spec_ids:
        new_id = str(uuid.uuid4())
        raw_spec_id_map[old_id] = new_id
        specs.append({
            "id": new_id,
            "fp_code": None,
            "spec_type": "raw_material",
            "shelf_life_months": None,
            "special_instructions": None,
            "is_active": True,
        })

    cursor.execute("""
        SELECT RAW_SPECIFICATION_ID, PARAMETER_ID,
               RANGE_FROM, RANGE_TO, RANGE_RULE,
               RAW_FACTORY_SPECIFICATIONS_TEXTBOX
        FROM t_RawFactorySpecifications
        ORDER BY RAW_SPECIFICATION_ID, PARAMETER_ID
    """)

    for row in cursor.fetchall():
        spec_uuid = raw_spec_id_map.get(row.RAW_SPECIFICATION_ID)
        param_uuid = param_id_map.get(row.PARAMETER_ID)
        if not spec_uuid or not param_uuid:
            continue

        spec_params.append({
            "id": str(uuid.uuid4()),
            "specification_id": spec_uuid,
            "parameter_id": param_uuid,
            "range_from": safe_str(row.RANGE_FROM, 50),
            "range_to": safe_str(row.RANGE_TO, 50),
            "range_rule": safe_str(row.RANGE_RULE, 20),
            "text_value": safe_str(row.RAW_FACTORY_SPECIFICATIONS_TEXTBOX, 500),
        })

    logger.info("Extracted %d raw material specs, %d params", len(specs), len(spec_params))
    return specs, spec_params


# ---------------------------------------------------------------------------
# Load into target
# ---------------------------------------------------------------------------

async def load_specifications(
    target_db_url: str,
    parameters: list[dict[str, Any]],
    specifications: list[dict[str, Any]],
    spec_parameters: list[dict[str, Any]],
    org_node_id: uuid.UUID,
    system_user_id: uuid.UUID,
) -> dict[str, int]:
    """Insert parameters, specifications, and spec parameters."""
    engine = create_async_engine(target_db_url)
    async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    stats = {"parameters": 0, "specifications": 0, "spec_parameters": 0, "errors": 0}

    async with async_session() as session:
        # Insert parameters
        for param in parameters:
            try:
                await session.execute(
                    text("""
                        INSERT INTO qc_parameter (
                            id, org_node_id, parameter_name, parameter_unit,
                            test_method, is_text_value, is_active,
                            created_by, created_at, updated_at
                        ) VALUES (
                            :id, :org_node_id, :parameter_name, :parameter_unit,
                            :test_method, :is_text_value, :is_active,
                            :created_by, NOW(), NOW()
                        )
                    """),
                    {
                        **param,
                        "org_node_id": str(org_node_id),
                        "created_by": str(system_user_id),
                    },
                )
                stats["parameters"] += 1
            except Exception:
                logger.exception("Failed to insert parameter %s", param["parameter_name"])
                stats["errors"] += 1

        # Insert specifications
        for spec in specifications:
            try:
                await session.execute(
                    text("""
                        INSERT INTO qc_specification (
                            id, org_node_id, fp_code, spec_type,
                            shelf_life_months, special_instructions,
                            is_active, created_by, created_at, updated_at
                        ) VALUES (
                            :id, :org_node_id, :fp_code, :spec_type,
                            :shelf_life_months, :special_instructions,
                            :is_active, :created_by, NOW(), NOW()
                        )
                    """),
                    {
                        **spec,
                        "org_node_id": str(org_node_id),
                        "created_by": str(system_user_id),
                    },
                )
                stats["specifications"] += 1
            except Exception:
                logger.exception("Failed to insert specification %s", spec["id"])
                stats["errors"] += 1

        # Insert specification parameters
        for sp in spec_parameters:
            try:
                await session.execute(
                    text("""
                        INSERT INTO qc_specification_parameter (
                            id, specification_id, parameter_id,
                            range_from, range_to, range_rule, text_value,
                            created_by, created_at, updated_at
                        ) VALUES (
                            :id, :specification_id, :parameter_id,
                            :range_from, :range_to, :range_rule, :text_value,
                            :created_by, NOW(), NOW()
                        )
                    """),
                    {
                        **sp,
                        "created_by": str(system_user_id),
                    },
                )
                stats["spec_parameters"] += 1
            except Exception:
                logger.exception("Failed to insert spec parameter %s", sp["id"])
                stats["errors"] += 1

        await session.commit()

    await engine.dispose()
    return stats


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    alpha_conn_str = os.environ.get("ALPHA_ERP_CONN_STR", "")
    target_db_url = os.environ.get("DATABASE_URL", "")
    org_node_id = uuid.UUID(
        os.environ.get("MIGRATION_ORG_NODE_ID", "00000000-0000-0000-0000-000000000001")
    )
    system_user_id = uuid.UUID(
        os.environ.get("MIGRATION_USER_ID", "00000000-0000-0000-0000-000000000001")
    )

    logger.info("=== Quality Specifications Migration ===")

    if not alpha_conn_str:
        logger.error("ALPHA_ERP_CONN_STR not set. Cannot proceed.")
        return
    if not target_db_url:
        logger.error("DATABASE_URL not set. Cannot proceed.")
        return

    conn = pyodbc.connect(alpha_conn_str)
    cursor = conn.cursor()

    # Extract all data
    parameters, param_id_map = extract_parameters(cursor)

    factory_specs, factory_params, factory_spec_id_map = extract_factory_specifications(
        cursor, param_id_map
    )
    mkt_specs, mkt_params = extract_marketing_specifications(cursor, param_id_map)
    raw_specs, raw_params = extract_raw_material_specifications(cursor, param_id_map)

    cursor.close()
    conn.close()

    all_specs = factory_specs + mkt_specs + raw_specs
    all_spec_params = factory_params + mkt_params + raw_params

    logger.info(
        "Total: %d parameters, %d specifications, %d spec parameters",
        len(parameters), len(all_specs), len(all_spec_params),
    )

    if not parameters and not all_specs:
        logger.warning("No data to migrate. Exiting.")
        return

    stats = await load_specifications(
        target_db_url, parameters, all_specs, all_spec_params,
        org_node_id, system_user_id,
    )

    logger.info("=== Migration Complete ===")
    logger.info("  Parameters:      %d", stats["parameters"])
    logger.info("  Specifications:  %d", stats["specifications"])
    logger.info("  Spec parameters: %d", stats["spec_parameters"])
    logger.info("  Errors:          %d", stats["errors"])


if __name__ == "__main__":
    asyncio.run(main())
