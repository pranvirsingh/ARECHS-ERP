"""
01 — Populate masters: country, state, district, city, adm_department,
adm_designation, adm_region, adm_area, adm_division, adm_industry.

Sources:
  ERP.Mst_States (251 rows) — state + country_id (foreign)
  ERP.Mst_Department (36)
  ERP.Mst_Designations (106) + rmcpl.RMCPL_DESIGNATION_MASTER (29) merged
  rmcpl.RMCPL_REGION_MASTER (80)
  rmcpl.RMCPL_DISTRICT_MASTER (80)
  rmcpl.RMCPL_AREA_MASTER (132)
  rmcpl.RMCPL_DIVISION_MASTER (30)
  rmcpl.RMCPL_INDUSTRY_MASTER (12)
  scpl_new2.Tbl_Country (74) / Tbl_state (43) / Tbl_city (182)

All masters are attached to the RMCPL org by default (they are shared cross-company
in real operations). SCPL + CETL can reuse them.
"""
import asyncio
import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from _common import (
    fetch_legacy, lookup_admin, lookup_orgs, pg_engine, pg_sessionmaker, ss, sint,
)


async def seed_countries(pg: AsyncSession):
    print("\n=== Countries ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM country"))
    if r.scalar() > 0:
        print("  already seeded, skipping")
        return
    # Insert the 10 most common ones plus India (FK target for states)
    seeds = [
        ("India", "IN"),
        ("United States", "US"),
        ("United Kingdom", "GB"),
        ("Germany", "DE"),
        ("China", "CN"),
        ("Singapore", "SG"),
        ("UAE", "AE"),
        ("Bangladesh", "BD"),
        ("Sri Lanka", "LK"),
        ("Nepal", "NP"),
    ]
    for name, code in seeds:
        await pg.execute(text(
            "INSERT INTO country (id, name, code) VALUES (:id, :n, :c) ON CONFLICT DO NOTHING"
        ), {"id": str(uuid.uuid4()), "n": name, "c": code})
    await pg.commit()
    print(f"  inserted {len(seeds)} countries")


async def seed_states(pg: AsyncSession):
    print("\n=== States (Mst_States) ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM state"))
    if r.scalar() > 0:
        print("  already seeded, skipping")
        return
    r = await pg.execute(text("SELECT id FROM country WHERE name = 'India'"))
    india_id = r.fetchone()[0]

    rows = fetch_legacy("ERP", "SELECT STATE_NAME FROM Mst_States")
    seen = set()
    count = 0
    for row in rows:
        name = ss(row.get("STATE_NAME"), 100)
        if not name or name in seen:
            continue
        seen.add(name)
        await pg.execute(text(
            "INSERT INTO state (id, name, country_id) VALUES (:id, :n, :c)"
        ), {"id": str(uuid.uuid4()), "n": name, "c": str(india_id)})
        count += 1
    await pg.commit()
    print(f"  inserted {count} states")


async def seed_districts(pg: AsyncSession):
    """rmcpl.RMCPL_DISTRICT_MASTER is 80 rows — most are Indian states (naming mismatch)
    but we'll insert them as districts under a default state placeholder."""
    print("\n=== Districts (RMCPL_DISTRICT_MASTER) ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM district"))
    if r.scalar() > 0:
        print("  already seeded, skipping")
        return
    r = await pg.execute(text("SELECT id FROM state LIMIT 1"))
    row = r.fetchone()
    if not row:
        print("  no states — skip")
        return
    default_state_id = row[0]

    rows = fetch_legacy("rmcpl", "SELECT RMCPL_DISTRICT_NAME FROM RMCPL_DISTRICT_MASTER")
    seen = set()
    count = 0
    for row in rows:
        name = ss(row.get("RMCPL_DISTRICT_NAME"), 100)
        if not name or name in seen:
            continue
        seen.add(name)
        await pg.execute(text(
            "INSERT INTO district (id, name, state_id) VALUES (:id, :n, :s)"
        ), {"id": str(uuid.uuid4()), "n": name, "s": str(default_state_id)})
        count += 1
    await pg.commit()
    print(f"  inserted {count} districts")


async def seed_cities(pg: AsyncSession):
    print("\n=== Cities (scpl_new2.Tbl_city) ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM city"))
    if r.scalar() > 0:
        print("  already seeded, skipping")
        return
    r = await pg.execute(text("SELECT id FROM district LIMIT 1"))
    row = r.fetchone()
    if not row:
        print("  no districts — skip")
        return
    default_district_id = row[0]

    rows = fetch_legacy("scpl_new2", "SELECT CityName FROM Tbl_city")
    seen = set()
    count = 0
    for row in rows:
        name = ss(row.get("CityName"), 100)
        if not name or name in seen:
            continue
        seen.add(name)
        await pg.execute(text(
            "INSERT INTO city (id, name, district_id) VALUES (:id, :n, :d)"
        ), {"id": str(uuid.uuid4()), "n": name, "d": str(default_district_id)})
        count += 1
    await pg.commit()
    print(f"  inserted {count} cities")


async def seed_departments(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== Departments (ERP.Mst_Department) ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM adm_department"))
    if r.scalar() > 0:
        print("  already seeded, skipping")
        return
    org_id = orgs.get("RMCPL")
    rows = fetch_legacy("ERP", "SELECT Department FROM Mst_Department")
    seen = set()
    count = 0
    for row in rows:
        name = ss(row.get("Department"), 255)
        if not name or name in seen:
            continue
        seen.add(name)
        await pg.execute(text("""
            INSERT INTO adm_department (id, name, is_active, org_node_id, created_by)
            VALUES (:id, :n, true, :org, :u)
        """), {"id": str(uuid.uuid4()), "n": name, "org": org_id, "u": admin_id})
        count += 1
    await pg.commit()
    print(f"  inserted {count} departments")


async def seed_designations(pg: AsyncSession, orgs: dict, admin_id: str):
    print("\n=== Designations (ERP.Mst_Designations + rmcpl.RMCPL_DESIGNATION_MASTER) ===")
    r = await pg.execute(text("SELECT COUNT(*) FROM adm_designation"))
    if r.scalar() > 0:
        print("  already seeded, skipping")
        return
    org_id = orgs.get("RMCPL")

    rows = fetch_legacy("ERP", "SELECT DESIGNATION_NAME FROM Mst_Designations")
    rows += fetch_legacy("rmcpl", "SELECT RMCPL_DESG_NAME AS DESIGNATION_NAME FROM RMCPL_DESIGNATION_MASTER")
    seen = set()
    count = 0
    for row in rows:
        name = ss(row.get("DESIGNATION_NAME"), 255)
        if not name or name in seen:
            continue
        seen.add(name)
        await pg.execute(text("""
            INSERT INTO adm_designation (id, name, is_active, org_node_id, created_by)
            VALUES (:id, :n, true, :org, :u)
        """), {"id": str(uuid.uuid4()), "n": name, "org": org_id, "u": admin_id})
        count += 1
    await pg.commit()
    print(f"  inserted {count} designations")


async def seed_regions_areas_divisions_industries(pg: AsyncSession, orgs: dict, admin_id: str):
    org_id = orgs.get("RMCPL")

    async def _seed(table, legacy_db, legacy_sql, name_col):
        r = await pg.execute(text(f"SELECT COUNT(*) FROM {table}"))
        if r.scalar() > 0:
            print(f"  {table}: already seeded, skipping")
            return
        rows = fetch_legacy(legacy_db, legacy_sql)
        seen = set()
        count = 0
        for row in rows:
            name = ss(row.get(name_col), 255)
            if not name or name in seen:
                continue
            seen.add(name)
            try:
                await pg.execute(text(f"""
                    INSERT INTO {table} (id, name, is_active, org_node_id, created_by)
                    VALUES (:id, :n, true, :org, :u)
                """), {"id": str(uuid.uuid4()), "n": name, "org": org_id, "u": admin_id})
                count += 1
            except Exception as e:
                # Some tables may not have the same schema; best-effort
                print(f"    {table} skip: {str(e)[:60]}")
        await pg.commit()
        print(f"  {table}: inserted {count}")

    print("\n=== Regions / Areas / Divisions / Industries ===")
    await _seed("adm_region", "rmcpl", "SELECT RMCPL_REGION_NAME FROM RMCPL_REGION_MASTER", "RMCPL_REGION_NAME")
    await _seed("adm_area", "rmcpl", "SELECT RMCPL_AREA_NAME FROM RMCPL_AREA_MASTER", "RMCPL_AREA_NAME")
    await _seed("adm_division", "rmcpl", "SELECT RMCPL_DIVISION_NAME FROM RMCPL_DIVISION_MASTER", "RMCPL_DIVISION_NAME")
    await _seed("adm_industry", "rmcpl", "SELECT IndName FROM RMCPL_INDUSTRY_MASTER", "IndName")


async def main():
    engine = pg_engine()
    Session = pg_sessionmaker(engine)
    async with Session() as pg:
        orgs = await lookup_orgs(pg)
        admin_id = await lookup_admin(pg)
        print(f"Orgs: {list(orgs.keys())}")

        await seed_countries(pg)
        await seed_states(pg)
        await seed_districts(pg)
        await seed_cities(pg)
        await seed_departments(pg, orgs, admin_id)
        await seed_designations(pg, orgs, admin_id)
        await seed_regions_areas_divisions_industries(pg, orgs, admin_id)

        # Summary
        for t in ("country","state","district","city","adm_department","adm_designation","adm_region","adm_area","adm_division","adm_industry"):
            try:
                r = await pg.execute(text(f"SELECT COUNT(*) FROM {t}"))
                print(f"  {t:20s}: {r.scalar()}")
            except Exception as e:
                print(f"  {t:20s}: ERROR {str(e)[:50]}")

    await engine.dispose()
    print("\n=== 01_masters done ===")


if __name__ == "__main__":
    asyncio.run(main())
