"""
verify_referred_csv.py
======================
Verifies dataset/referred_cases.csv, dataset/referred_cases.db, and
dataset/referred_snapshots/ for Primary Key uniqueness, Foreign Key integrity
to dataset/fst_cases.csv, court coverage, and data completeness.
"""

import csv
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

try:
    csv.field_size_limit(sys.maxsize)
except OverflowError:
    csv.field_size_limit(2147483647)

HERE = Path(__file__).parent
FST_CSV = HERE / "fst_cases.csv"
REF_CSV = HERE / "referred_cases.csv"
REF_DB = HERE / "referred_cases.db"
SNAP_DIR = HERE / "referred_snapshots"

def main():
    with open(FST_CSV, encoding="utf-8-sig", newline="") as f:
        fst_ids = {str(r["id"]).strip() for r in csv.DictReader(f) if str(r.get("id", "")).strip()}

    with open(REF_CSV, encoding="utf-8-sig", newline="") as f:
        ref_rows = list(csv.DictReader(f))

    print("=" * 72)
    print("REFERRED CASES CSV & RELATIONAL VERIFICATION")
    print("=" * 72)
    print(f"Total rows in referred_cases.csv: {len(ref_rows)}")

    # 1. Primary Key check
    pks = [r["case_id"] for r in ref_rows]
    pk_ok = len(pks) == len(set(pks)) and all(str(x).strip() for x in pks)
    print(f"[{'PASS' if pk_ok else 'FAIL'}] Primary Key (case_id) non-empty & unique: {len(set(pks))}/{len(pks)}")

    # 2. Foreign Key check
    bad_fks = 0
    total_fk_links = 0
    for r in ref_rows:
        fks = [x.strip() for x in (r.get("referred_from_case_ids") or "").split(";") if x.strip()]
        if not fks:
            bad_fks += 1
        for fk in fks:
            total_fk_links += 1
            if fk not in fst_ids:
                bad_fks += 1
    fk_ok = bad_fks == 0
    print(f"[{'PASS' if fk_ok else 'FAIL'}] Foreign Key (referred_from_case_ids -> fst_cases.csv id): {total_fk_links} links checked, {bad_fks} errors")

    # 3. Enrichment & Court breakdown
    enriched_c = sum(1 for r in ref_rows if str(r.get("enriched")) == "1" and len(r.get("full_text", "")) > 30)
    stubs_c = sum(1 for r in ref_rows if str(r.get("enriched")) == "0")
    courts = Counter(r.get("court") or "Unknown" for r in ref_rows)
    dirs = Counter(r.get("reference_direction") for r in ref_rows)

    print(f"\nEnriched full-text cases: {enriched_c} | Empty stubs: {stubs_c}")
    print(f"Directions: {dict(dirs)}")
    print("\nTop Courts Collected:")
    for c, n in courts.most_common(15):
        print(f"  {c:45s}: {n}")

    # 4. DB & Snapshots parity
    if REF_DB.exists():
        con = sqlite3.connect(REF_DB)
        db_cnt = con.execute("SELECT COUNT(*) FROM referred_cases").fetchone()[0]
        edge_cnt = con.execute("SELECT COUNT(*) FROM referred_case_edges").fetchone()[0]
        con.close()
        print(f"\nSQLite referred_cases.db: {db_cnt} case rows, {edge_cnt} FK edges")
    snap_cnt = len(list(SNAP_DIR.glob("*.html"))) if SNAP_DIR.exists() else 0
    print(f"Raw HTML snapshots in referred_snapshots/: {snap_cnt}")

if __name__ == "__main__":
    main()
