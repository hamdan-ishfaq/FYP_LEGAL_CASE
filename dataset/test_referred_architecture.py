"""
test_referred_architecture.py
=============================
Comprehensive validation suite verifying that every single one of the 1,909
collected referred cases in dataset/referred_cases.csv and dataset/referred_cases.db
is correctly formatted, sanitized, and relationally linked to dataset/fst_cases.csv.
"""

import csv
import json
import re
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
MANIFEST = HERE / "referred_targets_manifest.json"
REF_CSV = HERE / "referred_cases.csv"
REF_DB = HERE / "referred_cases.db"
SNAP_DIR = HERE / "referred_snapshots"

HTML_TAG_RE = re.compile(
    r'<(div|p|span|script|style|table|tr|td|section|article|header|footer|a\s+href)[^>]*>',
    re.I,
)

EXPECTED_COLS = [
    "case_id", "referred_from_case_ids", "reference_direction",
    "cited_by_fst_case_ids", "cites_fst_case_ids", "referred_from_site_ids",
    "referred_from_citations", "site_id", "citation", "year", "reporter",
    "page", "court", "case_name_full", "petitioner", "respondent",
    "appeal_number", "decision_date", "bench_members", "outcome",
    "authored_by", "summary", "questions_json", "laws_json", "keywords",
    "precedents_json", "cited_by_json", "full_text", "source_url", "enriched",
]


def run_validation():
    print("=" * 75)
    print("REFERRED CASES COLLECTION: DATA FORMAT & INTEGRITY VALIDATION")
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

    # Load FST IDs, Manifest, CSV, DB
    with open(FST_CSV, encoding="utf-8-sig", newline="") as f:
        fst_ids = {str(r["id"]).strip() for r in csv.DictReader(f) if str(r.get("id", "")).strip()}

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    manifest_ids = {int(m["case_id"]) for m in manifest}

    with open(REF_CSV, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        csv_fields = list(reader.fieldnames)
        ref_rows = list(reader)

    # 1. File & Schema Completeness
    print("\n[1] Completeness & Schema")
    check("CSV file exists", REF_CSV.exists())
    check("SQLite DB exists", REF_DB.exists())
    check("All 30 expected columns present in exact order", csv_fields == EXPECTED_COLS, f"Found {len(csv_fields)} cols")
    check("Row count matches manifest (1,909)", len(ref_rows) == len(manifest_ids) == 1909, f"CSV={len(ref_rows)}, Manifest={len(manifest_ids)}")

    snap_ids = {int(p.stem) for p in SNAP_DIR.glob("*.html") if p.stem.isdigit()}
    check("All 1,909 raw HTML snapshots saved on disk", snap_ids == manifest_ids, f"Snapshots={len(snap_ids)}")

    # 2. Primary Key & Foreign Key Constraints
    print("\n[2] Primary Key & Foreign Key Relational Integrity")
    pks = [int(r["case_id"]) for r in ref_rows if str(r.get("case_id", "")).isdigit()]
    check("Primary Key (case_id) valid integer & 100% unique", len(pks) == 1909 and len(set(pks)) == 1909)
    check("Primary Keys match manifest IDs 1:1", set(pks) == manifest_ids)

    bad_fks = 0
    dir_mismatches = 0
    total_fk_links = 0
    for r in ref_rows:
        all_fks = [x.strip() for x in (r.get("referred_from_case_ids") or "").split(";") if x.strip()]
        cited_by_fks = [x.strip() for x in (r.get("cited_by_fst_case_ids") or "").split(";") if x.strip()]
        cites_fks = [x.strip() for x in (r.get("cites_fst_case_ids") or "").split(";") if x.strip()]
        if not all_fks:
            bad_fks += 1
        for fk in all_fks:
            total_fk_links += 1
            if fk not in fst_ids:
                bad_fks += 1
        d = r.get("reference_direction")
        expected_d = "both" if (cited_by_fks and cites_fks) else ("cited_by_fst" if cited_by_fks else "cites_fst")
        if d != expected_d:
            dir_mismatches += 1

    check(f"All {total_fk_links} Foreign Keys exist in fst_cases.csv(id)", bad_fks == 0, f"Invalid FKs: {bad_fks}")
    check("Reference direction labels match directional FK columns", dir_mismatches == 0, f"Mismatches: {dir_mismatches}")

    # 3. Text Hygiene, Stubs & Metadata Formats
    print("\n[3] Judgment Text Hygiene & Field Formatting")
    html_leaks = 0
    short_enriched = 0
    bad_stubs = 0
    missing_cite = 0
    missing_court = 0
    bad_urls = 0
    bad_years = 0

    for r in ref_rows:
        cid = int(r["case_id"])
        enr = str(r.get("enriched", ""))
        ft = r.get("full_text", "")
        if enr == "1":
            if len(ft) < 30:
                short_enriched += 1
            if HTML_TAG_RE.search(ft):
                html_leaks += 1
        elif enr == "0":
            snap_html = (SNAP_DIR / f"{cid}.html").read_text(encoding="utf-8", errors="ignore")
            if "No judgment text available" not in snap_html:
                bad_stubs += 1
        else:
            bad_stubs += 1

        if not (r.get("citation") or "").strip():
            missing_cite += 1
        if not (r.get("court") or "").strip():
            missing_court += 1
        if not (r.get("source_url") or "").startswith("https://pakistancaselaw.com/case/"):
            bad_urls += 1
        yr = (r.get("year") or "").strip()
        if yr and (not yr.isdigit() or not (1947 <= int(yr) <= 2026)):
            bad_years += 1

    check("Zero raw HTML markup tags leaked into full_text", html_leaks == 0, f"Leaks={html_leaks}")
    check("All enriched=1 rows have valid judgment text (>=30 chars)", short_enriched == 0, f"Short={short_enriched}")
    check("All enriched=0 rows verified as true empty stubs on source HTML", bad_stubs == 0, f"Invalid stubs={bad_stubs}")
    check("Citation present for 100% of cases", missing_cite == 0, f"Missing={missing_cite}")
    check("Source URLs formatted as canonical pakistancaselaw.com links", bad_urls == 0, f"Invalid={bad_urls}")
    check("Parsed years valid (1947-2026 where present)", bad_years == 0, f"Invalid years={bad_years}")
    print(f"    (Info: Cases with blank <div class='p-court'> on website: {missing_court})")

    # 4. JSON Schema & Bench Formatting
    print("\n[4] JSON Fields & Bench Formatting")
    json_errs = 0
    jj_noise = 0
    for r in ref_rows:
        for col in ["bench_members", "questions_json", "laws_json", "precedents_json", "cited_by_json"]:
            val = (r.get(col) or "").strip()
            try:
                parsed = json.loads(val)
                if not isinstance(parsed, list):
                    json_errs += 1
                elif col == "bench_members":
                    if any(x.upper().rstrip(".") in {"J", "JJ", "MEMBER", "MEMBERS", "CJ"} for x in parsed):
                        jj_noise += 1
            except Exception:
                json_errs += 1

    check("All 5 JSON columns parse as valid JSON arrays across all 1,909 rows", json_errs == 0, f"JSON errors={json_errs}")
    check("Zero J/JJ/Member suffix noise inside bench_members arrays", jj_noise == 0, f"Noisy rows={jj_noise}")

    # 5. SQLite Parity & Integrity
    print("\n[5] SQLite Database Parity & Constraints")
    con = sqlite3.connect(REF_DB)
    cur = con.cursor()
    integrity = cur.execute("PRAGMA integrity_check").fetchall()
    fk_check = cur.execute("PRAGMA foreign_key_check").fetchall()
    db_rows = {
        r[0]: (r[1], r[2], len(r[3] or ""), str(r[4]))
        for r in cur.execute("SELECT case_id, citation, court, full_text, enriched FROM referred_cases").fetchall()
    }
    edge_cnt = cur.execute("SELECT COUNT(*) FROM referred_case_edges").fetchone()[0]
    con.close()

    check("SQLite integrity_check is OK", integrity == [("ok",)])
    check("SQLite foreign_key_check has 0 errors", len(fk_check) == 0, f"Errors={fk_check}")
    parity_errs = sum(
        1 for r in ref_rows
        if db_rows.get(int(r["case_id"])) != (r["citation"], r["court"], len(r["full_text"]), str(r["enriched"]))
    )
    check("100% 1:1 parity between referred_cases.db and referred_cases.csv", parity_errs == 0, f"Mismatches={parity_errs}")
    check(f"Normalized SQLite edge table populated ({edge_cnt} rows)", edge_cnt > 4000)

    print("\n" + "=" * 75)
    print(f"VALIDATION RESULT: {passed} / {total} CHECKS PASSED")
    print("=" * 75)
    return passed == total


if __name__ == "__main__":
    ok = run_validation()
    sys.exit(0 if ok else 1)
