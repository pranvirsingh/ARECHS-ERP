"""Tier 2 master data migration: admin masters, geo, production, quality, inventory.

Sources:
  - ERP (Alpha ERP): Mst_Designations, Mst_Grades, Mst_Department, Mst_Reactors,
    Mst_MSReactors, Mst_SOPRawMaterials, Mst_SpecialInstruction, Mst_Projects,
    t_NatureOfComplaints, Mst_IndentTypes, Mst_Countries, Mst_States, Mst_Districts,
    Mst_Allowance, Mst_LeaveConfig, t_Holidays
  - rmcpl (Old ERP): RMCPL_DIVISION_MASTER, RMCPL_INDUSTRY_MASTER, RMCPL_AREA_MASTER,
    MST_FPCode, Transporter_Master

Targets: adm_designation, adm_grade, adm_department, adm_division, adm_industry,
  adm_area, prod_reactor, prod_sop_raw_material, qc_special_instruction, qc_rd_project,
  qc_nature_of_complaint, inv_indent_type, country, state, district, hr_salary_head,
  hr_leave_type, hr_holiday, prod_fp_code, transporter (delta)

Idempotent: checks count before inserting.
"""
import asyncio
import uuid

from _common import (
    fetch_legacy, mssql_conn, pg_engine, pg_sessionmaker,
    ss, sd, sdate, sbool, sint, lookup_orgs, lookup_admin,
)
from sqlalchemy import text


async def run(dry_run=False):
    engine = pg_engine()
    Session = pg_sessionmaker(engine)

    async with Session() as pg:
        orgs = await lookup_orgs(pg)
        admin_uid = await lookup_admin(pg)
        # Default org is RMCPL (first company)
        rmcpl_org = orgs.get("RMCPL") or list(orgs.values())[0]

        # ── Helper ──
        async def insert_if_empty(table: str, rows: list[dict], label: str):
            r = await pg.execute(text(f"SELECT COUNT(*) FROM {table}"))
            cnt = r.scalar()
            if cnt > 0:
                print(f"  SKIP {label}: {table} already has {cnt} rows")
                return 0
            if not rows:
                print(f"  SKIP {label}: no source rows")
                return 0
            if dry_run:
                print(f"  DRY RUN {label}: would insert {len(rows)} into {table}")
                return 0
            inserted = 0
            for row in rows:
                try:
                    async with pg.begin_nested():
                        cols = ", ".join(row.keys())
                        placeholders = ", ".join(f":{k}" for k in row.keys())
                        await pg.execute(
                            text(f"INSERT INTO {table} ({cols}) VALUES ({placeholders})"),
                            row,
                        )
                        inserted += 1
                except Exception as e:
                    print(f"    ERR {label} row: {e}")
            await pg.commit()
            print(f"  OK {label}: {inserted}/{len(rows)} into {table}")
            return inserted

        # ══════════════════════════════════════════════════════
        # 1. GEO: Countries -> States -> Districts
        # ══════════════════════════════════════════════════════
        print("\n=== GEO TABLES ===")

        # Countries
        legacy_countries = fetch_legacy("ERP", "SELECT COUNTRY_ID, COUNTRY_NAME FROM Mst_Countries WHERE COUNTRY_NAME != 'hack' ORDER BY COUNTRY_ID")
        country_rows = []
        country_id_map = {}  # legacy COUNTRY_ID -> new UUID
        for c in legacy_countries:
            uid = str(uuid.uuid4())
            country_id_map[c["COUNTRY_ID"]] = uid
            country_rows.append({
                "id": uid,
                "name": ss(c["COUNTRY_NAME"], 100),
                "code": None,
            })
        await insert_if_empty("country", country_rows, "Countries")

        # If countries already existed, rebuild the map
        if not country_rows or country_id_map:
            r = await pg.execute(text("SELECT id, name FROM country"))
            existing = {row[1]: str(row[0]) for row in r.fetchall()}
            # re-map using names
            for c in legacy_countries:
                name = ss(c["COUNTRY_NAME"], 100)
                if name in existing:
                    country_id_map[c["COUNTRY_ID"]] = existing[name]

        # States
        legacy_states = fetch_legacy("ERP", "SELECT STATE_ID, COUNTRY_ID, STATE_NAME FROM Mst_States ORDER BY STATE_ID")
        state_rows = []
        state_id_map = {}
        for s in legacy_states:
            cid = country_id_map.get(s["COUNTRY_ID"])
            if not cid:
                continue
            uid = str(uuid.uuid4())
            state_id_map[s["STATE_ID"]] = uid
            state_rows.append({
                "id": uid,
                "name": ss(s["STATE_NAME"], 100),
                "country_id": cid,
            })
        await insert_if_empty("state", state_rows, "States")

        # Rebuild state map if already existed
        r = await pg.execute(text("SELECT id, name FROM state"))
        existing_states = {row[1]: str(row[0]) for row in r.fetchall()}
        for s in legacy_states:
            name = ss(s["STATE_NAME"], 100)
            if name in existing_states:
                state_id_map[s["STATE_ID"]] = existing_states[name]

        # Districts
        legacy_districts = fetch_legacy("ERP", "SELECT DISTRICT_ID, STATE_ID, DISTRICT_NAME FROM Mst_Districts ORDER BY DISTRICT_ID")
        district_rows = []
        for d in legacy_districts:
            sid = state_id_map.get(d["STATE_ID"])
            if not sid:
                continue
            district_rows.append({
                "id": str(uuid.uuid4()),
                "name": ss(d["DISTRICT_NAME"], 100),
                "state_id": sid,
            })
        await insert_if_empty("district", district_rows, "Districts")

        # ══════════════════════════════════════════════════════
        # 2. ADMIN MASTERS
        # ══════════════════════════════════════════════════════
        print("\n=== ADMIN MASTERS ===")

        # Designations
        legacy_desg = fetch_legacy("ERP", "SELECT DESIGNATION_ID, DESIGNATION_NAME, DESIGNATION_LEVEL FROM Mst_Designations ORDER BY DESIGNATION_ID")
        desg_rows = [{
            "id": str(uuid.uuid4()),
            "name": ss(d["DESIGNATION_NAME"], 255),
            "code": str(d["DESIGNATION_ID"]),
            "is_active": True,
            "org_node_id": rmcpl_org,
            "created_by": admin_uid,
        } for d in legacy_desg if ss(d["DESIGNATION_NAME"])]
        await insert_if_empty("adm_designation", desg_rows, "Designations")

        # Grades
        legacy_grades = fetch_legacy("ERP", "SELECT GRADE_ID, GRADE_NAME FROM Mst_Grades ORDER BY GRADE_ID")
        grade_rows = [{
            "id": str(uuid.uuid4()),
            "name": ss(g["GRADE_NAME"], 100),
            "level": g["GRADE_ID"],
            "is_active": True,
            "org_node_id": rmcpl_org,
            "created_by": admin_uid,
        } for g in legacy_grades if ss(g["GRADE_NAME"])]
        await insert_if_empty("adm_grade", grade_rows, "Grades")

        # Departments
        legacy_dept = fetch_legacy("ERP", "SELECT DepartmentID, Department FROM Mst_Department ORDER BY DepartmentID")
        dept_rows = [{
            "id": str(uuid.uuid4()),
            "name": ss(d["Department"], 255),
            "code": str(int(d["DepartmentID"])),
            "is_active": True,
            "org_node_id": rmcpl_org,
            "created_by": admin_uid,
        } for d in legacy_dept if ss(d["Department"])]
        await insert_if_empty("adm_department", dept_rows, "Departments")

        # Divisions (from rmcpl)
        legacy_div = fetch_legacy("rmcpl", "SELECT RMCPL_DIVISION_CD, RMCPL_DIVISION_NAME FROM RMCPL_DIVISION_MASTER ORDER BY RMCPL_DIVISION_CD")
        div_rows = [{
            "id": str(uuid.uuid4()),
            "name": ss(d["RMCPL_DIVISION_NAME"], 255),
            "code": str(int(d["RMCPL_DIVISION_CD"])),
            "is_active": True,
            "org_node_id": rmcpl_org,
            "created_by": admin_uid,
        } for d in legacy_div if ss(d["RMCPL_DIVISION_NAME"])]
        await insert_if_empty("adm_division", div_rows, "Divisions")

        # Industries (from rmcpl)
        legacy_ind = fetch_legacy("rmcpl", "SELECT IndID, IndName FROM RMCPL_INDUSTRY_MASTER ORDER BY IndID")
        ind_rows = [{
            "id": str(uuid.uuid4()),
            "name": ss(i["IndName"], 255),
            "code": str(int(i["IndID"])),
            "is_active": True,
            "org_node_id": rmcpl_org,
            "created_by": admin_uid,
        } for i in legacy_ind if ss(i["IndName"])]
        await insert_if_empty("adm_industry", ind_rows, "Industries")

        # Areas (from rmcpl) - no territory FK for now
        legacy_areas = fetch_legacy("rmcpl", "SELECT RMCPL_AREA_CD, RMCPL_AREA_NAME FROM RMCPL_AREA_MASTER ORDER BY RMCPL_AREA_CD")
        area_rows = [{
            "id": str(uuid.uuid4()),
            "name": ss(a["RMCPL_AREA_NAME"], 255),
            "code": str(int(a["RMCPL_AREA_CD"])),
            "is_active": True,
            "org_node_id": rmcpl_org,
            "created_by": admin_uid,
        } for a in legacy_areas if ss(a["RMCPL_AREA_NAME"])]
        await insert_if_empty("adm_area", area_rows, "Areas")

        # ══════════════════════════════════════════════════════
        # 3. PRODUCTION MASTERS
        # ══════════════════════════════════════════════════════
        print("\n=== PRODUCTION MASTERS ===")

        # Reactors
        legacy_reactors = fetch_legacy("ERP", "SELECT ReactorID, ReactorName, Description FROM Mst_Reactors ORDER BY ReactorID")
        legacy_ms_reactors = fetch_legacy("ERP", "SELECT MSReactorID, MSReactorName FROM Mst_MSReactors ORDER BY MSReactorID")
        reactor_rows = []
        for r in legacy_reactors:
            reactor_rows.append({
                "id": str(uuid.uuid4()),
                "reactor_name": ss(r["ReactorName"], 100),
                "plant_type": "polymer",
                "description": ss(r.get("Description")),
                "org_node_id": rmcpl_org,
            })
        for r in legacy_ms_reactors:
            reactor_rows.append({
                "id": str(uuid.uuid4()),
                "reactor_name": ss(r["MSReactorName"], 100),
                "plant_type": "ms_plant",
                "org_node_id": rmcpl_org,
            })
        await insert_if_empty("prod_reactor", reactor_rows, "Reactors")

        # FP Codes (from rmcpl) - cols: FPID, FPCode, RMCPL_SAMPLE_CD
        legacy_fp = fetch_legacy("rmcpl", "SELECT FPID, FPCode, RMCPL_SAMPLE_CD FROM MST_FPCode ORDER BY FPID")
        # Check prod_fp_code columns dynamically
        r = await pg.execute(text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name='prod_fp_code' ORDER BY ordinal_position"
        ))
        fp_cols = [row[0] for row in r.fetchall()]
        print(f"  INFO: prod_fp_code columns: {fp_cols}")
        fp_rows = []
        for f in legacy_fp:
            if not ss(f["FPCode"]):
                continue
            row = {"id": str(uuid.uuid4()), "org_node_id": rmcpl_org}
            if "code" in fp_cols:
                row["code"] = ss(f["FPCode"], 50)
            if "fp_code" in fp_cols:
                row["fp_code"] = ss(f["FPCode"], 50)
            if "name" in fp_cols:
                row["name"] = ss(f["FPCode"], 255)  # no FPName col in legacy
            if "created_by" in fp_cols:
                row["created_by"] = admin_uid
            if "is_active" in fp_cols:
                row["is_active"] = True
            fp_rows.append(row)
        try:
            await insert_if_empty("prod_fp_code", fp_rows, "FP Codes")
        except Exception as e:
            print(f"  FP Code insert failed: {e}")

        # ══════════════════════════════════════════════════════
        # 4. QUALITY MASTERS
        # ══════════════════════════════════════════════════════
        print("\n=== QUALITY MASTERS ===")

        # Special Instructions
        legacy_si = fetch_legacy("ERP", "SELECT SPECIAL_INSTRUCTION_ID, SPECIAL_INSTRUCTION FROM Mst_SpecialInstruction ORDER BY SPECIAL_INSTRUCTION_ID")
        si_rows = [{
            "id": str(uuid.uuid4()),
            "instruction_text": ss(s["SPECIAL_INSTRUCTION"], 5000),
            "is_active": True,
            "org_node_id": rmcpl_org,
            "created_by": admin_uid,
        } for s in legacy_si if ss(s["SPECIAL_INSTRUCTION"])]
        try:
            await insert_if_empty("qc_special_instruction", si_rows, "Special Instructions")
        except Exception as e:
            print(f"  Special instruction failed: {e}")

        # Nature of Complaints
        legacy_noc = fetch_legacy("ERP", "SELECT NATURE_OF_COMPLAINT_ID, NATURE_OF_COMPLAINT FROM t_NatureOfComplaints ORDER BY NATURE_OF_COMPLAINT_ID")
        noc_rows = [{
            "id": str(uuid.uuid4()),
            "name": ss(n["NATURE_OF_COMPLAINT"], 255),
            "is_active": True,
            "org_node_id": rmcpl_org,
            "created_by": admin_uid,
        } for n in legacy_noc if ss(n["NATURE_OF_COMPLAINT"])]
        try:
            await insert_if_empty("qc_nature_of_complaint", noc_rows, "Nature of Complaints")
        except Exception as e:
            print(f"  Nature of complaints failed: {e}")

        # R&D Projects
        legacy_proj = fetch_legacy("ERP", "SELECT ProjectID, ProjectName, InsertedDate FROM Mst_Projects ORDER BY ProjectID")
        proj_rows = [{
            "id": str(uuid.uuid4()),
            "project_name": ss(p["ProjectName"], 255),
            "status": "active",
            "priority_level": "medium",
            "org_node_id": rmcpl_org,
            "created_by": admin_uid,
        } for p in legacy_proj if ss(p["ProjectName"])]
        try:
            await insert_if_empty("qc_rd_project", proj_rows, "R&D Projects")
        except Exception as e:
            print(f"  R&D projects failed: {e}")

        # ══════════════════════════════════════════════════════
        # 5. INVENTORY MASTERS
        # ══════════════════════════════════════════════════════
        print("\n=== INVENTORY MASTERS ===")

        # Indent Types
        legacy_it = fetch_legacy("ERP", "SELECT INDENT_TYPE_ID, INDENT_TYPE_NAME FROM Mst_IndentTypes ORDER BY INDENT_TYPE_ID")
        it_rows = [{
            "id": str(uuid.uuid4()),
            "name": ss(t["INDENT_TYPE_NAME"], 255),
            "is_active": True,
            "org_node_id": rmcpl_org,
            "created_by": admin_uid,
        } for t in legacy_it if ss(t["INDENT_TYPE_NAME"])]
        try:
            await insert_if_empty("inv_indent_type", it_rows, "Indent Types")
        except Exception as e:
            print(f"  Indent types failed: {e}")

        # ══════════════════════════════════════════════════════
        # 6. HR MASTERS
        # ══════════════════════════════════════════════════════
        print("\n=== HR MASTERS ===")

        # Salary Heads
        r = await pg.execute(text("SELECT COUNT(*) FROM hr_salary_head"))
        if r.scalar() == 0:
            # Mst_Allowance is travel allowance config (not named heads).
            # Use SmartOfficedb PRoll_SalaryHeads for real salary heads instead.
            try:
                legacy_sh = fetch_legacy("SmartOfficedb", "SELECT HeadId, HeadName, HeadType FROM PRoll_SalaryHeads ORDER BY HeadId")
            except Exception:
                legacy_sh = []
            if legacy_sh:
                sh_rows = [{
                    "id": str(uuid.uuid4()),
                    "name": ss(h.get("HeadName"), 255),
                    "code": f"SH-{h['HeadId']}",
                    "transaction_type": "Credit" if ss(h.get("HeadType")) in ("Earning", "earning", None) else "Debit",
                    "is_statutory": False,
                    "calculation_type": "fixed",
                    "is_active": True,
                    "org_node_id": rmcpl_org,
                    "created_by": admin_uid,
                } for h in legacy_sh if ss(h.get("HeadName"))]
            else:
                # Fallback: create basic salary heads manually
                basic_heads = [
                    ("Basic", "BASIC", "Credit"), ("HRA", "HRA", "Credit"),
                    ("Conveyance", "CONV", "Credit"), ("Special Allowance", "SPAL", "Credit"),
                    ("PF", "PF", "Debit"), ("ESI", "ESI", "Debit"), ("TDS", "TDS", "Debit"),
                    ("Professional Tax", "PT", "Debit"),
                ]
                sh_rows = [{
                    "id": str(uuid.uuid4()), "name": n, "code": c,
                    "transaction_type": t, "is_statutory": c in ("PF", "ESI", "TDS", "PT"),
                    "calculation_type": "fixed", "is_active": True,
                    "org_node_id": rmcpl_org, "created_by": admin_uid,
                } for n, c, t in basic_heads]
            try:
                await insert_if_empty("hr_salary_head", sh_rows, "Salary Heads")
            except Exception as e:
                print(f"  Salary heads failed: {e}")
        else:
            print("  SKIP Salary Heads: already has data")

        # Leave Types
        legacy_lt = fetch_legacy("ERP", "SELECT LEAVE_CONFIG_ID, LEAVE_NAME, TOTAL_LEAVE_CONF_EMP, IS_CARRY_FORWARD FROM Mst_LeaveConfig ORDER BY LEAVE_CONFIG_ID")
        r = await pg.execute(text("SELECT COUNT(*) FROM hr_leave_type"))
        if r.scalar() == 0:
            lt_rows = [{
                "id": str(uuid.uuid4()),
                "name": ss(l["LEAVE_NAME"], 100),
                "code": ss(l["LEAVE_NAME"], 10).upper().replace(" ", "")[:10] if ss(l["LEAVE_NAME"]) else f"LT{l['LEAVE_CONFIG_ID']}",
                "is_paid": True,
                "is_carry_forward": ss(l.get("IS_CARRY_FORWARD")) == "Y",
                "max_carry_forward_days": 0,
                "is_active": True,
            } for l in legacy_lt if ss(l["LEAVE_NAME"])]
            try:
                await insert_if_empty("hr_leave_type", lt_rows, "Leave Types")
            except Exception as e:
                print(f"  Leave types failed: {e}")
        else:
            print("  SKIP Leave Types: already has data")

        # Holidays
        legacy_hol = fetch_legacy("ERP", "SELECT * FROM t_Holidays")
        # This is small and schema varies, just log what we found
        print(f"  INFO: t_Holidays has {len(legacy_hol)} rows")
        if legacy_hol:
            print(f"  Sample: {legacy_hol[0]}")

        # ══════════════════════════════════════════════════════
        # 7. TRANSPORTERS (delta - only add missing)
        # ══════════════════════════════════════════════════════
        print("\n=== TRANSPORTERS ===")
        r = await pg.execute(text("SELECT name FROM transporter"))
        existing_names = {row[0].strip().upper() for row in r.fetchall()}
        legacy_trans = fetch_legacy("rmcpl", "SELECT TransporterName FROM Transporter_Master ORDER BY TransporterName")
        new_trans = []
        for t in legacy_trans:
            name = ss(t["TransporterName"], 255)
            if not name or name.strip().upper() in existing_names:
                continue
            new_trans.append({
                "id": str(uuid.uuid4()),
                "name": name,
                "is_active": True,
                "org_node_id": rmcpl_org,
                "created_by": admin_uid,
            })
        if new_trans:
            for row in new_trans:
                try:
                    async with pg.begin_nested():
                        cols = ", ".join(row.keys())
                        placeholders = ", ".join(f":{k}" for k in row.keys())
                        await pg.execute(
                            text(f"INSERT INTO transporter ({cols}) VALUES ({placeholders})"),
                            row,
                        )
                except Exception as e:
                    print(f"    ERR transporter {row['name']}: {e}")
            await pg.commit()
            print(f"  OK Transporters: added {len(new_trans)} new (had {len(existing_names)} existing)")
        else:
            print(f"  SKIP Transporters: no new rows to add ({len(existing_names)} existing)")

    await engine.dispose()
    print("\n=== TIER 2 COMPLETE ===")


if __name__ == "__main__":
    asyncio.run(run())
