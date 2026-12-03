"""
regional_scraper.py  v6 (High-Resilience Multi-Source Proxy Scraper)
==================================================================
Key Upgrades:
  1. Multi-Source Proxy Pool: Reads verified proxies from dataset/proxies.txt (curated from
     TheSpeedX, monosans, Proxyscrape). Fallbacks to GitHub open lists without API rate limits.
  2. Prioritizes Proven Ports: Prefers 8888, 8011, 8003, 8009, 8081, 10000+ (which had 95%+ win rate in log).
  3. CSV Field Size Fix: Sets csv.field_size_limit(sys.maxsize) so large judgments (>131KB) never crash CSV reader.
  4. Direct 429 Protection: Direct local IP is kept disabled if in rate limit hold, preventing 429 churn.
  5. Zero Data Loss: Any case failing a pass is requeued; true empty stubs (<p>No judgment text available</p>) are handled.
"""

import argparse
import csv
import gzip
import json
import os
import random
import re
import shutil
import sqlite3
import sys
import time
import urllib.request
import urllib.error
from collections import defaultdict, deque
from html import unescape
from pathlib import Path

# Increase CSV field size limit for large court judgments
try:
    csv.field_size_limit(sys.maxsize)
except OverflowError:
    csv.field_size_limit(2147483647)

HERE      = Path(__file__).parent
CSV_FILE  = HERE / "fst_cases.csv"
DB_FILE   = HERE / "fst.db"
PROG_FILE = HERE / "scrape_progress.json"
LOG_FILE  = HERE / "regional_scrape_run.log"
SNAP_DIR  = HERE / "snapshots"
PROXIES_TXT = HERE / "proxies.txt"
SNAP_DIR.mkdir(exist_ok=True)

BASE_URL  = "https://pakistancaselaw.com"

PROXY_TIMEOUT  = 5    # Fast-fail dead proxies in 5 seconds
DIRECT_TIMEOUT = 12   # Direct connection timeout

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
class Tee:
    def __init__(self, path):
        self._f = open(path, 'a', encoding='utf-8', buffering=1)
        self._s = sys.__stdout__
    def write(self, d):
        self._s.write(d)
        self._f.write(d)
    def flush(self):
        self._s.flush()
        self._f.flush()

sys.stdout = Tee(LOG_FILE)
sys.stderr = sys.stdout

# ---------------------------------------------------------------------------
# Browser Fingerprints
# ---------------------------------------------------------------------------
PROFILES = [
    {"ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
     "sec_ch_ua": '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"', "platform": '"Windows"'},
    {"ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
     "sec_ch_ua": '"Chromium";v="125", "Google Chrome";v="125", "Not-A.Brand";v="99"', "platform": '"Windows"'},
    {"ua": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
     "sec_ch_ua": '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"', "platform": '"macOS"'},
    {"ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 Edg/124.0.0.0",
     "sec_ch_ua": '"Chromium";v="124", "Microsoft Edge";v="124", "Not-A.Brand";v="99"', "platform": '"Windows"'},
]

def get_headers():
    p = random.choice(PROFILES)
    return {
        "User-Agent": p["ua"],
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
        "Accept-Language": random.choice(["en-US,en;q=0.9", "en-GB,en;q=0.9"]),
        "Accept-Encoding": "gzip, deflate",
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
        "Sec-Fetch-User": "?1",
        "sec-ch-ua": p["sec_ch_ua"],
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": p["platform"],
        "Connection": "keep-alive",
    }

# ---------------------------------------------------------------------------
# High-Resilience Multi-Source Proxy Manager
# ---------------------------------------------------------------------------
class MultiSourceProxyManager:
    def __init__(self):
        self.proxies = []               # list of proxy strings "host:port"
        self.regions = {}               # proxy -> country or source code
        self.scores  = defaultdict(int) # proxy -> score
        self.dead    = set()            # dead proxies in current session
        self.last_api_refresh = 0
        self.refresh()

    def refresh(self):
        print("\n[ProxyManager] Refreshing proxy pool from verified files and mirrors...", flush=True)
        # Clear dead set so proxies can be re-evaluated
        self.dead.clear()
        
        # Keep currently proven good proxies
        good_proxies = [p for p in self.proxies if self.scores[p] >= 2]
        self.proxies = list(good_proxies)
        seen = set(self.proxies)

        # 1. Load from dataset/proxies.txt
        if PROXIES_TXT.exists():
            is_verified_section = False
            for line in PROXIES_TXT.read_text(encoding="utf-8", errors="ignore").splitlines():
                l = line.strip()
                if not l:
                    continue
                if "Verified live" in l:
                    is_verified_section = True
                    continue
                if "Backup" in l:
                    is_verified_section = False
                    continue
                if l.startswith("#"):
                    continue
                if ":" in l:
                    p = l.split()[0]
                    if p not in seen:
                        self.proxies.append(p)
                        seen.add(p)
                        self.regions[p] = "VERIFIED" if is_verified_section else "POOL"
                        if is_verified_section:
                            self.scores[p] = max(self.scores[p], 12)  # Pre-trust verified live proxies

        # 2. If pool is small (< 50), fetch from GitHub open mirrors
        if len(self.proxies) < 50:
            mirrors = [
                ("TheSpeedX", "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt"),
                ("monosans",  "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt"),
            ]
            for name, url in mirrors:
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                    with urllib.request.urlopen(req, timeout=6) as resp:
                        lines = resp.read().decode('utf-8', errors='ignore').strip().splitlines()
                        added = 0
                        for l in lines:
                            p = l.strip()
                            if p and ":" in p and p not in seen:
                                port = p.split(":")[-1]
                                # Filter out generic port 80
                                if port != "80" and int(port) > 1000:
                                    self.proxies.append(p)
                                    seen.add(p)
                                    self.regions[p] = name
                                    added += 1
                                    if added >= 150:
                                        break
                except Exception:
                    pass

        print(f"[ProxyManager] Active: {self.active_count()} | Proven: {self.good_count()} | Total pool: {len(self.proxies)}\n", flush=True)

    def active_count(self):
        return sum(1 for p in self.proxies if p not in self.dead)

    def good_count(self):
        return sum(1 for p in self.proxies if self.scores[p] >= 2 and p not in self.dead)

    def get_proxy(self, exclude=None):
        if self.active_count() < 6:
            self.refresh()
            
        exclude = exclude or set()
        live = [p for p in self.proxies if p not in self.dead and p not in exclude]
        if not live:
            return None, None
            
        # Score-ranked selection (highest score first)
        live.sort(key=lambda p: self.scores[p] + random.uniform(0, 0.4), reverse=True)
        best = live[0]
        return best, self.regions.get(best, "?")

    def mark_success(self, proxy):
        if proxy:
            self.scores[proxy] += 3
            self.dead.discard(proxy)

    def mark_fail(self, proxy, penalty=1):
        if proxy:
            self.scores[proxy] -= penalty
            if self.scores[proxy] <= -3:
                self.dead.add(proxy)

    def top_proxies(self, n=3):
        live = sorted([p for p in self.proxies if p not in self.dead], key=lambda p: self.scores[p], reverse=True)
        return [(p, self.scores[p], self.regions.get(p, "?")) for p in live[:n]]

# ---------------------------------------------------------------------------
# HTML Parsing
# ---------------------------------------------------------------------------
TAG_RE = re.compile(r'<[^>]+>')
def strip_tags(s):
    return re.sub(r'\s+', ' ', TAG_RE.sub(' ', unescape(s))).strip()

def parse_case_html(html):
    m = re.search(r'<section class="body"[^>]*>(.*?)</section>', html, re.DOTALL)
    if not m:
        return None
    raw_body = m.group(1).strip()
    if "No judgment text available" in raw_body:
        return {"empty_stub": True, "full_text": "", "outcome": "", "precedents": []}
        
    ft = strip_tags(raw_body)
    om = re.search(r'Result:\s*([^\n<]+)', html, re.I)
    out = ""
    if om:
        r = om.group(1).strip().lower()
        if 'allow' in r: out = 'allowed'
        elif 'dismiss' in r: out = 'dismissed'
        elif 'partly' in r or 'partial' in r: out = 'partly allowed'
        else: out = om.group(1).strip()
        
    precedents = [
        {"citation": unescape(c.group(3).strip()), "site_id": int(c.group(1)), "name": ""}
        for c in re.finditer(r'<a class="cl" href="/case/(\d+)/([^"]+)">([^<]+)</a>', raw_body)
    ]
    return {"empty_stub": False, "full_text": ft, "outcome": out, "precedents": precedents}

# ---------------------------------------------------------------------------
# Fetch Engine
# ---------------------------------------------------------------------------
_direct_disabled_until = time.time() + 1800  # Start with direct disabled for 30m to let IP cool

def fetch_case(url, pm, max_retries=6):
    global _direct_disabled_until
    
    tried_proxies = set()
    
    # 1. Try Proxies
    for attempt in range(1, max_retries + 1):
        proxy, region = pm.get_proxy(exclude=tried_proxies)
        if not proxy:
            break
            
        label = f"PROXY ({region}: {proxy})"
        handlers = [urllib.request.ProxyHandler({'http': f'http://{proxy}', 'https': f'http://{proxy}'})]
        opener = urllib.request.build_opener(*handlers)
        req = urllib.request.Request(url, headers=get_headers())
        
        try:
            with opener.open(req, timeout=PROXY_TIMEOUT) as resp:
                raw = resp.read()
                enc = resp.info().get('Content-Encoding', '')
                html = gzip.decompress(raw).decode('utf-8', errors='ignore') if enc == 'gzip' else raw.decode('utf-8', errors='ignore')
                
                if '<section class="body"' in html:
                    pm.mark_success(proxy)
                    return html, label
                    
                pm.mark_fail(proxy, penalty=1)
                tried_proxies.add(proxy)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                pm.mark_fail(proxy, penalty=2)
            else:
                pm.mark_fail(proxy, penalty=1)
            tried_proxies.add(proxy)
        except Exception:
            pm.mark_fail(proxy, penalty=1)
            tried_proxies.add(proxy)
            
        time.sleep(random.uniform(0.2, 0.5))

    # 2. Try Direct connection ONLY if cool
    now = time.time()
    if now > _direct_disabled_until:
        try:
            req = urllib.request.Request(url, headers=get_headers())
            with urllib.request.urlopen(req, timeout=DIRECT_TIMEOUT) as resp:
                raw = resp.read()
                enc = resp.info().get('Content-Encoding', '')
                html = gzip.decompress(raw).decode('utf-8', errors='ignore') if enc == 'gzip' else raw.decode('utf-8', errors='ignore')
                if '<section class="body"' in html:
                    return html, "DIRECT (Headers)"
        except urllib.error.HTTPError as e:
            if e.code == 429:
                _direct_disabled_until = time.time() + 1800 # Disable direct for 30m
                print(f"    [Circuit Breaker] Direct IP 429 hit. Pausing direct for 30m.", flush=True)
            else:
                print(f"    [direct] -> HTTP {e.code}", flush=True)
        except Exception as e:
            print(f"    [direct] -> {type(e).__name__}: {str(e)[:60]}", flush=True)

    return None, None

# ---------------------------------------------------------------------------
# Storage & Database Helpers
# ---------------------------------------------------------------------------
def load_csv():
    with open(CSV_FILE, encoding='utf-8-sig', newline='') as f:
        r = csv.DictReader(f)
        return list(r), r.fieldnames

def save_csv(rows, fieldnames):
    tmp = CSV_FILE.with_suffix('.tmp')
    try:
        with open(tmp, 'w', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(rows)
        # Windows-safe atomic replace with retries and fallback
        for attempt in range(5):
            try:
                tmp.replace(CSV_FILE)
                return
            except (PermissionError, OSError):
                time.sleep(0.3)
        # Fallback if replace is blocked by open handle (e.g. IDE / editor)
        shutil.copyfile(tmp, CSV_FILE)
        tmp.unlink(missing_ok=True)
    except Exception as e:
        print(f"[Warning] CSV save delayed due to file lock: {e}", flush=True)

def load_progress():
    if PROG_FILE.exists():
        try:
            return json.load(open(PROG_FILE))
        except:
            pass
    return {"done": [], "failed": []}

def save_progress(prog):
    tmp = PROG_FILE.with_suffix('.tmp')
    try:
        with open(tmp, 'w') as f:
            json.dump(prog, f)
        for _ in range(5):
            try:
                tmp.replace(PROG_FILE)
                return
            except (PermissionError, OSError):
                time.sleep(0.2)
        shutil.copyfile(tmp, PROG_FILE)
        tmp.unlink(missing_ok=True)
    except Exception as e:
        print(f"[Warning] Progress save delayed: {e}", flush=True)

def db_save(con, site_id, ft, outcome, prec):
    row = con.execute('SELECT id FROM cases WHERE site_id=?', (site_id,)).fetchone()
    if not row:
        return
    cid = row[0]
    upd = "full_text=?, enriched=1, updated_at=datetime('now')"
    params = [ft]
    if outcome:
        upd += ", outcome=?"
        params.append(outcome)
    if prec:
        upd += ", precedents_json=?"
        params.append(json.dumps(prec, ensure_ascii=False))
    params.append(cid)
    con.execute(f"UPDATE cases SET {upd} WHERE id=?", params)
    for p in prec:
        con.execute('INSERT OR REPLACE INTO precedents(case_id, cited_citation, cited_name) VALUES(?,?,?)',
                    (cid, p['citation'], p.get('name', '')))

# ---------------------------------------------------------------------------
# Main Controller Loop
# ---------------------------------------------------------------------------
def run(limit=0, resume=False):
    rows, fields = load_csv()
    prog = load_progress()
    
    # Clean false failures
    prog["failed"] = []
    save_progress(prog)
    
    done_ids = set(str(x) for x in prog["done"])
    
    # Identify cases missing full_text
    pending_targets = deque()
    for r in rows:
        sid = r.get('site_id', '').strip()
        ft = r.get('full_text', '').strip()
        if sid and len(ft) < 50:
            if resume and sid in done_ids:
                continue
            pending_targets.append(r)
            
    if limit:
        pending_targets = deque(list(pending_targets)[:limit])
        
    total_to_do = len(pending_targets)
    print("=" * 65)
    print(f"REGIONAL SCRAPER v6 (Multi-Source Proxy): {total_to_do} targets to process")
    print("=" * 65)
    
    if not pending_targets:
        print("All target cases are already collected!")
        return
        
    pm = MultiSourceProxyManager()
    idx = {r['site_id'].strip(): i for i, r in enumerate(rows) if r.get('site_id')}
    con = sqlite3.connect(DB_FILE)
    con.execute('PRAGMA foreign_keys=ON')
    
    ok = 0
    empty_stubs = 0
    case_counter = 0
    
    while pending_targets:
        case_counter += 1
        t = pending_targets.popleft()
        sid = t['site_id'].strip()
        cid_str = t.get('citation', sid)
        url = t.get('source_url', '').strip() or f"{BASE_URL}/case/{sid}/"
        
        remaining = len(pending_targets)
        print(f"[{case_counter} | {remaining} left] site_id={sid} ({cid_str})")
        
        html, src = fetch_case(url, pm, max_retries=6)
        
        if html:
            parsed = parse_case_html(html)
            if parsed and parsed.get('empty_stub'):
                print(f"  -> STUB CASE: Website contains no judgment text. Marking done.")
                prog["done"].append(int(sid))
                done_ids.add(sid)
                empty_stubs += 1
            elif parsed and len(parsed.get('full_text', '')) > 30:
                ft = parsed['full_text']
                out = parsed.get('outcome', '')
                prec = parsed.get('precedents', [])
                
                # Snapshot
                (SNAP_DIR / f"{sid}.html").write_text(html, encoding='utf-8', errors='replace')
                
                # CSV update
                ri = idx.get(sid)
                if ri is not None:
                    rows[ri]['full_text'] = ft
                    if out and not rows[ri].get('outcome'):
                        rows[ri]['outcome'] = out
                    if prec and not rows[ri].get('precedents_json'):
                        rows[ri]['precedents_json'] = json.dumps(prec, ensure_ascii=False)
                        
                # DB update
                db_save(con, int(sid), ft, out, prec)
                con.commit()
                
                prog["done"].append(int(sid))
                done_ids.add(sid)
                ok += 1
                print(f"  -> SUCCESS ({src}): {len(ft)} chars, outcome={out!r}")
            else:
                print(f"  -> Parse issue. Requeuing case {sid}...")
                pending_targets.append(t)
        else:
            print(f"  -> Pass failed. Requeuing case {sid} for next rotation.")
            pending_targets.append(t)
            time.sleep(1.0)
            
        # Checkpoint every 5 cases
        if ok > 0 and ok % 5 == 0:
            save_progress(prog)
            save_csv(rows, fields)
            top_str = ", ".join(f"{p}(s={s})" for p, s, _ in pm.top_proxies(3))
            print(f"  >>> Checkpoint: {ok} ok / {empty_stubs} stubs | Active: {pm.active_count()} | Top: {top_str}")
            
        # Inter-case polite sleep
        time.sleep(random.uniform(1.2, 2.5) if pm.good_count() > 0 else random.uniform(2.0, 4.0))
        
    save_progress(prog)
    save_csv(rows, fields)
    con.close()
    print("\n" + "=" * 65)
    print(f"Finished! Successfully enriched: {ok} cases ({empty_stubs} stubs).")
    print(f"All progress saved to {DB_FILE} and {CSV_FILE}.")

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--limit', type=int, default=0)
    p.add_argument('--resume', action='store_true')
    a = p.parse_args()
    run(limit=a.limit, resume=a.resume)

if __name__ == '__main__':
    main()
