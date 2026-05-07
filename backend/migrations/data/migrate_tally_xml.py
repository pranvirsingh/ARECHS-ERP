"""Tally XML dump importer.

Walks the Tally DataDump directory and loads per-org XML exports into the
``tally_xml_export`` table as JSONB payloads.
"""

import asyncio
import json
import uuid
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pymssql
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

PG_URL = "postgresql+asyncpg://arechs:arechs_dev_2026@localhost:5432/arechs"
RMCPL_ORG_ID = None
ADMIN_USER_ID = None

TALLY_ROOT = Path(
    "/Users/shaurya/Desktop/Plutos/Varun Work/ARECHS/Tally DataDump"
)

FOLDER_ORG_MAP = {
    "cetl": "CETL",
    "rmcpl": "RMCPL",
    "scpl": "SCPL",
}

REPORT_FILES = {
    "day_book": "day_book.xml",
    "purchase_register": "purchase_register.xml",
    "receipts_register": "receipts_register.xml",
    "sales_register": "sales_register.xml",
    "stock_summary": "stock_summary.xml",
    "trial_balance": "trial_balance.xml",
}

RAW_XML_CAP = 1_000_000  # 1 MB


def mssql_conn(db):
    return pymssql.connect(
        server="localhost", port=1433, user="sa", password="Rmcpl@2020", database=db
    )


def ss(v, n=None):
    if v is None:
        return None
    s = str(v).strip()
    return (s[:n] if n else s) or None


def sd(v):
    if v is None or v == "":
        return None
    try:
        return Decimal(str(v))
    except Exception:
        return None


def sdate(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return None


async def setup(pg):
    global ADMIN_USER_ID
    r = await pg.execute(text("SELECT id FROM \"user\" WHERE email='admin@rmc.in'"))
    ADMIN_USER_ID = r.fetchone()[0]


def elem_to_dict(elem):
    d = {}
    if elem.attrib:
        d["@attrs"] = dict(elem.attrib)
    text_val = (elem.text or "").strip()
    if text_val:
        d["#text"] = text_val
    for child in elem:
        cd = elem_to_dict(child)
        if child.tag in d:
            if not isinstance(d[child.tag], list):
                d[child.tag] = [d[child.tag]]
            d[child.tag].append(cd)
        else:
            d[child.tag] = cd
    return d


def parse_file(path):
    # Tally sometimes emits invalid XML character references (e.g. &#4; for
    # control chars). Strip them before parsing.
    import re
    raw = path.read_text(encoding="utf-8", errors="replace")
    raw = re.sub(r"&#([0-9]+);", lambda m: "" if int(m.group(1)) < 32 and int(m.group(1)) not in (9, 10, 13) else m.group(0), raw)
    root = ET.fromstring(raw)
    return {root.tag: elem_to_dict(root)}


async def get_org_id(pg, code):
    r = await pg.execute(
        text("SELECT id FROM org_node WHERE code=:c"), {"c": code}
    )
    row = r.fetchone()
    return row[0] if row else None


async def already_loaded(pg, org_id, report_type):
    r = await pg.execute(
        text(
            "SELECT COUNT(*) FROM tally_xml_export "
            "WHERE org_node_id=:org AND report_type=:rt"
        ),
        {"org": org_id, "rt": report_type},
    )
    return r.fetchone()[0] > 0


async def import_folder(pg, folder_name, org_code):
    folder = TALLY_ROOT / folder_name
    if not folder.exists():
        print(f"  skipping {folder_name}: folder not found")
        return

    org_id = await get_org_id(pg, org_code)
    if not org_id:
        print(f"  skipping {folder_name}: org {org_code} not found")
        return

    print(f"  processing {folder_name} -> {org_code}")
    # Prefer cleaned files from _clean/ subfolder if available (Tally emits
    # illegal control chars that break strict XML parsers)
    clean_folder = folder / "_clean"
    source_folder = clean_folder if clean_folder.exists() else folder
    for report_type, filename in REPORT_FILES.items():
        path = source_folder / filename
        if not path.exists():
            path = folder / filename
        if not path.exists():
            continue

        if await already_loaded(pg, org_id, report_type):
            print(f"    {report_type}: already loaded, skipping")
            continue

        try:
            payload = parse_file(path)
        except Exception as exc:
            print(f"    {report_type}: parse failed: {exc}")
            continue

        try:
            raw_text = path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            raw_text = ""
        if len(raw_text) > RAW_XML_CAP:
            raw_text = raw_text[:RAW_XML_CAP]

        try:
            async with pg.begin_nested():
                await pg.execute(
                    text(
                        """
                        INSERT INTO tally_xml_export (
                            id, org_node_id, report_type, export_date,
                            source_filename, payload, raw_xml, created_by
                        ) VALUES (
                            :id, :org, :rt, :ed, :fn, :pl, :raw, :user
                        )
                        """
                    ),
                    {
                        "id": uuid.uuid4(),
                        "org": org_id,
                        "rt": report_type,
                        "ed": date.today(),
                        "fn": filename,
                        "pl": json.dumps(payload),
                        "raw": raw_text,
                        "user": ADMIN_USER_ID,
                    },
                )
            print(f"    {report_type}: loaded")
        except Exception as exc:
            print(f"    {report_type}: insert failed: {exc}")

    await pg.commit()


async def main():
    engine = create_async_engine(PG_URL)
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as pg:
        await setup(pg)
        for folder_name, org_code in FOLDER_ORG_MAP.items():
            await import_folder(pg, folder_name, org_code)
    await engine.dispose()
    print("\n=== migrate_tally_xml complete ===")


if __name__ == "__main__":
    asyncio.run(main())
