import re
import json
import sqlite3
import csv
from pathlib import Path

HERE = Path(".")
LOG_FILE = HERE / "regional_scrape_run.log"
DB_FILE = HERE / "fst.db"
CSV_FILE = HERE / "fst_cases.csv"
PROG_FILE = HERE / "scrape_progress.json"

log_text = LOG_FILE.read_text(encoding='utf-8', errors='ignore')

# 1. Find all FAILED lines in log
failed_lines = [l for l in log_text.splitlines() if "FAILED:" in l]
print(f"Total 'FAILED:' occurrences in log: {len(failed_lines)}")

# 2. Extract failed cases with context
case_blocks = re.findall(r'(\[\d+/\d+\]\s+Case site_id=(\d+)[^\n]*\n(?:(?!\[\d+/\d+\]).)*)', log_text, re.DOTALL)
if not case_blocks:
    case_blocks = re.findall(r'(\[\d+/\d+\]\s+site_id=(\d+)[^\n]*\n(?:(?!\[\d+/\d+\]).)*)', log_text, re.DOTALL)

failed_cases = {}
for block, sid in case_blocks:
    if "FAILED" in block:
        # Determine failure reason
        reasons = []
        if "HTTP 429" in block or "429: Too Many Requests" in block:
            reasons.append("Rate Limited (HTTP 429)")
        if "timed out" in block:
            reasons.append("Proxy Timeouts")
        if "Tunnel connection failed" in block:
            reasons.append("Proxy Tunnel Failed")
        if "No connection could be made" in block:
            reasons.append("Proxy Connection Refused")
        if "Bulk read block" in block or "Bulk downloading" in block:
            reasons.append("Bulk Reading Block")
        if "Body section missing" in block or "no body found" in block:
            reasons.append("Empty/Missing Body in HTML")
        if not reasons:
            reasons.append("Unknown/Other")
        failed_cases[int(sid)] = {
            "reasons": reasons,
            "snippet": block.strip()
        }

print(f"\nUnique case IDs that failed in log: {len(failed_cases)}")

# 3. Check which of these failed cases are ALREADY solved/enriched in DB
conn = sqlite3.connect(DB_FILE)
cur = conn.cursor()
solved_ids = set()
still_missing_ids = []

for sid in failed_cases:
    r = cur.execute("SELECT id, length(full_text) FROM cases WHERE site_id=? AND length(full_text) > 50", (sid,)).fetchone()
    if r:
        solved_ids.add(sid)
    else:
        still_missing_ids.append(sid)

print(f"Failed cases already enriched in subsequent runs: {len(solved_ids)}")
print(f"Failed cases STILL missing full_text: {len(still_missing_ids)}")

print("\n--- Summary of Failure Reasons for the STILL MISSING cases ---")
reason_counts = {}
for sid in still_missing_ids:
    r_list = failed_cases[sid]["reasons"]
    for r in r_list:
        reason_counts[r] = reason_counts.get(r, 0) + 1

for r, count in reason_counts.items():
    print(f"  {r}: {count} cases")

print("\n--- Details of STILL MISSING failed cases (sample up to 10) ---")
for sid in still_missing_ids[:10]:
    print(f"Case {sid}: reasons={failed_cases[sid]['reasons']}")
    # Print the last 3 lines of the case block
    lines = failed_cases[sid]['snippet'].splitlines()
    for l in lines[-4:]:
        print(f"    {l}")
    print()

# 4. Check total dataset status
total_db = cur.execute("SELECT COUNT(*) FROM cases WHERE length(full_text) > 50").fetchone()[0]
total_missing = cur.execute("SELECT COUNT(*) FROM cases WHERE full_text IS NULL OR length(full_text) <= 50").fetchone()[0]
print(f"\n=== OVERALL DATASET STATUS ===")
print(f"Total Enriched in DB: {total_db}")
print(f"Total Missing in DB: {total_missing}")
print(f"Total in Dataset: {total_db + total_missing}")
