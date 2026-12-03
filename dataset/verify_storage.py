import sqlite3
import csv
import json
import os
from pathlib import Path

HERE = Path(".")
DB_FILE = HERE / "fst.db"
CSV_FILE = HERE / "fst_cases.csv"
SNAP_DIR = HERE / "snapshots"

# Recent site_ids from v4
v4_ids = [144748, 142286, 142213, 142139, 140388, 140373, 140249, 140077, 139940, 139901, 139690, 139650, 139619]

print("=== 1. DATABASE VERIFICATION (fst.db) ===")
conn = sqlite3.connect(DB_FILE)
cur = conn.cursor()
for sid in v4_ids:
    r = cur.execute("SELECT site_id, length(full_text), outcome, precedents_json FROM cases WHERE site_id=?", (sid,)).fetchone()
    if r:
        prec_count = len(json.loads(r[3])) if r[3] else 0
        print(f"  [DB] site_id {sid}: OK | text_len={r[1]:5d} chars | outcome={r[2]!r:25s} | precedents={prec_count}")
    else:
        print(f"  [DB] site_id {sid}: NOT FOUND")

print("\n=== 2. RAW SNAPSHOTS VERIFICATION (snapshots/*.html) ===")
for sid in v4_ids:
    p = SNAP_DIR / f"{sid}.html"
    if p.exists():
        size = p.stat().st_size
        print(f"  [FILE] snapshots/{sid}.html: OK | file_size={size:6d} bytes")
    else:
        print(f"  [FILE] snapshots/{sid}.html: MISSING")

print("\n=== 3. CSV VERIFICATION (fst_cases.csv) ===")
with open(CSV_FILE, encoding='utf-8-sig', newline='') as f:
    rows = {r['site_id'].strip(): r for r in csv.DictReader(f) if r.get('site_id')}

for sid in v4_ids:
    cr = rows.get(str(sid))
    if cr:
        ft_len = len(cr.get("full_text", "").strip())
        out = cr.get("outcome", "")
        print(f"  [CSV] site_id {sid}: OK | text_len={ft_len:5d} chars | outcome={out!r}")
    else:
        print(f"  [CSV] site_id {sid}: NOT FOUND IN CSV")
