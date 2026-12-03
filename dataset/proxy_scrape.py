"""
proxy_scrape.py
===============
Full judgment scraper with:
  - Automatic free proxy pool fetching from multiple sources
  - Proxy validation (tests each against pakistancaselaw.com before use)
  - Rotating IP per request via validated proxies
  - Raw HTML snapshot saved per case  (dataset/snapshots/{site_id}.html)
  - Extracts full_text, outcome, precedents and writes to fst_cases.csv + fst.db
  - Resume via scrape_progress.json checkpoint
  - Instant ban detection + proxy blacklisting

Usage:
    python proxy_scrape.py              # full run
    python proxy_scrape.py --limit 20   # test first N cases
    python proxy_scrape.py --resume     # skip already-done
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
import urllib.request
from html import unescape
from pathlib import Path

HERE      = Path(__file__).parent
CSV_FILE  = HERE / "fst_cases.csv"
DB_FILE   = HERE / "fst.db"
PROG_FILE = HERE / "scrape_progress.json"
ERR_FILE  = HERE / "scrape_errors.csv"
LOG_FILE  = HERE / "proxy_scrape_run.log"
SNAP_DIR  = HERE / "snapshots"
SNAP_DIR.mkdir(exist_ok=True)

BASE_URL  = "https://pakistancaselaw.com"
BAN_MSGS  = [
    "Bulk downloading is not permitted",
    "Bulk reading of judgments by scripts is not permitted",
    "too many judgments without a browser",
]

# ---------------------------------------------------------------------------
# Unbuffered Tee logging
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
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4_1) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4.1 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]

ACCEPT_LANGS = ["en-US,en;q=0.9", "en-GB,en;q=0.9", "en-US,en;q=0.9,ur;q=0.7"]

# ---------------------------------------------------------------------------
# HTML extraction helpers
# ---------------------------------------------------------------------------
TAG_RE = re.compile(r'<[^>]+>')

def strip_tags(s):
    s = TAG_RE.sub(' ', s)
    s = unescape(s)
    s = re.sub(r'\s+', ' ', s)
    return s.strip()

def extract_full_text(html):
    m = re.search(r'<section class="body"[^>]*>(.*?)</section>', html, re.DOTALL)
    if m:
        return strip_tags(m.group(1))
    m = re.search(r'<article[^>]*class="[^"]*case[^"]*"[^>]*>(.*?)</article>', html, re.DOTALL | re.I)
    if m:
        return strip_tags(m.group(1))
    return ""

def extract_outcome(html):
    m = re.search(r'<div class="p-more">(.*?)</div>', html, re.DOTALL)
    if not m:
        return ""
    text = strip_tags(m.group(1))
    om = re.search(r'Result:\s*(.+)', text, re.I)
    if not om:
        return ""
    r = om.group(1).strip().lower()
    if 'allow' in r: return 'allowed'
    if 'dismiss' in r: return 'dismissed'
    if 'partly' in r or 'partial' in r: return 'partly allowed'
    return om.group(1).strip()

def extract_precedents(html):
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

def is_banned(html):
    return any(msg in html for msg in BAN_MSGS)

# ---------------------------------------------------------------------------
# Proxy pool fetching
# ---------------------------------------------------------------------------
PROXY_SOURCES = [
    # proxyscrape elite HTTPS
    "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=http&timeout=5000&country=all&ssl=yes&anonymity=elite&simplified=true",
    # proxyscrape anonymous
    "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=http&timeout=5000&country=all&ssl=yes&anonymity=anonymous&simplified=true",
    # proxyscrape socks5
    "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=socks5&timeout=5000&country=all&simplified=true",
    # github-hosted free proxy list (large)
    "https://raw.githubusercontent.com/clarketm/proxy-list/master/proxy-list-raw.txt",
    # TheSpeedX proxy list
    "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt",
    # ShiftyTR proxy list
    "https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/https.txt",
    # monosans proxy list
    "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt",
    # hookzof proxy list
    "https://raw.githubusercontent.com/hookzof/socks5_list/master/proxy.txt",
]

def fetch_proxy_list() -> list[str]:
    """Fetch raw proxy strings (host:port) from multiple sources."""
    seen   = set()
    result = []
    for src in PROXY_SOURCES:
        try:
            req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = resp.read().decode("utf-8", errors="ignore")
            # Extract ip:port patterns
            for m in re.finditer(r'(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}:\d{2,5})', data):
                px = m.group(1)
                if px not in seen:
                    seen.add(px)
                    result.append(px)
            print(f"  Source {src[:60]}... → {len(result)} proxies total")
        except Exception as e:
            print(f"  Failed to fetch {src[:60]}: {e}")
    return result

async def validate_proxy(browser, proxy_str: str, timeout=14000) -> bool:
    """
    Two-step validation:
      1. Check proxy can reach any HTTPS site (httpbin.org/ip) → proxy is alive
      2. Check proxy can reach pakistancaselaw.com and gets real content (not ban)
    """
    try:
        # Step 1 — basic HTTPS reachability via httpbin
        ctx = await browser.new_context(
            proxy={"server": f"http://{proxy_str}"},
            user_agent=random.choice(USER_AGENTS),
            ignore_https_errors=True,
        )
        page = await ctx.new_page()
        try:
            await page.goto("http://httpbin.org/ip", wait_until="domcontentloaded", timeout=timeout)
            html1 = await page.content()
        except Exception:
            await ctx.close()
            return False
        await ctx.close()

        if '"origin"' not in html1 and 'ip' not in html1.lower():
            return False   # proxy dead / not forwarding

        # Step 2 — test against actual target (use a known-working scraped case)
        ctx2 = await browser.new_context(
            proxy={"server": f"http://{proxy_str}"},
            user_agent=random.choice(USER_AGENTS),
            ignore_https_errors=True,
        )
        page2 = await ctx2.new_page()
        try:
            await page2.goto(f"{BASE_URL}/case/237298/", wait_until="domcontentloaded", timeout=timeout)
            html2 = await page2.content()
        except Exception:
            await ctx2.close()
            return False
        await ctx2.close()

        if is_banned(html2):
            return False        # proxy IP also banned
        if len(html2) < 3000:
            return False        # too short — blocked or redirect
        # Accept if site returned any real case content
        return True

    except Exception:
        return False

async def build_proxy_pool(browser, raw_proxies: list, max_valid=30) -> list:
    """Validate proxies concurrently and return a pool of working ones."""
    print(f"\nValidating {min(len(raw_proxies), 300)} proxies (need {max_valid} valid)…")
    good = []
    sem  = asyncio.Semaphore(25)  # 25 concurrent validations

    async def check(px):
        async with sem:
            ok = await validate_proxy(browser, px, timeout=14000)
            if ok:
                print(f"  ✅ VALID: {px}")
            return px if ok else None

    random.shuffle(raw_proxies)
    batch   = raw_proxies[:300]   # validate up to 300 candidates
    tasks   = [asyncio.create_task(check(px)) for px in batch]

    for coro in asyncio.as_completed(tasks):
        result = await coro
        if result:
            good.append(result)
            if len(good) >= max_valid:
                for t in tasks:
                    t.cancel()
                break

    print(f"Pool ready: {len(good)} valid proxies\n")
    return good

# ---------------------------------------------------------------------------
# DB helpers
# ---------------------------------------------------------------------------
def db_save(con, site_id, full_text, outcome="", precedents=None):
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
    with open(CSV_FILE, encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        rows = list(reader)
    return rows, fieldnames

def save_csv(rows, fieldnames):
    tmp = CSV_FILE.with_suffix('.tmp')
    with open(tmp, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(CSV_FILE)

# ---------------------------------------------------------------------------
# Progress helpers
# ---------------------------------------------------------------------------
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
# Core scraper
# ---------------------------------------------------------------------------
async def fetch_with_proxy(browser, url, proxy_str):
    """Open url through proxy; return (html, snapshot_path). Raises on ban/error."""
    ua  = random.choice(USER_AGENTS)
    ctx = await browser.new_context(
        proxy={"server": f"http://{proxy_str}"},
        user_agent=ua,
        viewport={"width": random.randint(1280, 1920), "height": random.randint(768, 1080)},
        locale="en-US",
        timezone_id="Asia/Karachi",
        ignore_https_errors=True,
    )
    page = await ctx.new_page()
    await page.add_init_script(
        "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
    )
    await page.set_extra_http_headers({
        "Accept":          "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": random.choice(ACCEPT_LANGS),
        "Accept-Encoding": "gzip, deflate, br",
        "Cache-Control":   "no-cache",
        "Upgrade-Insecure-Requests": "1",
    })

    await page.goto(url, wait_until="domcontentloaded", timeout=25_000)
    try:
        await page.wait_for_selector('section.body', timeout=12_000)
    except Exception:
        pass

    html = await page.content()
    await ctx.close()

    if is_banned(html):
        raise RuntimeError(f"BAN via proxy {proxy_str}")

    return html


async def scrape_all(targets, args):
    from playwright.async_api import async_playwright

    prog      = load_progress()
    done_ids  = set(str(x) for x in prog["done"])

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

        # ---- Build proxy pool ----
        print("Fetching free proxy list…")
        raw = fetch_proxy_list()
        print(f"Raw proxies fetched: {len(raw)}")
        proxy_pool = await build_proxy_pool(browser, raw, max_valid=30)

        if not proxy_pool:
            print("❌ No valid proxies found. Cannot continue without proxies.")
            await browser.close()
            con.close()
            return

        # Mutable deque-like list; remove bad proxies as we go
        proxies = list(proxy_pool)
        banned_proxies = set()

        def next_proxy():
            available = [p for p in proxies if p not in banned_proxies]
            if not available:
                return None
            return random.choice(available)

        # ---- Main loop ----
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

            px = next_proxy()
            if px is None:
                print(f"\n❌ No proxies left! Trying to refresh pool…")
                raw2 = fetch_proxy_list()
                banned_proxies.clear()  # give failed ones another chance after refresh
                new_pool = await build_proxy_pool(browser, raw2, max_valid=20)
                if new_pool:
                    proxies.extend(p for p in new_pool if p not in proxies)
                    px = next_proxy()
                if px is None:
                    print("Still no proxies. Saving checkpoint and stopping.")
                    save_progress(prog)
                    save_csv(rows, fieldnames)
                    con.commit()
                    con.close()
                    await browser.close()
                    return

            html      = ""
            full_text = ""
            outcome   = ""
            precedents = []
            fetched   = False

            for attempt in range(1, 5):  # up to 4 attempts, rotating proxy each time
                px = next_proxy()
                if px is None:
                    break
                try:
                    print(f"[{i}/{total}] id={rid} site_id={sid}  proxy={px}  attempt={attempt}")
                    html = await fetch_with_proxy(browser, url, px)
                    full_text  = extract_full_text(html)
                    outcome    = extract_outcome(html)
                    precedents = extract_precedents(html)
                    if full_text.strip():
                        fetched = True
                        break
                    else:
                        print(f"  ⚠️  Empty body via {px}, trying next proxy…")
                        await asyncio.sleep(random.uniform(2, 5))
                except RuntimeError as e:
                    # BAN via this proxy — blacklist it
                    print(f"  🚫 Ban via {px}: {e}")
                    banned_proxies.add(px)
                    await asyncio.sleep(random.uniform(2, 5))
                except Exception as e:
                    print(f"  ⚡ Error via {px}: {type(e).__name__}: {str(e)[:80]}")
                    # Don't blacklist — may be a timeout; just try another proxy
                    await asyncio.sleep(random.uniform(1, 3))

            if fetched:
                # Save snapshot HTML
                snap_path = SNAP_DIR / f"{sid}.html"
                snap_path.write_text(html, encoding='utf-8', errors='replace')

                # Update CSV
                row_idx = idx_by_sid.get(sid)
                if row_idx is not None:
                    rows[row_idx]['full_text'] = full_text
                    if outcome and not rows[row_idx].get('outcome', '').strip():
                        rows[row_idx]['outcome'] = outcome
                    if precedents and not rows[row_idx].get('precedents_json', '').strip():
                        rows[row_idx]['precedents_json'] = json.dumps(precedents, ensure_ascii=False)

                # Update DB
                db_save(con, int(sid), full_text, outcome, precedents)
                con.commit()

                prog["done"].append(int(sid))
                done_ids.add(sid)
                success += 1
                print(f"  ✅ OK — chars={len(full_text)}  outcome={outcome!r}  snapshot saved")
            else:
                prog["failed"].append(int(sid))
                fail += 1
                log_error(sid, url, "empty_after_all_proxies")
                print(f"  ❌ FAIL id={rid} site_id={sid} — all proxies exhausted/empty")

            # Checkpoint every 5 cases
            if i % 5 == 0:
                save_progress(prog)
                save_csv(rows, fieldnames)
                print(f"  💾 checkpoint: {success} ok / {fail} fail / {len(banned_proxies)} banned proxies")

            # Delay: 8–20s normally, 30–50s every 15 cases
            delay = random.uniform(30, 50) if i % 15 == 0 else random.uniform(8, 20)
            print(f"  ⏱  waiting {delay:.0f}s…\n")
            await asyncio.sleep(delay)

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
    missing = [r for r in rows if not r.get('full_text', '').strip() and r.get('site_id', '').strip()]
    if args.limit:
        missing = missing[:args.limit]

    print(f"{'='*60}")
    print(f"proxy_scrape.py — {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Targets: {len(missing)} cases missing full_text")
    print(f"{'='*60}\n")

    if not missing:
        print("Nothing to do.")
        return

    asyncio.run(scrape_all(missing, args))

if __name__ == '__main__':
    main()
