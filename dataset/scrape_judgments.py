"""
scrape_judgments.py
====================
Fetches the full judgment text for all FST cases that are missing `full_text`
in fst_cases.csv.

Strategy:
  - Playwright (Chromium, headless) with realistic browser fingerprints
  - Rotating User-Agent strings + Accept-Language / platform headers
  - Randomised human-like delays between requests
  - Automatic retry (up to 3x) on network / parse failure
  - Progress checkpoint: writes a JSON sidecar so interrupted runs resume

Output:
  - Updates fst_cases.csv in-place (adds full_text column)
  - Updates fst.db (sets full_text + enriched=1)
  - Writes scrape_progress.json (checkpoint)
  - Writes scrape_errors.csv  (failed site_ids for manual review)

Usage:
    python scrape_judgments.py              # scrape all missing
    python scrape_judgments.py --limit 50   # scrape first N missing rows
    python scrape_judgments.py --resume     # skip already-checkpointed rows
"""

import argparse
import asyncio
import csv
import json
import os
import random
import re
import sqlite3
import sys
import time
from html import unescape
from pathlib import Path

# Force unbuffered output so logs appear immediately
import functools
_orig_print = print
print = functools.partial(_orig_print, flush=True)

LOG_FILE = Path(__file__).parent / "scrape_run.log"

class Tee:
    """Write to both stdout and a log file simultaneously."""
    def __init__(self, path):
        self._file = open(path, 'a', encoding='utf-8', buffering=1)
        self._stdout = sys.stdout
    def write(self, data):
        self._stdout.write(data)
        self._file.write(data)
    def flush(self):
        self._stdout.flush()
        self._file.flush()
    def fileno(self):
        return self._stdout.fileno()

sys.stdout = Tee(LOG_FILE)
sys.stderr = sys.stdout

HERE      = Path(__file__).parent
CSV_FILE  = HERE / "fst_cases.csv"
DB_FILE   = HERE / "fst.db"
PROG_FILE = HERE / "scrape_progress.json"
ERR_FILE  = HERE / "scrape_errors.csv"

BASE_URL  = "https://pakistancaselaw.com"

# ---------------------------------------------------------------------------
# Rotating user-agent pool (desktop Chrome / Firefox / Edge)
# ---------------------------------------------------------------------------
USER_AGENTS = [
    # Chrome Windows
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.6261.129 Safari/537.36",
    # Chrome macOS
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_4_1) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    # Firefox Windows
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:124.0) Gecko/20100101 Firefox/124.0",
    # Edge
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 Edg/124.0.0.0",
    # Safari macOS
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4_1) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4.1 Safari/605.1.15",
]

ACCEPT_LANGUAGES = [
    "en-US,en;q=0.9",
    "en-GB,en;q=0.9",
    "en-US,en;q=0.9,ur;q=0.7",
    "en-US,en;q=0.8,pk;q=0.5",
]

# ---------------------------------------------------------------------------
# HTML helpers (same logic as parse_case_html.py)
# ---------------------------------------------------------------------------
TAG_RE = re.compile(r'<[^>]+>')

def strip_tags(s: str) -> str:
    s = TAG_RE.sub(' ', s)
    s = unescape(s)
    s = re.sub(r'\s+', ' ', s)
    return s.strip()

def extract_full_text(html: str) -> str:
    """Pull plain-text judgment body from the case page HTML."""
    m = re.search(r'<section class="body"[^>]*>(.*?)</section>', html, re.DOTALL)
    if m:
        return strip_tags(m.group(1))
    # Fallback: look for article body
    m = re.search(r'<article[^>]*>(.*?)</article>', html, re.DOTALL)
    if m:
        return strip_tags(m.group(1))
    return ""

def extract_outcome(html: str) -> str:
    m = re.search(r'<div class="p-more">(.*?)</div>', html, re.DOTALL)
    if not m:
        return ""
    text = strip_tags(m.group(1))
    om = re.search(r'Result:\s*(.+)', text, re.I)
    if not om:
        return ""
    r = om.group(1).strip().lower()
    if 'allow' in r:
        return 'allowed'
    if 'dismiss' in r:
        return 'dismissed'
    if 'partly' in r or 'partial' in r:
        return 'partly allowed'
    return om.group(1).strip()

def extract_precedents(html: str):
    m = re.search(r'<section class="body"[^>]*>(.*?)</section>', html, re.DOTALL)
    prec = []
    if m:
        for cm in re.finditer(r'<a class="cl" href="/case/(\d+)/([^"]+)">([^<]+)</a>', m.group(1)):
            prec.append({
                "citation": unescape(cm.group(3).strip()),
                "site_id":  int(cm.group(1)),
                "name":     "",
            })
    return prec

# ---------------------------------------------------------------------------
# DB helpers
# ---------------------------------------------------------------------------
def db_save_fulltext(con: sqlite3.Connection, site_id: int, full_text: str,
                     outcome: str = "", precedents=None):
    row = con.execute('SELECT id FROM cases WHERE site_id=?', (site_id,)).fetchone()
    if not row:
        return False
    cid = row[0]
    updates = "full_text=?, enriched=1, updated_at=datetime('now')"
    params  = [full_text]
    if outcome:
        updates += ", outcome=?"
        params.append(outcome)
    if precedents is not None:
        updates += ", precedents_json=?"
        params.append(json.dumps(precedents, ensure_ascii=False))
    params.append(cid)
    con.execute(f"UPDATE cases SET {updates} WHERE id=?", params)
    if precedents:
        for p in precedents:
            con.execute(
                'INSERT OR REPLACE INTO precedents(case_id, cited_citation, cited_name) VALUES (?,?,?)',
                (cid, p['citation'], p.get('name', ''))
            )
    return True

# ---------------------------------------------------------------------------
# CSV helpers
# ---------------------------------------------------------------------------
def load_csv():
    rows = []
    with open(CSV_FILE, encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        for r in reader:
            rows.append(r)
    return rows, fieldnames

def save_csv(rows, fieldnames):
    tmp = CSV_FILE.with_suffix('.tmp')
    with open(tmp, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(CSV_FILE)

# ---------------------------------------------------------------------------
# Progress checkpoint
# ---------------------------------------------------------------------------
def load_progress() -> dict:
    if PROG_FILE.exists():
        with open(PROG_FILE) as f:
            return json.load(f)
    return {"done": [], "failed": []}

def save_progress(prog: dict):
    with open(PROG_FILE, 'w') as f:
        json.dump(prog, f)

# ---------------------------------------------------------------------------
# Error log
# ---------------------------------------------------------------------------
def log_error(site_id, url, reason):
    write_header = not ERR_FILE.exists()
    with open(ERR_FILE, 'a', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        if write_header:
            w.writerow(['site_id', 'url', 'reason', 'ts'])
        w.writerow([site_id, url, reason, time.strftime('%Y-%m-%dT%H:%M:%S')])

# ---------------------------------------------------------------------------
# Core scraper
# ---------------------------------------------------------------------------
BAN_MSG = "Bulk downloading is not permitted"

class BannedException(Exception):
    """Raised when the site returns a bulk-download ban response."""
    pass

async def fetch_judgment(page, url: str, ua: str) -> tuple[str, str, list]:
    """Navigate to url and return (full_text, outcome, precedents)."""
    await page.set_extra_http_headers({
        "Accept":          "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": random.choice(ACCEPT_LANGUAGES),
        "Accept-Encoding": "gzip, deflate, br",
        "Cache-Control":   "no-cache",
        "Pragma":          "no-cache",
        "Sec-Fetch-Dest":  "document",
        "Sec-Fetch-Mode":  "navigate",
        "Sec-Fetch-Site":  "none",
        "Upgrade-Insecure-Requests": "1",
    })
    await page.goto(url, wait_until="domcontentloaded", timeout=30_000)

    # Wait for the judgment body to appear
    try:
        await page.wait_for_selector('section.body', timeout=15_000)
    except Exception:
        pass  # may not exist for some cases; extract whatever we got

    html = await page.content()

    # Detect IP ban / bulk-download block
    if BAN_MSG in html:
        # Extract the "Refused until" datetime if present
        m = re.search(r'Refused until ([0-9\- :UTC]+)', html)
        ban_until = m.group(1).strip() if m else "unknown"
        raise BannedException(f"Site ban active until: {ban_until}")

    full_text  = extract_full_text(html)
    outcome    = extract_outcome(html)
    precedents = extract_precedents(html)
    return full_text, outcome, precedents


async def scrape_all(targets: list[dict], args):
    from playwright.async_api import async_playwright

    prog = load_progress()
    done_ids  = set(str(x) for x in prog["done"])
    fail_ids  = set(str(x) for x in prog["failed"])

    # Load CSV into memory for fast indexed update
    rows, fieldnames = load_csv()
    # Build index: site_id → row index
    idx_by_siteid = {}
    for i, r in enumerate(rows):
        sid = r.get('site_id', '').strip()
        if sid:
            idx_by_siteid[sid] = i

    # Connect to DB
    con = sqlite3.connect(DB_FILE)
    con.execute('PRAGMA foreign_keys=ON')

    total   = len(targets)
    success = 0
    fail    = 0

    async with async_playwright() as pw:
        # Launch Chromium – headless with realistic viewport
        browser = await pw.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-blink-features=AutomationControlled",
                "--disable-infobars",
                "--disable-dev-shm-usage",
            ],
        )

        for i, target in enumerate(targets, 1):
            sid  = str(target.get('site_id', '')).strip()
            url  = target.get('source_url', '').strip()
            rid  = target.get('id', '')

            if not sid or not url:
                print(f"[{i}/{total}] SKIP id={rid}: no site_id or url")
                continue
            if sid in done_ids:
                print(f"[{i}/{total}] SKIP id={rid} site_id={sid}: already done")
                continue

            # Rotate UA for each request
            ua = random.choice(USER_AGENTS)

            # Create a fresh browser context per request (clean cookies/fingerprint)
            context = await browser.new_context(
                user_agent=ua,
                viewport={"width": random.randint(1280, 1920), "height": random.randint(768, 1080)},
                locale="en-US",
                timezone_id="Asia/Karachi",
                java_script_enabled=True,
            )
            page = await context.new_page()

            # Hide webdriver flag
            await page.add_init_script(
                "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
            )

            full_text  = ""
            outcome    = ""
            precedents = []
            fetched    = False
            banned     = False

            for attempt in range(1, 4):  # up to 3 retries
                try:
                    full_text, outcome, precedents = await fetch_judgment(page, url, ua)
                    if full_text.strip():
                        fetched = True
                        break
                    else:
                        print(f"  attempt {attempt}: empty body, retrying…")
                        await asyncio.sleep(random.uniform(8, 15))
                except BannedException as e:
                    print(f"\n⛔  BAN DETECTED: {e}")
                    print("    Stopping scraper — resume after ban lifts.")
                    banned = True
                    break
                except Exception as e:
                    print(f"  attempt {attempt} error: {e}")
                    await asyncio.sleep(random.uniform(5, 12))

            await context.close()

            if banned:
                # Save everything we have so far and exit cleanly
                save_progress(prog)
                save_csv(rows, fieldnames)
                con.commit()
                con.close()
                print(f"\nSaved checkpoint. {success} scraped, {fail} failed before ban.")
                print("Re-run after ban lifts: python scrape_judgments.py --resume")
                await browser.close()
                return

            if fetched:
                # --- Update CSV row ---
                row_idx = idx_by_siteid.get(sid)
                if row_idx is not None:
                    rows[row_idx]['full_text'] = full_text
                    if outcome and not rows[row_idx].get('outcome', '').strip():
                        rows[row_idx]['outcome'] = outcome
                    if precedents and not rows[row_idx].get('precedents_json', '').strip():
                        rows[row_idx]['precedents_json'] = json.dumps(precedents, ensure_ascii=False)

                # --- Update DB ---
                db_save_fulltext(con, int(sid), full_text, outcome, precedents)
                con.commit()

                prog["done"].append(int(sid))
                done_ids.add(sid)
                success += 1
                print(f"[{i}/{total}] OK   id={rid} site_id={sid}  chars={len(full_text)}")
            else:
                prog["failed"].append(int(sid))
                fail_ids.add(sid)
                fail += 1
                log_error(sid, url, "empty_after_retries")
                print(f"[{i}/{total}] FAIL id={rid} site_id={sid}")

            # Save progress checkpoint every 5 cases
            if i % 5 == 0:
                save_progress(prog)
                save_csv(rows, fieldnames)
                print(f"  >>> checkpoint saved ({success} ok / {fail} fail so far)")

            # Longer human-like delays to avoid re-triggering the ban:
            # 15–35 s normally; 60–90 s every 10 pages
            if i % 10 == 0:
                delay = random.uniform(60, 90)
                print(f"  [cooldown {delay:.0f}s — letting server breathe]")
            else:
                delay = random.uniform(15.0, 35.0)
            print(f"  [waiting {delay:.0f}s…]")
            await asyncio.sleep(delay)

        await browser.close()

    # Final save
    save_progress(prog)
    save_csv(rows, fieldnames)
    con.close()
    print(f"\nDone. {success} scraped, {fail} failed out of {total} targets.")
    print(f"CSV written: {CSV_FILE}")
    print(f"Errors log:  {ERR_FILE}")

# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--limit',  type=int, default=0,  help='Only scrape first N missing cases')
    parser.add_argument('--resume', action='store_true',   help='Skip already-done IDs in progress file')
    args = parser.parse_args()

    rows, _ = load_csv()
    missing  = [r for r in rows if not r.get('full_text', '').strip() and r.get('site_id', '').strip()]

    if args.limit:
        missing = missing[:args.limit]

    print(f"Targets: {len(missing)} cases missing full_text")
    if not missing:
        print("Nothing to do.")
        return

    asyncio.run(scrape_all(missing, args))

if __name__ == '__main__':
    main()
