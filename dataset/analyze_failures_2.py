import csv
import sqlite3
import json
from pathlib import Path

HERE = Path(".")
DB_FILE = HERE / "fst.db"
ERR_FILE = HERE / "scrape_errors.csv"
PROG_FILE = HERE / "scrape_progress.json"

conn = sqlite3.connect(DB_FILE)
cur = conn.cursor()

# 1. Check scrape_errors.csv
if ERR_FILE.exists():
    with open(ERR_FILE, encoding='utf-8', errors='ignore') as f:
        err_rows = list(csv.reader(f))
    print(f"Total entries in scrape_errors.csv: {len(err_rows)}")
    unresolved_errors = []
    for r in err_rows:
        if not r: continue
        sid = r[0].strip()
        if not sid.isdigit(): continue
        row = cur.execute("SELECT id, length(full_text) FROM cases WHERE site_id=? AND length(full_text) > 50", (sid,)).fetchone()
        if not row:
            unresolved_errors.append(r)
    print(f"Unresolved errors in scrape_errors.csv: {len(unresolved_errors)}")
    for r in unresolved_errors[:15]:
        print(f"  site_id {r[0]}: {r[2] if len(r)>2 else ''} (URL: {r[1] if len(r)>1 else ''})")
else:
    print("scrape_errors.csv does not exist.")

# 2. Check scrape_progress.json
if PROG_FILE.exists():
    prog = json.load(open(PROG_FILE))
    failed_prog = prog.get("failed", [])
    print(f"\nFailed entries in scrape_progress.json: {len(failed_prog)}")
    unresolved_prog_failed = []
    for sid in failed_prog:
        row = cur.execute("SELECT id, length(full_text) FROM cases WHERE site_id=? AND length(full_text) > 50", (sid,)).fetchone()
        if not row:
            unresolved_prog_failed.append(sid)
    print(f"Unresolved failed in scrape_progress.json: {len(unresolved_prog_failed)}")
    print(f"Sample unresolved from progress: {unresolved_prog_failed[:15]}")
