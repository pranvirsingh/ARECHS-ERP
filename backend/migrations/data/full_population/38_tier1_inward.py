"""Tier 1h: Migrate inward register (50K rows).

Source: ERP.t_InwardMail (courier/goods inward tracking)
Target: inv_inward
"""
import asyncio
import uuid

from _common import fetch_legacy, lookup_admin, lookup_orgs, pg_engine, pg_sessionmaker, sd, sdate, ss, sint
from sqlalchemy import text

BATCH_SIZE = 1000


async def run():
    engine = pg_engine()
    Session = pg_sessionmaker(engine)

    async with Session() as pg:
        orgs = await lookup_orgs(pg)
        admin_id = await lookup_admin(pg)
        org_id = orgs.get("RMCPL") or list(orgs.values())[0]

        r = await pg.execute(text("SELECT COUNT(*) FROM inv_inward"))
        if r.scalar() > 0:
            print("SKIP: inv_inward already has data")
            await engine.dispose()
            return

        # Check target columns
        r = await pg.execute(text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name='inv_inward' ORDER BY ordinal_position"
        ))
        cols = [row[0] for row in r.fetchall()]
        print(f"Target columns: {cols}")

        print("Fetching inward records from ERP.t_InwardMail (50K rows)...")
        rows = fetch_legacy("ERP", """
            SELECT InwardID, InwardCode, OutwardDate, RecievedDate,
                   SendFrom, SendTo, ItemDescription,
                   ConsignmentNo, Remark, Status, InsertedDate
            FROM t_InwardMail
            ORDER BY InwardID
        """)
        print(f"Fetched {len(rows)} inward records")

        # Build INSERT dynamically based on available columns
        # inv_inward schema varies, so adapt
        inserted = 0
        errors = 0
        for row in rows:
            params = {
                "id": str(uuid.uuid4()),
                "org": org_id,
                "cb": admin_id,
                "cat": row.get("InsertedDate"),
            }

            # Map to whatever columns exist
            col_list = ["id", "org_node_id", "created_by", "created_at"]
            val_list = [":id", ":org", ":cb", ":cat"]

            if "inward_number" in cols:
                col_list.append("inward_number")
                val_list.append(":inum")
                params["inum"] = ss(row.get("InwardCode"), 100)
            if "inward_date" in cols:
                col_list.append("inward_date")
                val_list.append(":idate")
                params["idate"] = sdate(row.get("RecievedDate")) or sdate(row.get("InsertedDate"))
            if "received_date" in cols:
                col_list.append("received_date")
                val_list.append(":rdate")
                params["rdate"] = sdate(row.get("RecievedDate"))
            if "supplier_name" in cols:
                col_list.append("supplier_name")
                val_list.append(":supplier")
                params["supplier"] = ss(row.get("SendFrom"), 500)
            if "sender" in cols:
                col_list.append("sender")
                val_list.append(":supplier")
                params["supplier"] = ss(row.get("SendFrom"), 500)
            if "description" in cols:
                col_list.append("description")
                val_list.append(":desc")
                params["desc"] = ss(row.get("ItemDescription"))
            if "remarks" in cols:
                col_list.append("remarks")
                val_list.append(":rem")
                params["rem"] = ss(row.get("Remark"))
            if "consignment_no" in cols:
                col_list.append("consignment_no")
                val_list.append(":consign")
                params["consign"] = ss(row.get("ConsignmentNo"), 100)
            if "lr_number" in cols:
                col_list.append("lr_number")
                val_list.append(":consign")
                params["consign"] = ss(row.get("ConsignmentNo"), 100)
            if "status" in cols:
                col_list.append("status")
                val_list.append(":status")
                params["status"] = ss(row.get("Status"), 30) or "received"

            try:
                async with pg.begin_nested():
                    sql = f"INSERT INTO inv_inward ({', '.join(col_list)}) VALUES ({', '.join(val_list)})"
                    await pg.execute(text(sql), params)
                inserted += 1
                if inserted % BATCH_SIZE == 0:
                    await pg.commit()
                    print(f"  ... {inserted}/{len(rows)} ({errors} errors)")
            except Exception as e:
                errors += 1
                if errors <= 5:
                    print(f"  ERR inward {row.get('InwardID')}: {e}")
                if errors > 100:
                    print(f"  Too many errors ({errors}), aborting.")
                    break

        await pg.commit()
        print(f"\nDone: {inserted} inserted, {errors} errors")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())
