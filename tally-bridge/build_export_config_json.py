#!/usr/bin/env python3
"""Convert tally_export_config.yaml -> tally_export_config.json.

Why: the embedded Python 3.8 distribution on .60 has no PyYAML, and we don't
want a pip install step in the deploy. JSON is stdlib. Convert once on Mac,
ship the JSON, parse it with `json` at runtime.

Source: tally-bridge/tally_export_config.yaml (originally
dhananjay1405/tally-database-loader, 21 master + 13 transaction tables).

Run after editing the YAML:
  python3 tally-bridge/build_export_config_json.py
"""
from __future__ import annotations
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parent
SRC = ROOT / "tally_export_config.yaml"
DST = ROOT / "tally_export_config.json"
# Backend (.66) also needs the same JSON for tally_full_backfill.py — write
# a parallel copy at backend/tally_export_config.json (resolvable inside the
# Docker container at /app/tally_export_config.json).
DST_BACKEND = REPO_ROOT / "backend" / "tally_export_config.json"


def main() -> None:
    config = yaml.safe_load(SRC.read_text())

    # Light validation: ensure every table has the keys our puller will use.
    required = {"name", "collection", "nature", "fields"}
    for section in ("master", "transaction"):
        assert section in config, f"missing section {section!r}"
        for tbl in config[section]:
            missing = required - tbl.keys()
            assert not missing, f"{section}/{tbl.get('name','?')} missing {missing}"
            assert tbl["nature"] in ("Primary", "Derived"), \
                f"{tbl['name']}: nature must be Primary or Derived (got {tbl['nature']!r})"
            for fld in tbl["fields"]:
                assert "name" in fld and "field" in fld and "type" in fld, \
                    f"{tbl['name']}.{fld.get('name','?')} missing field/type"

    payload = json.dumps(config, indent=2, ensure_ascii=False)
    DST.write_text(payload)
    DST_BACKEND.write_text(payload)
    n_master = len(config.get("master", []))
    n_txn = len(config.get("transaction", []))
    size_kb = DST.stat().st_size / 1024
    print(f"wrote {DST.relative_to(REPO_ROOT)}: {n_master} master + "
          f"{n_txn} transaction tables, {size_kb:.1f} KB")
    print(f"wrote {DST_BACKEND.relative_to(REPO_ROOT)} (mirror for backend container)")


if __name__ == "__main__":
    main()
