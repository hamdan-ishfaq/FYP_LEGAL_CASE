"""
test_sc_architecture.py
=======================
Validates Supreme Court dataset isolation, deduplication against referred_cases.csv
and fst_cases.csv, schema compliance, text hygiene, JSON validity, and SQLite/CSV parity.
"""

import csv
import gzip
import json
import re
import sqlite3
import sys
from pathlib import Path

try:
    csv.field_size_limit(sys.maxsize)
except OverflowError:
    csv.field_size_limit(2147483647)

HERE = Path(__file__).parent
SC_CSV = HERE / "supreme_court_cases.csv"
SC_DB = HERE / "supreme_court.db"
SNAP_DIR = HERE / "sc_snapshots"
REF_CSV = HERE / "referred_cases.csv"
FST_CSV = HERE / "fst_cases.csv"

HTML_TAG_RE = re.compile(
    r'<(div|p|span|script|style|table|tr|td|section|article|header|footer|a\s+href)[^>]*>',
    re.I,
)


def main():
    print("=" * 75)
    print("SUPREME COURT COLLECTION: ARCHITECTURE & ISOLATION TEST SUITE")
    print("=" * 75)

    passed = 0
    total = 0

    def check(name, cond, detail=""):
        nonlocal passed, total
        total += 1
        if cond:
            passed += 1
            print(f"  [+] PASS: {name}")
        else:
            print(f"  [-] FAIL: {name} -- {detail}")

    check("supreme_court_cases.csv exists", SC_CSV.exists())
    check("supreme_court.db exists", SC_DB.exists())

    with open(SC_CSV, encoding="utf-8-sig", newline="") as f:
        sc_rows = list(csv.DictReader(f))

    sc_sids = {int(r["site_id"]) for r in sc_rows}
    check("Primary key (case_id / site_id) 100% unique", len(sc_sids) == len(sc_rows), f"Unique={len(sc_sids)}, Rows={len(sc_rows)}")

    # Strict Separation Check against referred_cases.csv and fst_cases.csv
    ref_sids = set()
    ref_sc_sids = set()
    with open(REF_CSV, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            sid = int(r["site_id"])
            ref_sids.add(sid)
            if "supreme court" in (r.get("court") or "").lower():
                ref_sc_sids.add(sid)

    fst_sids = set()
    with open(FST_CSV, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            s = (r.get("site_id") or "").strip()
            if s.isdigit():
                fst_sids.add(int(s))

    check("ZERO overlap with Supreme Court cases in referred_cases.csv", len(sc_sids & ref_sc_sids) == 0, f"Overlap={len(sc_sids & ref_sc_sids)}")
    check("ZERO overlap with any case in referred_cases.csv", len(sc_sids & ref_sids) == 0, f"Overlap={len(sc_sids & ref_sids)}")
    check("ZERO overlap with fst_cases.csv", len(sc_sids & fst_sids) == 0, f"Overlap={len(sc_sids & fst_sids)}")

    # Hygiene & JSON validation
    html_leaks = 0
    json_errs = 0
    jj_noise = 0
    missing_snaps = 0
    for r in sc_rows:
        cid = int(r["case_id"])
        if not (SNAP_DIR / f"{cid}.html.gz").exists():
            missing_snaps += 1
        if str(r.get("enriched")) == "1" and HTML_TAG_RE.search(r.get("full_text", "")):
            html_leaks += 1
        for col in ["bench_members", "questions_json", "laws_json", "precedents_json", "cited_by_json"]:
            try:
                p = json.loads(r.get(col) or "[]")
                if not isinstance(p, list):
                    json_errs += 1
                elif col == "bench_members" and any(x.upper().rstrip(".") in {"J", "JJ", "MEMBER", "MEMBERS", "CJ"} for x in p):
                    jj_noise += 1
            except Exception:
                json_errs += 1

    check("All rows have gzipped HTML snapshots in sc_snapshots/", missing_snaps == 0, f"Missing={missing_snaps}")
    check("Zero raw HTML tags leaked in full_text", html_leaks == 0, f"Leaks={html_leaks}")
    check("All 5 JSON columns parse cleanly across all rows", json_errs == 0, f"JSON errs={json_errs}")
    check("Zero J/JJ suffix artifacts in bench_members", jj_noise == 0, f"Noisy={jj_noise}")

    # SQLite parity & integrity
    con = sqlite3.connect(SC_DB)
    cur = con.cursor()
    integ = cur.execute("PRAGMA integrity_check").fetchall()
    fk = cur.execute("PRAGMA foreign_key_check").fetchall()
    db_cnt = cur.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
    con.close()

    check("SQLite integrity_check is OK", integ == [("ok",)])
    check("SQLite foreign_key_check has 0 errors", len(fk) == 0)
    check("DB row count matches CSV row count 1:1", db_cnt == len(sc_rows), f"DB={db_cnt}, CSV={len(sc_rows)}")

    print("\n" + "=" * 75)
    print(f"TEST SUMMARY: {passed} / {total} CHECKS PASSED")
    print("=" * 75)
    return passed == total


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
