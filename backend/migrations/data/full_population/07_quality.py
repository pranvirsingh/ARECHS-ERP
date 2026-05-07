"""
07 — QC module population.

Sources:
  ERP.Mst_ParameterRMCPL (391) -> qc_parameter
  ERP.Mst_RawMaterialSpec (361) -> qc_raw_material_spec
  ERP.Mst_RawMaterialSpecParameters (2124) -> qc_raw_material_spec_detail
  ERP.t_QualityControl (768) + t_QualityControlItems (772) -> qc_batch_test
  rmcpl.CustComplaint_Backup (352) -> qc_customer_complaint
  ERP.Mst_SpecialInstruction (29) -> qc_special_instruction
"""
import asyncio
import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from _common import (
    fetch_legacy, lookup_admin, lookup_orgs, pg_engine, pg_sessionmaker, sbool,
    sd, sdate, sint, ss,
)


async def seed_parameters(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== QC Parameters ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM qc_parameter"))
    if r.scalar() > 0:
        print("  already seeded")
        return
    org_id = orgs["RMCPL"]
    rows = fetch_legacy("ERP", """
        SELECT ParaName, ParaUnit, TestMethod FROM Mst_ParameterRMCPL
        WHERE ParaName IS NOT NULL
    """)
    count = 0
    seen = set()
    for row in rows:
        name = ss(row.get("ParaName"), 255)
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO qc_parameter (id, parameter_name, parameter_unit, test_method,
                        is_text_value, is_active, org_node_id, created_by)
                    VALUES (:id, :n, :u, :tm, false, true, :org, :admin)
                """), {
                    "id": str(uuid.uuid4()),
                    "n": name,
                    "u": ss(row.get("ParaUnit"), 50),
                    "tm": ss(row.get("TestMethod"), 255),
                    "org": org_id,
                    "admin": admin_id,
                })
            count += 1
        except Exception:
            pass
    await pg.commit()
    print(f"  inserted {count}")


async def seed_raw_material_specs(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== RM Specs ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM qc_raw_material_spec"))
    if r.scalar() > 0:
        print("  already seeded")
        return
    org_id = orgs["RMCPL"]
    rows = fetch_legacy("ERP", """
        SELECT RawMaterialSpecID, RawMaterialID, CASNumber, RetestPeriod,
               ExpiryPeriod, VendorName, IsQAApproved
        FROM Mst_RawMaterialSpec
    """)
    count = 0
    for row in rows:
        rmid = ss(row.get("RawMaterialID"), 50)
        if not rmid:
            continue
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO qc_raw_material_spec (
                        id, org_node_id, raw_material_id, raw_material_name,
                        shelf_life_months, is_active, legacy_rm_spec_id, created_by
                    ) VALUES (
                        :id, :org, :rmid, :name, :shelf, true, :legacy, :u
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "rmid": rmid,
                    "name": ss(row.get("VendorName"), 255),
                    "shelf": sint(row.get("ExpiryPeriod")),
                    "legacy": sint(row.get("RawMaterialSpecID")),
                    "u": admin_id,
                })
            count += 1
        except Exception:
            pass
    await pg.commit()
    print(f"  inserted {count}")


async def seed_special_instructions(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== Special Instructions ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM qc_special_instruction"))
    if r.scalar() > 0:
        print("  already seeded")
        return
    org_id = orgs["RMCPL"]
    rows = fetch_legacy("ERP", "SELECT * FROM Mst_SpecialInstruction")
    count = 0
    for row in rows:
        name = ss(row.get("SPECIAL_INSTRUCTION") or row.get("Instruction") or row.get("SpecialInstruction"))
        if not name:
            continue
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO qc_special_instruction (id, instruction_text, is_active, org_node_id, created_by)
                    VALUES (:id, :n, true, :org, :u)
                """), {"id": str(uuid.uuid4()), "n": name, "org": org_id, "u": admin_id})
            count += 1
        except Exception as e:
            if count < 3:
                print(f"    err: {str(e)[:80]}")
    await pg.commit()
    print(f"  inserted {count}")


async def seed_customer_complaints(pg: AsyncSession, orgs: dict, admin_id: str):
    """rmcpl.CustComplaint_Backup (352 rows) has actual complaint history."""
    print("\n=== Customer Complaints ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM qc_customer_complaint"))
    if r.scalar() > 50:
        print(f"  already have {r.scalar()}, skipping")
        return
    org_id = orgs["RMCPL"]
    rows = fetch_legacy("rmcpl", "SELECT TOP 500 * FROM CustComplaint_Backup")
    print(f"  fetched {len(rows)} legacy complaints")
    count = 0
    for row in rows:
        cust = ss(row.get("CustomerName") or row.get("CustName") or row.get("Customer"), 255)
        if not cust:
            continue
        desc = ss(row.get("Complaint") or row.get("ComplaintDescription") or row.get("Description"))
        cdate = sdate(row.get("ComplaintDate") or row.get("Date") or row.get("InsertedDate"))
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO qc_customer_complaint (
                        id, org_node_id, customer_name, complaint_description,
                        complaint_date, status, created_by
                    ) VALUES (
                        :id, :org, :cust, :desc, :d, 'open', :u
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "cust": cust,
                    "desc": desc,
                    "d": cdate,
                    "u": admin_id,
                })
            count += 1
        except Exception:
            pass
    await pg.commit()
    print(f"  inserted {count}")


async def seed_quality_inspections(pg: AsyncSession, orgs: dict, admin_id: str):
    """t_QualityControl is incoming-material QC tied to GRN, so the
    correct target is proc_quality_inspection."""
    print("\n=== Quality Inspections (proc_quality_inspection) ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM proc_quality_inspection"))
    if r.scalar() > 0:
        print("  already have inspections")
        return
    org_id = orgs["RMCPL"]
    rows = fetch_legacy("ERP", """
        SELECT QualityControlID, IMINumber, QualityApproval, Department,
               ApprovedBy, Remarks, InsertedDate
        FROM t_QualityControl WHERE IMINumber IS NOT NULL
    """)
    print(f"  fetched {len(rows)} QC rows")
    count = 0
    for row in rows:
        imi = ss(row.get("IMINumber"), 100)
        if not imi:
            continue
        try:
            async with pg.begin_nested():
                await pg.execute(text("""
                    INSERT INTO proc_quality_inspection (
                        id, org_node_id, imi_number, quality_approval,
                        department, approved_by, remarks, legacy_qc_id, created_by
                    ) VALUES (
                        :id, :org, :imi, :qa, :dept, :ab, :rem, :legacy, :u
                    )
                """), {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "imi": imi,
                    "qa": ss(row.get("QualityApproval"), 50),
                    "dept": ss(row.get("Department"), 255),
                    "ab": ss(row.get("ApprovedBy"), 255),
                    "rem": ss(row.get("Remarks")),
                    "legacy": sint(row.get("QualityControlID")),
                    "u": admin_id,
                })
            count += 1
        except Exception as e:
            if count < 3:
                print(f"    err: {str(e)[:80]}")
    await pg.commit()
    print(f"  inserted {count}")


async def main():
    engine = pg_engine()
    Session = pg_sessionmaker(engine)
    async with Session() as pg:
        orgs = await lookup_orgs(pg)
        admin_id = await lookup_admin(pg)

        await seed_parameters(pg, orgs, admin_id)
        await seed_raw_material_specs(pg, orgs, admin_id)
        await seed_special_instructions(pg, orgs, admin_id)
        await seed_customer_complaints(pg, orgs, admin_id)
        await seed_quality_inspections(pg, orgs, admin_id)

        for t in ("qc_parameter", "qc_raw_material_spec", "qc_special_instruction",
                  "qc_customer_complaint", "proc_quality_inspection"):
            r = await pg.execute(text(f"SELECT COUNT(*) FROM {t}"))
            print(f"  {t:26s}: {r.scalar()}")

    await engine.dispose()
    print("\n=== 07 done ===")


if __name__ == "__main__":
    asyncio.run(main())
