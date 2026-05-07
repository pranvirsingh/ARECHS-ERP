"""
Helper for looking up the authoritative source database for a table,
based on data_source_resolution.json produced by cross_validate_databases.py.
"""
import json
from functools import lru_cache
from pathlib import Path

_DEFAULTS = {
    # Tables that live in a single database only
    "ProcurementFMS": [
        "t_OLdPOFMS", "t_OLdGRNFMS", "t_OLdBillApprovalFMS",
        "t_OLdGoodsAcceptanceFMS", "t_OLdChequeHandoverFMS",
        "t_OLdPaymentProcessFMS", "t_OLdReleasePaymentFMS",
        "t_OLdIMIFMS", "t_OLdIndentsFMS", "t_ReceivedMaterialFMS",
    ],
    "SmartOfficedb": [
        "AttendanceLogs", "Companies", "Departments", "Designations",
        "Customers", "Candidates", "LeaveRequests",
    ],
}


@lru_cache(maxsize=1)
def _load_resolution():
    p = Path(__file__).parent / "data_source_resolution.json"
    if p.exists():
        return json.loads(p.read_text())
    return []


def resolve(table_name: str, fallback_db: str) -> str:
    """
    Return the authoritative database name for a table.
    Falls back to fallback_db if no resolution exists.
    """
    for db, tables in _DEFAULTS.items():
        if table_name in tables:
            return db
    for row in _load_resolution():
        if row["table"] == table_name:
            return row["chosen_db"]
    return fallback_db
