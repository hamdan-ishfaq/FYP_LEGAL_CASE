"""
google_scrape.py
================
For each FST case missing full_text:
  1. Google the citation (e.g. "2021 PLJ Tr.C. (Services) 32")
  2. Pick the first result that is NOT pakistancaselaw.com
  3. Navigate to that page
  4. Verify the case by matching petitioner/respondent names
  5. Save a full-page screenshot  → snapshots/{site_id}.png
  6. Save the raw HTML snapshot   → snapshots/{site_id}.html
  7. Extract full judgment text
  8. Write to fst_cases.csv + fst.db

Usage:
    python google_scrape.py              # all missing
    python google_scrape.py --limit 10   # first N
    python google_scrape.py --resume     # skip done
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
import urllib.parse
from html import unescape
from pathlib import Path

HERE      = Path(__file__).parent
CSV_FILE  = HERE / "fst_cases.csv"
DB_FILE   = HERE / "fst.db"
PROG_FILE = HERE / "scrape_progress.json"
ERR_FILE  = HERE / "scrape_errors.csv"
LOG_FILE  = HERE / "google_scrape_run.log"
SNAP_DIR  = HERE / "snapshots"
SNAP_DIR.mkdir(exist_ok=True)

SKIP_DOMAINS = ["pakistancaselaw.com", "google.com", "google.com.pk",
                "accounts.google", "webcache", "translate.google"]

# Preferred domains — known Pakistan legal databases
PREFERRED_DOMAINS = [
    "nasirlawsite.com", "pakistanlawsite.com", "plc.com.pk",
    "lhclibrary.org", "punjablaws.gov.pk", "supremecourt.gov.pk",
    "pljlawsite.com", "judicialpk.com", "pakistancode.gov.pk",
    "nllp.com.pk", "khyberpakhtunkhwa.gov.pk",
]

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
import functools
_orig_print = print
print = functools.partial(_orig_print, flush=True)

class Tee:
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

# ---------------------------------------------------------------------------
# User-Agent pool
# ---------------------------------------------------------------------------
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 Edg/124.0.0.0",
]

# ---------------------------------------------------------------------------
# HTML extraction
# ---------------------------------------------------------------------------
TAG_RE = re.compile(r'<[^>]+>')

def strip_tags(s):
    s = TAG_RE.sub(' ', s)
    s = unescape(s)
    s = re.sub(r'\s+', ' ', s)
    return s.strip()

def extract_text_from_page(html: str) -> str:
    """
    Generic full-text extractor that works across multiple Pakistan legal sites.
    Tries progressively broader selectors.
    """
    # 1. pakistancaselaw-style <section class="body">
    m = re.search(r'<section[^>]*class="[^"]*body[^"]*"[^>]*>(.*?)</section>', html, re.DOTALL | re.I)
    if m:
        t = strip_tags(m.group(1))
        if len(t) > 500:
            return t

    # 2. <article> or <div class="judgment*">
    for pat in [
        r'<article[^>]*>(.*?)</article>',
        r'<div[^>]*class="[^"]*judgment[^"]*"[^>]*>(.*?)</div>',
        r'<div[^>]*class="[^"]*case-?body[^"]*"[^>]*>(.*?)</div>',
        r'<div[^>]*class="[^"]*content[^"]*"[^>]*>(.*?)</div>',
        r'<div[^>]*id="[^"]*judgment[^"]*"[^>]*>(.*?)</div>',
        r'<div[^>]*id="[^"]*content[^"]*"[^>]*>(.*?)</div>',
    ]:
        m = re.search(pat, html, re.DOTALL | re.I)
        if m:
            t = strip_tags(m.group(1))
            if len(t) > 500:
                return t

    # 3. Largest <p> block cluster (last resort)
    paragraphs = re.findall(r'<p[^>]*>(.*?)</p>', html, re.DOTALL | re.I)
    if paragraphs:
        big = [strip_tags(p) for p in paragraphs if len(strip_tags(p)) > 100]
        if big:
            combined = ' '.join(big)
            if len(combined) > 500:
                return combined

    return ""

def verify_case(html: str, petitioner: str, respondent: str) -> float:
    """
    Returns a confidence score 0–1 that the page is about this case.
    Checks for petitioner/respondent name fragments in the page text.
    """
    text_lower = strip_tags(html).lower()
    score = 0.0

    # Extract first meaningful word (≥4 chars) from petitioner and respondent
    def keywords(name):
        words = re.findall(r'\b[a-zA-Z]{4,}\b', name or '')
        return [w.lower() for w in words[:3]]

    pet_kw  = keywords(petitioner)
    resp_kw = keywords(respondent)

    for kw in pet_kw:
        if kw in text_lower:
            score += 0.5 / max(len(pet_kw), 1)
    for kw in resp_kw:
        if kw in text_lower:
            score += 0.5 / max(len(resp_kw), 1)

    return min(score, 1.0)

# ---------------------------------------------------------------------------
# Google search result parsing
# ---------------------------------------------------------------------------
def parse_search_results_legacy(html: str) -> list[dict]:
    """Legacy — kept for reference only."""
    return []

def rank_results(results: list[dict]) -> list[dict]:
    """Put preferred legal domains first."""
    def score(r):
        for i, domain in enumerate(PREFERRED_DOMAINS):
            if domain in r["url"]:
                return i
        return len(PREFERRED_DOMAINS)
    return sorted(results, key=score)

# ---------------------------------------------------------------------------
# DB helpers
# ---------------------------------------------------------------------------
def db_save(con, site_id, full_text, outcome="", source_domain=""):
    row = con.execute('SELECT id FROM cases WHERE site_id=?', (site_id,)).fetchone()
    if not row:
        return False
    cid = row[0]
    updates = "full_text=?, enriched=1, updated_at=datetime('now')"
    params  = [full_text]
    if outcome:
        updates += ", outcome=?"
        params.append(outcome)
    if source_domain:
        updates += ", notes=?"
        params.append(f"scraped_from:{source_domain}")
    params.append(cid)
    con.execute(f"UPDATE cases SET {updates} WHERE id=?", params)
    return True

# ---------------------------------------------------------------------------
# CSV helpers
# ---------------------------------------------------------------------------
def load_csv():
    with open(CSV_FILE, encoding='utf-8-sig', newline='') as f:
        reader     = csv.DictReader(f)
        fieldnames = reader.fieldnames
        rows       = list(reader)
    return rows, fieldnames

def save_csv(rows, fieldnames):
    tmp = CSV_FILE.with_suffix('.tmp')
    with open(tmp, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(CSV_FILE)

def load_progress():
    if PROG_FILE.exists():
        return json.load(open(PROG_FILE))
    return {"done": [], "failed": []}

def save_progress(prog):
    json.dump(prog, open(PROG_FILE, 'w'))

def log_error(site_id, url, reason):
    write_hdr = not ERR_FILE.exists()
    with open(ERR_FILE, 'a', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        if write_hdr:
            w.writerow(['site_id', 'url', 'reason', 'ts'])
        w.writerow([site_id, url, reason, time.strftime('%Y-%m-%dT%H:%M:%S')])

# ---------------------------------------------------------------------------
# Core logic
# ---------------------------------------------------------------------------
async def search_duckduckgo(page, citation: str) -> list[dict]:
    """Search DuckDuckGo — no captcha, headless-friendly."""
    query   = f'"{citation}" "Federal Service Tribunal" judgment'
    encoded = urllib.parse.quote(query)
    url     = f"https://duckduckgo.com/?q={encoded}&kl=us-en&ia=web"
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=20_000)
        await asyncio.sleep(random.uniform(2, 3))
        html = await page.content()
        return parse_search_results(html, engine="ddg")
    except Exception as e:
        print(f"  ⚡ DuckDuckGo error: {e}")
        return []

async def search_bing(page, citation: str) -> list[dict]:
    """Bing fallback search."""
    query   = f'"{citation}" Federal Service Tribunal judgment'
    encoded = urllib.parse.quote(query)
    url     = f"https://www.bing.com/search?q={encoded}&count=10"
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=20_000)
        await asyncio.sleep(random.uniform(1.5, 2.5))
        html = await page.content()
        return parse_search_results(html, engine="bing")
    except Exception as e:
        print(f"  ⚡ Bing error: {e}")
        return []

def parse_search_results(html: str, engine: str) -> list[dict]:
    """Extract result URLs from DuckDuckGo or Bing SERP HTML."""
    results = []

    if engine == "ddg":
        # DuckDuckGo uses data-href or href on result links
        patterns = [
            r'<a[^>]+class="[^"]*result__a[^"]*"[^>]+href="(https?://[^"]+)"[^>]*>([^<]{5,200})',
            r'href="(https?://[^"]+)"[^>]*>\s*<span[^>]*>([^<]{5,200})',
            r'<h2[^>]*>[^<]*<a[^>]+href="(https?://[^"]+)"[^>]*>([^<]{5,200})',
        ]
    else:  # bing
        patterns = [
            r'<a[^>]+href="(https?://[^"]+)"[^>]*>\s*<h2[^>]*>([^<]{5,200})',
            r'<h2[^>]*>[^<]*<a[^>]+href="(https?://[^"]+)"[^>]*>([^<]{5,200})',
            r'<cite[^>]*>([^<]+)</cite>.*?<a[^>]+href="(https?://[^"]+)"',
        ]

    seen = set()
    for pat in patterns:
        for m in re.finditer(pat, html, re.DOTALL):
            url   = unescape(m.group(1))
            title = strip_tags(m.group(2)) if engine != "bing" or not pat.startswith('<cite') else url
            if any(skip in url for skip in SKIP_DOMAINS):
                continue
            if url not in seen and url.startswith("http"):
                seen.add(url)
                results.append({"url": url, "title": title.strip()})

    # Also try generic href pattern as a catch-all
    if len(results) < 3:
        for m in re.finditer(r'href="(https?://(?!(?:www\.)?(?:google|bing|duckduckgo|youtube|facebook|twitter)[./])[^"&]{10,})"', html):
            url = unescape(m.group(1))
            if url not in seen and not any(skip in url for skip in SKIP_DOMAINS):
                seen.add(url)
                results.append({"url": url, "title": url})

    return results[:15]

async def do_search(page, citation: str, case_name: str) -> list[dict]:
    """Try DuckDuckGo first, fall back to Bing."""
    results = await search_duckduckgo(page, citation)
    if not results:
        print(f"  🔄 DDG returned nothing, trying Bing…")
        results = await search_bing(page, citation)
    ranked = rank_results(results)
    return ranked[:8]

async def fetch_case_page(context, url: str) -> str:
    """Navigate to a case result URL and return HTML."""
    page = await context.new_page()
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=25_000)
        try:
            await page.wait_for_load_state("networkidle", timeout=8_000)
        except Exception:
            pass
        html = await page.content()
    except Exception:
        html = ""
    finally:
        await page.close()
    return html

async def scrape_all(targets: list[dict], args):
    from playwright.async_api import async_playwright

    prog     = load_progress()
    done_ids = set(str(x) for x in prog["done"])

    rows, fieldnames = load_csv()
    idx_by_sid = {r.get('site_id', '').strip(): i for i, r in enumerate(rows)}

    con = sqlite3.connect(DB_FILE)
    con.execute('PRAGMA foreign_keys=ON')

    total   = len(targets)
    success = 0
    fail    = 0

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-blink-features=AutomationControlled"],
        )

        # Shared browser context for Google searches (keeps session warm)
        google_ctx = await browser.new_context(
            user_agent=random.choice(USER_AGENTS),
            viewport={"width": 1366, "height": 768},
            locale="en-US",
        )
        google_page = await google_ctx.new_page()
        await google_page.add_init_script(
            "Object.defineProperty(navigator,'webdriver',{get:()=>undefined})"
        )

        # First visit DuckDuckGo to establish a session
        await google_page.goto("https://duckduckgo.com", wait_until="domcontentloaded", timeout=15000)
        await asyncio.sleep(random.uniform(1, 2))

        for i, target in enumerate(targets, 1):
            sid        = str(target.get('site_id', '')).strip()
            citation   = target.get('citation', '').strip()
            petitioner = target.get('petitioner', '').strip()
            respondent = target.get('respondent', '').strip()
            case_name  = target.get('case_name', '').strip()
            rid        = target.get('id', '')

            if not citation:
                print(f"[{i}/{total}] SKIP id={rid}: no citation")
                continue
            if sid in done_ids:
                print(f"[{i}/{total}] SKIP id={rid} site_id={sid}: already done")
                continue

            print(f"\n[{i}/{total}] id={rid} site_id={sid}")
            print(f"  Citation  : {citation}")
            print(f"  Petitioner: {petitioner[:60]}")

            # --- Step 1: Search (DuckDuckGo → Bing fallback) ---
            results = await do_search(google_page, citation, case_name)
            if not results:
                print(f"  ❌ No Google results")
                prog["failed"].append(int(sid) if sid.isdigit() else sid)
                fail += 1
                log_error(sid, "", "no_google_results")
                await asyncio.sleep(random.uniform(5, 10))
                continue

            print(f"  🔍 {len(results)} results found:")
            for r in results[:3]:
                print(f"      {r['url'][:80]}")

            # --- Step 2: Try each result until we get verified content ---
            full_text     = ""
            source_url    = ""
            source_domain = ""
            snap_html     = ""
            confidence    = 0.0

            # Fresh context per case (clean fingerprint, different UA)
            case_ua  = random.choice(USER_AGENTS)
            case_ctx = await browser.new_context(
                user_agent=case_ua,
                viewport={"width": random.randint(1280,1920), "height": random.randint(768,1080)},
                locale="en-US",
                timezone_id="Asia/Karachi",
                ignore_https_errors=True,
            )

            for result in results[:5]:
                url    = result["url"]
                domain = re.search(r'https?://([^/]+)', url)
                domain = domain.group(1) if domain else url

                try:
                    print(f"  → Trying: {url[:70]}")
                    html = await fetch_case_page(case_ctx, url)

                    if not html or len(html) < 1000:
                        print(f"    Too short ({len(html)} bytes), skipping")
                        continue

                    # Verify this is the right case
                    conf = verify_case(html, petitioner, respondent)
                    print(f"    Confidence: {conf:.0%}  |  HTML: {len(html)} bytes")

                    if conf < 0.25:
                        print(f"    ⚠️  Low confidence — wrong case, skipping")
                        continue

                    # Extract text
                    text = extract_text_from_page(html)
                    if len(text) < 300:
                        print(f"    ⚠️  Extracted text too short ({len(text)} chars), skipping")
                        continue

                    full_text     = text
                    source_url    = url
                    source_domain = domain
                    snap_html     = html
                    confidence    = conf
                    print(f"    ✅ Accepted! {len(full_text)} chars  conf={conf:.0%}  source={domain}")
                    break

                except Exception as e:
                    print(f"    ⚡ Error: {e}")
                    continue

            # Take screenshot of the case page (best result)
            if source_url:
                try:
                    ss_page = await case_ctx.new_page()
                    await ss_page.goto(source_url, wait_until="domcontentloaded", timeout=20000)
                    await asyncio.sleep(1)
                    ss_path = SNAP_DIR / f"{sid}.png"
                    await ss_page.screenshot(path=str(ss_path), full_page=True)
                    await ss_page.close()
                    print(f"  📸 Screenshot saved: {ss_path.name}")
                except Exception as e:
                    print(f"  ⚠️  Screenshot failed: {e}")

            await case_ctx.close()

            # Save HTML snapshot
            if snap_html and sid:
                (SNAP_DIR / f"{sid}.html").write_text(snap_html, encoding='utf-8', errors='replace')

            if full_text:
                # Update CSV
                row_idx = idx_by_sid.get(sid)
                if row_idx is not None:
                    rows[row_idx]['full_text'] = full_text
                    rows[row_idx]['notes'] = f"scraped_from:{source_domain}"

                # Update DB
                db_save(con, int(sid) if sid.isdigit() else 0, full_text, source_domain=source_domain)
                con.commit()

                prog["done"].append(int(sid) if sid.isdigit() else sid)
                done_ids.add(sid)
                success += 1
            else:
                print(f"  ❌ FAIL — no usable text found")
                prog["failed"].append(int(sid) if sid.isdigit() else sid)
                fail += 1
                log_error(sid, "", f"no_text_confidence:{confidence:.2f}")

            # Checkpoint every 5 cases
            if i % 5 == 0:
                save_progress(prog)
                save_csv(rows, fieldnames)
                print(f"  💾 Checkpoint: {success} ok / {fail} fail so far")

            # Delay: rotate Google session every 20 searches to avoid CAPTCHA
            if i % 20 == 0:
                print(f"  🔄 Rotating Google session…")
                await google_ctx.close()
                google_ctx = await browser.new_context(
                    user_agent=random.choice(USER_AGENTS),
                    viewport={"width": 1366, "height": 768},
                    locale="en-US",
                )
                google_page = await google_ctx.new_page()
                await google_page.add_init_script(
                    "Object.defineProperty(navigator,'webdriver',{get:()=>undefined})"
                )
                await google_page.goto("https://duckduckgo.com", wait_until="domcontentloaded")
                await asyncio.sleep(random.uniform(2, 4))

            # Human-like delay between cases
            delay = random.uniform(10, 20) if i % 10 != 0 else random.uniform(25, 40)
            print(f"  ⏱  waiting {delay:.0f}s…")
            await asyncio.sleep(delay)

        await google_ctx.close()
        await browser.close()

    save_progress(prog)
    save_csv(rows, fieldnames)
    con.close()

    print(f"\n{'='*60}")
    print(f"Done. {success} scraped, {fail} failed out of {total} targets.")
    print(f"Snapshots: {SNAP_DIR}")
    print(f"CSV: {CSV_FILE}")

# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--limit',  type=int, default=0)
    parser.add_argument('--resume', action='store_true')
    args = parser.parse_args()

    rows, _ = load_csv()
    missing = [r for r in rows
               if not r.get('full_text', '').strip() and r.get('citation', '').strip()]
    if args.limit:
        missing = missing[:args.limit]

    print(f"{'='*60}")
    print(f"google_scrape.py — {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Targets: {len(missing)} cases missing full_text")
    print(f"{'='*60}\n")

    if not missing:
        print("Nothing to do.")
        return

    asyncio.run(scrape_all(missing, args))

if __name__ == '__main__':
    main()
