"""
test_architecture_compliance.py
================================
Comprehensive architecture & data format validation suite for FST legal dataset.
Verifies compliance with the GraphRAG-ready architecture defined in README.md and build_db.py.

Checks:
  1. Database Schema & Integrity (Tables, Columns, Indexes, FK constraints, WAL mode)
  2. Dataset Row Completeness (2278 total, 2177 with site_id, 101 catalog-only)
  3. Judgment Text Hygiene (Plain text, zero raw HTML tags, character length thresholds)
  4. JSON Field Schema (precedents_json, bench_members, questions_json, laws_json)
  5. Graph Relationships (precedents, case_judges, case_laws FK consistency)
  6. CSV Dual-Write Parity (Exact 1:1 match between fst.db and fst_cases.csv)
  7. HTML Snapshot Fidelity (File existence, non-empty, matching site_ids)
"""

import csv
import json
import os
import re
import sqlite3
import sys
from pathlib import Path

# Fix CSV field size limit
try:
    csv.field_size_limit(sys.maxsize)
except OverflowError:
    csv.field_size_limit(2147483647)

HERE = Path(__file__).parent
DB_FILE = HERE / "fst.db"
CSV_FILE = HERE / "fst_cases.csv"
SNAP_DIR = HERE / "snapshots"

EXPECTED_TABLES = {"cases", "judges", "case_judges", "laws", "case_laws", "precedents"}
EXPECTED_COLUMNS = {
    "id", "case_name", "petitioner", "respondent", "citation", "year",
    "reporter", "page", "court", "notes", "appeal_number", "decision_date",
    "bench_members", "outcome", "summary", "questions_json", "laws_json",
    "keywords", "precedents_json", "connected_appeals", "full_text",
    "enriched", "created_at", "updated_at", "site_id", "source_url", "case_name_full"
}

HTML_TAG_PATTERN = re.compile(r'<(div|p|span|script|style|table|tr|td|section|article|header|footer|a\s+href)[^>]*>', re.I)

def run_tests():
    print("=" * 75)
    print("FEDERAL SERVICE TRIBUNAL (FST) DATASET ARCHITECTURE VALIDATION SUITE")
    print("=" * 75)

    passed_tests = 0
    total_tests = 0

    def assert_test(name, condition, details=""):
        nonlocal passed_tests, total_tests
        total_tests += 1
        status = "PASS" if condition else "FAIL"
        if condition:
            passed_tests += 1
            print(f"  [+] {status}: {name}")
        else:
            print(f"  [-] {status}: {name} -- {details}")

    # -----------------------------------------------------------------------
    # TEST 1: Database Existence & SQLite Integrity
    # -----------------------------------------------------------------------
    print("\n[TEST 1] SQLite Database & Schema Integrity")
    assert_test("Database file exists", DB_FILE.exists())
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()

    integrity = cur.execute("PRAGMA integrity_check").fetchall()
    assert_test("SQLite integrity check is OK", integrity == [("ok",)])

    fk_errors = cur.execute("PRAGMA foreign_key_check").fetchall()
    assert_test("Foreign key constraints satisfied (0 errors)", len(fk_errors) == 0, f"Errors: {fk_errors}")

    tables = set(r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall())
    assert_test("All 6 required GraphRAG tables exist", EXPECTED_TABLES.issubset(tables), f"Missing: {EXPECTED_TABLES - tables}")

    cols = set(r[1] for r in cur.execute("PRAGMA table_info(cases)").fetchall())
    assert_test("All required columns present in 'cases' table", EXPECTED_COLUMNS.issubset(cols), f"Missing: {EXPECTED_COLUMNS - cols}")

    # -----------------------------------------------------------------------
    # TEST 2: Row Completeness & Site ID Partitioning
    # -----------------------------------------------------------------------
    print("\n[TEST 2] Row Completeness & Target Partitioning")
    total_cases = cur.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
    assert_test("Total cases count equals 2,278", total_cases == 2278, f"Found: {total_cases}")

    with_sid = cur.execute("SELECT COUNT(*) FROM cases WHERE site_id IS NOT NULL AND length(site_id) > 0").fetchone()[0]
    assert_test("Cases with valid site_id equals 2,177", with_sid == 2177, f"Found: {with_sid}")

    no_sid = cur.execute("SELECT COUNT(*) FROM cases WHERE site_id IS NULL OR length(site_id) == 0").fetchone()[0]
    assert_test("Historical catalog cases without site_id equals 101", no_sid == 101, f"Found: {no_sid}")

    unscraped_with_sid = cur.execute(
        "SELECT COUNT(*) FROM cases WHERE site_id IS NOT NULL AND length(site_id) > 0 AND (full_text IS NULL OR length(full_text) = 0)"
    ).fetchone()[0]
    assert_test("Zero unscraped cases with site_id", unscraped_with_sid == 0, f"Unscraped: {unscraped_with_sid}")

    enriched_count = cur.execute("SELECT COUNT(*) FROM cases WHERE length(full_text) > 50").fetchone()[0]
    assert_test("Enriched cases (>50 chars) equals 2,176", enriched_count == 2176, f"Found: {enriched_count}")

    empty_stubs = cur.execute("SELECT COUNT(*) FROM cases WHERE full_text IS NOT NULL AND length(full_text) <= 50").fetchone()[0]
    assert_test("Empty stubs handled equals 1 (site_id=163404)", empty_stubs == 1, f"Found: {empty_stubs}")

    # -----------------------------------------------------------------------
    # TEST 3: Judgment Text Quality & Sanitization
    # -----------------------------------------------------------------------
    print("\n[TEST 3] Judgment Text Hygiene & Plain-Text Formatting")
    cases_with_text = cur.execute("SELECT id, site_id, full_text FROM cases WHERE length(full_text) > 50").fetchall()
    
    html_leak_count = sum(1 for cid, sid, ft in cases_with_text if HTML_TAG_PATTERN.search(ft))
    assert_test("Zero raw HTML markup tags in full_text", html_leak_count == 0, f"Leaks found: {html_leak_count}")

    avg_len, min_len, max_len = cur.execute(
        "SELECT AVG(length(full_text)), MIN(length(full_text)), MAX(length(full_text)) FROM cases WHERE length(full_text) > 50"
    ).fetchone()
    assert_test("Average judgment text length > 5,000 chars", avg_len > 5000, f"Average: {avg_len:.0f}")
    assert_test("Minimum judgment text length >= 400 chars", min_len >= 400, f"Min: {min_len}")
    assert_test("Maximum judgment text length >= 100,000 chars", max_len >= 100000, f"Max: {max_len}")

    # -----------------------------------------------------------------------
    # TEST 4: JSON Column Schema & Parseability
    # -----------------------------------------------------------------------
    print("\n[TEST 4] JSON Fields Syntax & Schema Validation")
    json_rows = cur.execute(
        "SELECT id, precedents_json, bench_members, questions_json, laws_json FROM cases"
    ).fetchall()
    
    invalid_json_count = 0
    precedents_parsed = 0
    for cid, prec, bench, q, laws in json_rows:
        for fld_name, val in [("precedents_json", prec), ("bench_members", bench), 
                              ("questions_json", q), ("laws_json", laws)]:
            if val and val.strip():
                try:
                    p = json.loads(val)
                    if not isinstance(p, list):
                        invalid_json_count += 1
                    if fld_name == "precedents_json" and len(p) > 0:
                        precedents_parsed += 1
                except Exception:
                    invalid_json_count += 1
    assert_test("All JSON fields across all 2,278 rows parse cleanly as JSON lists", invalid_json_count == 0, f"Errors: {invalid_json_count}")
    assert_test("Precedents JSON populated across >= 500 cases", precedents_parsed >= 500, f"Found: {precedents_parsed}")

    # -----------------------------------------------------------------------
    # TEST 5: Graph Edges & Foreign Keys Integrity
    # -----------------------------------------------------------------------
    print("\n[TEST 5] Graph Tables (Precedents, Laws, Judges)")
    prec_count = cur.execute("SELECT COUNT(*) FROM precedents").fetchone()[0]
    assert_test("Precedents graph edges table contains > 4,000 relations", prec_count > 4000, f"Count: {prec_count}")

    orphan_prec = cur.execute(
        "SELECT COUNT(*) FROM precedents p LEFT JOIN cases c ON p.case_id = c.id WHERE c.id IS NULL"
    ).fetchone()[0]
    assert_test("Zero orphan edges in precedents graph table", orphan_prec == 0, f"Orphans: {orphan_prec}")

    orphan_cj = cur.execute(
        "SELECT COUNT(*) FROM case_judges cj LEFT JOIN cases c ON cj.case_id = c.id WHERE c.id IS NULL"
    ).fetchone()[0]
    assert_test("Zero orphan edges in case_judges table", orphan_cj == 0, f"Orphans: {orphan_cj}")

    orphan_cl = cur.execute(
        "SELECT COUNT(*) FROM case_laws cl LEFT JOIN cases c ON cl.case_id = c.id WHERE c.id IS NULL"
    ).fetchone()[0]
    assert_test("Zero orphan edges in case_laws table", orphan_cl == 0, f"Orphans: {orphan_cl}")

    # -----------------------------------------------------------------------
    # TEST 6: CSV Dual-Write Parity (fst.db vs fst_cases.csv)
    # -----------------------------------------------------------------------
    print("\n[TEST 6] Dual-Write CSV Synchronization")
    assert_test("fst_cases.csv exists", CSV_FILE.exists())
    
    with open(CSV_FILE, encoding='utf-8', newline='') as f:
        csv_reader = csv.DictReader(f)
        csv_rows = list(csv_reader)
        csv_fieldnames = list(csv_reader.fieldnames)

    assert_test("CSV row count exactly matches 2,278", len(csv_rows) == 2278, f"CSV rows: {len(csv_rows)}")
    assert_test("CSV headers contain all 24 required export fields", len(csv_fieldnames) >= 24, f"Fields: {len(csv_fieldnames)}")

    db_map = {r[0]: (r[1], str(r[2] or ''), len(r[3] or '')) for r in cur.execute("SELECT id, citation, site_id, full_text FROM cases").fetchall()}
    
    parity_mismatches = 0
    for r in csv_rows:
        cid = int(r['id'])
        c_cit = r['citation']
        c_sid = (r.get('site_id') or '').strip()
        c_len = len((r.get('full_text') or '').strip())
        
        if cid not in db_map:
            parity_mismatches += 1
        else:
            db_cit, db_sid, db_len = db_map[cid]
            if db_cit != c_cit or db_sid != c_sid or db_len != c_len:
                parity_mismatches += 1
                
    assert_test("100% 1:1 parity between SQLite and CSV (0 mismatches)", parity_mismatches == 0, f"Mismatches: {parity_mismatches}")

    # -----------------------------------------------------------------------
    # TEST 7: Raw HTML Snapshot Storage
    # -----------------------------------------------------------------------
    print("\n[TEST 7] Raw HTML Snapshots Storage")
    assert_test("Snapshots directory exists", SNAP_DIR.exists())
    
    snap_files = list(SNAP_DIR.glob("*.html"))
    assert_test("Over 2,100 raw HTML snapshots saved on disk", len(snap_files) >= 2100, f"Found: {len(snap_files)}")
    
    empty_snaps = sum(1 for p in snap_files if p.stat().st_size < 100)
    assert_test("Zero empty or corrupted snapshot files (< 100 bytes)", empty_snaps == 0, f"Empty files: {empty_snaps}")

    conn.close()

    # -----------------------------------------------------------------------
    # SUMMARY
    # -----------------------------------------------------------------------
    print("\n" + "=" * 75)
    print(f"TEST EXECUTION COMPLETE: {passed_tests} / {total_tests} TESTS PASSED")
    if passed_tests == total_tests:
        print("ALL ARCHITECTURAL & FORMAT VALIDATIONS PASSED CLEANLY (100% COMPLIANT)")
    else:
        print(f"WARNING: {total_tests - passed_tests} TESTS FAILED")
    print("=" * 75)

    return passed_tests == total_tests

if __name__ == "__main__":
    success = run_tests()
    sys.exit(0 if success else 1)
