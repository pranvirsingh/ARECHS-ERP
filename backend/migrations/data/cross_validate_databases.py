"""
Compare old vs new copies of the same SQL Server database and decide which
is the authoritative source for each table.
"""
import json
from pathlib import Path

import pymssql

PAIRS = [
    ("ERP", "ERP_new2"),
    ("rmcpl", "rmcpl_new2"),
    ("RMCPLNew", "RMCPLNew_new2"),
]


def conn(db):
    return pymssql.connect(
        server="localhost", port=1433, user="sa", password="Rmcpl@2020", database=db
    )


def db_exists(db):
    try:
        c = conn(db)
        c.close()
        return True
    except Exception:
        return False


def list_tables(db):
    c = conn(db)
    cur = c.cursor()
    cur.execute("""
        SELECT name FROM sys.tables
        WHERE is_ms_shipped = 0
        ORDER BY name
    """)
    tables = [r[0] for r in cur.fetchall()]
    c.close()
    return tables


def find_date_column(db, table):
    c = conn(db)
    cur = c.cursor()
    cur.execute("""
        SELECT TOP 1 c.name
        FROM sys.columns c
        JOIN sys.types t ON c.user_type_id = t.user_type_id
        WHERE c.object_id = OBJECT_ID(%s)
          AND t.name IN ('datetime', 'datetime2', 'date', 'smalldatetime')
        ORDER BY CASE c.name
            WHEN 'RECORD_INSERT_DATE' THEN 1
            WHEN 'InsertedDate' THEN 2
            WHEN 'CreatedDate' THEN 3
            WHEN 'created_at' THEN 4
            WHEN 'UpdatedDate' THEN 5
            ELSE 99 END
    """, (table,))
    row = cur.fetchone()
    c.close()
    return row[0] if row else None


def table_stats(db, table):
    try:
        c = conn(db)
        cur = c.cursor()
        cur.execute(f"SELECT COUNT(*) FROM [{table}]")
        count = cur.fetchone()[0]
        latest = None
        date_col = find_date_column(db, table)
        if date_col and count > 0:
            try:
                cur.execute(f"SELECT MAX([{date_col}]) FROM [{table}]")
                latest = cur.fetchone()[0]
                if latest:
                    latest = str(latest)
            except Exception:
                pass
        c.close()
        return count, latest
    except Exception:
        return 0, None


def choose(old_rows, old_latest, new_rows, new_latest):
    if old_latest and new_latest:
        if new_latest > old_latest:
            return "new", f"newer timestamp"
        if old_latest > new_latest:
            return "old", f"newer timestamp"
    if new_rows > old_rows:
        return "new", f"more rows ({new_rows} > {old_rows})"
    if old_rows > new_rows:
        return "old", f"more rows ({old_rows} > {new_rows})"
    return "new", "tie, prefer new"


def main():
    resolution = []

    for old_db, new_db in PAIRS:
        if not (db_exists(old_db) and db_exists(new_db)):
            print(f"SKIP pair {old_db} / {new_db}")
            continue

        print(f"\n=== {old_db} vs {new_db} ===")
        old_tables = set(list_tables(old_db))
        new_tables = set(list_tables(new_db))
        common = sorted(old_tables & new_tables)
        only_old = old_tables - new_tables
        only_new = new_tables - old_tables
        print(f"  Common: {len(common)}, only old: {len(only_old)}, only new: {len(only_new)}")

        for t in only_old:
            resolution.append({
                "table": t, "old_db": old_db, "new_db": new_db,
                "old_rows": None, "new_rows": 0,
                "chosen_db": old_db, "reason": "only in old",
            })
        for t in only_new:
            resolution.append({
                "table": t, "old_db": old_db, "new_db": new_db,
                "old_rows": 0, "new_rows": None,
                "chosen_db": new_db, "reason": "only in new",
            })

        # Only check common tables with meaningful size
        processed = 0
        for t in common:
            try:
                old_rows, old_latest = table_stats(old_db, t)
                new_rows, new_latest = table_stats(new_db, t)
                side, reason = choose(old_rows, old_latest, new_rows, new_latest)
                chosen_db = old_db if side == "old" else new_db
                resolution.append({
                    "table": t, "old_db": old_db, "new_db": new_db,
                    "old_rows": old_rows, "new_rows": new_rows,
                    "old_latest": str(old_latest) if old_latest else None,
                    "new_latest": str(new_latest) if new_latest else None,
                    "chosen_db": chosen_db, "reason": reason,
                })
                processed += 1
            except Exception:
                pass
        print(f"  Processed {processed} common tables")

    out_path = Path(__file__).parent / "data_source_resolution.json"
    out_path.write_text(json.dumps(resolution, indent=2, default=str))
    print(f"\nWrote {len(resolution)} rows to {out_path}")

    by_chosen = {}
    for r in resolution:
        by_chosen.setdefault(r["chosen_db"], 0)
        by_chosen[r["chosen_db"]] += 1
    print("\n=== Tables per chosen source ===")
    for db, cnt in sorted(by_chosen.items()):
        print(f"  {db}: {cnt}")


if __name__ == "__main__":
    main()
