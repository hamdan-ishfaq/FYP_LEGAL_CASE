"""
referred_cases_scraper.py
=========================
High-resilience multi-proxy scraper to collect ALL external referred cases
(across Supreme Court, High Courts, Federal Shariat Court, Tribunals, etc.)
referenced by or referring to cases in dataset/fst_cases.csv.

Architecture (incorporating every lesson from regional_scrape_run.log & regional_scraper.py):
  - Input manifest: dataset/referred_targets_manifest.json (1,909 external site_ids + FKs)
  - Raw HTML archive: dataset/referred_snapshots/{case_id}.html
  - Normalized SQLite DB: dataset/referred_cases.db (WAL mode, FK edge table)
  - Separate CSV export: dataset/referred_cases.csv (PK: case_id, FK: referred_from_case_ids)
  - Per-proxy score & cooldown pool: enforces >= 1.8s politeness per IP while allowing
    multiple verified live proxies to run concurrently via ThreadPoolExecutor.
  - Self-healing proxy replenishment: tests fresh open-mirror candidates directly against a
    real /case/ endpoint with Chrome Sec-Fetch-* headers + gzip whenever live pool drops low.
  - Zero data loss: fails after retries are requeued cleanly; empty stubs recorded;
    Windows-safe CSV atomic/copyfile saves.
"""

import argparse
import concurrent.futures
import csv
import gzip
import json
import os
import random
import re
import shutil
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import defaultdict, deque
from html import unescape
from pathlib import Path

try:
    csv.field_size_limit(sys.maxsize)
except OverflowError:
    csv.field_size_limit(2147483647)

HERE = Path(__file__).parent
MANIFEST_FILE = HERE / "referred_targets_manifest.json"
PROXIES_TXT = HERE / "proxies.txt"
SNAP_DIR = HERE / "referred_snapshots"
DB_FILE = HERE / "referred_cases.db"
CSV_FILE = HERE / "referred_cases.csv"
LOG_FILE = HERE / "referred_scrape_run.log"

SNAP_DIR.mkdir(exist_ok=True)

BASE_URL = "https://pakistancaselaw.com"
PROXY_TIMEOUT = 7
PER_PROXY_COOLDOWN = 1.8  # Minimum seconds between consecutive hits on the SAME proxy IP

PREFERRED_PORTS = {
    "8888", "8011", "8003", "8009", "8081", "8017", "10084", "10372",
    "10611", "10000", "10333", "9443", "8080", "3128", "18080", "8089", "1081", "8049"
}

PROXY_SOURCES = [
    "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt",
    "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt",
    "https://raw.githubusercontent.com/roosterkid/openproxylist/main/HTTPS_RAW.txt",
    "https://raw.githubusercontent.com/sunny9577/proxy-scraper/master/generated/http_proxies.txt",
]

PROFILES = [
    {
        "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "sec_ch_ua": '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
        "platform": '"Windows"',
    },
    {
        "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
        "sec_ch_ua": '"Chromium";v="125", "Google Chrome";v="125", "Not-A.Brand";v="99"',
        "platform": '"Windows"',
    },
    {
        "ua": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "sec_ch_ua": '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
        "platform": '"macOS"',
    },
    {
        "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 Edg/124.0.0.0",
        "sec_ch_ua": '"Chromium";v="124", "Microsoft Edge";v="124", "Not-A.Brand";v="99"',
        "platform": '"Windows"',
    },
]

CSV_FIELDS = [
    "case_id",
    "referred_from_case_ids",
    "reference_direction",
    "cited_by_fst_case_ids",
    "cites_fst_case_ids",
    "referred_from_site_ids",
    "referred_from_citations",
    "site_id",
    "citation",
    "year",
    "reporter",
    "page",
    "court",
    "case_name_full",
    "petitioner",
    "respondent",
    "appeal_number",
    "decision_date",
    "bench_members",
    "outcome",
    "authored_by",
    "summary",
    "questions_json",
    "laws_json",
    "keywords",
    "precedents_json",
    "cited_by_json",
    "full_text",
    "source_url",
    "enriched",
]

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
class Tee:
    def __init__(self, path):
        self._f = open(path, "a", encoding="utf-8", buffering=1)
        self._s = sys.__stdout__
        self._lock = threading.Lock()

    def write(self, d):
        with self._lock:
            self._s.write(d)
            self._f.write(d)

    def flush(self):
        with self._lock:
            self._s.flush()
            self._f.flush()

sys.stdout = Tee(LOG_FILE)
sys.stderr = sys.stdout


def get_headers(close_conn=False):
    p = random.choice(PROFILES)
    return {
        "User-Agent": p["ua"],
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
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
        "Connection": "close" if close_conn else "keep-alive",
    }

# ---------------------------------------------------------------------------
# Thread-Safe Self-Healing Proxy Manager
# ---------------------------------------------------------------------------
class ConcurrentProxyManager:
    def __init__(self):
        self.lock = threading.Lock()
        self.proxies = []                  # active candidates
        self.scores = defaultdict(int)
        self.dead = set()
        self.in_use = set()                # currently checked out by a worker
        self.cooldown_until = defaultdict(float)
        self.refreshing = False
        self.mirror_cursor = 0
        self.mirror_candidates = []
        self._load_initial()

    def _load_initial(self):
        if PROXIES_TXT.exists():
            is_verified = False
            for line in PROXIES_TXT.read_text(encoding="utf-8", errors="ignore").splitlines():
                l = line.strip()
                if not l:
                    continue
                if "Verified live" in l:
                    is_verified = True
                    continue
                if "Backup" in l:
                    is_verified = False
                    continue
                if l.startswith("#"):
                    continue
                if ":" in l:
                    p = l.split()[0]
                    if p not in self.scores:
                        self.proxies.append(p)
                        self.scores[p] = 15 if is_verified else 0
        print(f"[ProxyManager] Loaded {len(self.proxies)} proxies ({sum(1 for p in self.proxies if self.scores[p] >= 10)} pre-verified).", flush=True)

    def _fetch_mirrors(self):
        cands = []
        seen = set(self.proxies)
        for url in PROXY_SOURCES:
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=8) as resp:
                    for line in resp.read().decode("utf-8", errors="ignore").splitlines():
                        p = line.strip().split()[0]
                        if re.match(r"^\d{1,3}(?:\.\d{1,3}){3}:\d{2,5}$", p) and p not in seen:
                            port = p.split(":")[1]
                            if port in PREFERRED_PORTS or (port != "80" and int(port) > 1000):
                                seen.add(p)
                                cands.append(p)
            except Exception:
                pass
        pref = [p for p in cands if p.split(":")[1] in PREFERRED_PORTS]
        other = [p for p in cands if p.split(":")[1] not in PREFERRED_PORTS]
        random.shuffle(other)
        self.mirror_candidates = pref + other
        self.mirror_cursor = 0
        print(f"[ProxyManager] Harvested {len(self.mirror_candidates)} fresh mirror candidates.", flush=True)

    def _probe_one(self, proxy):
        op = urllib.request.build_opener(urllib.request.ProxyHandler({"http": f"http://{proxy}", "https": f"http://{proxy}"}))
        req = urllib.request.Request(f"{BASE_URL}/case/104436/", headers=get_headers(close_conn=True))
        try:
            with op.open(req, timeout=5) as resp:
                raw = resp.read()
                enc = resp.info().get("Content-Encoding", "")
                html = gzip.decompress(raw).decode("utf-8", "ignore") if enc == "gzip" else raw.decode("utf-8", "ignore")
                if resp.status == 200 and '<section class="body"' in html:
                    return proxy
        except Exception:
            pass
        return None

    def replenish(self, batch_size=300, desired_new=15):
        with self.lock:
            if self.refreshing:
                return
            self.refreshing = True

        try:
            # First test untested backup proxies already in self.proxies
            with self.lock:
                untested = [p for p in self.proxies if p not in self.dead and self.scores[p] == 0][:batch_size]
                for p in untested:
                    self.dead.add(p)  # mark temporarily unless verified

            if len(untested) < 100:
                if not self.mirror_candidates or self.mirror_cursor >= len(self.mirror_candidates):
                    self._fetch_mirrors()
                slice_end = self.mirror_cursor + batch_size
                untested.extend(self.mirror_candidates[self.mirror_cursor:slice_end])
                self.mirror_cursor = slice_end

            if not untested:
                # Re-enable previously soft-failed proxies for another pass
                with self.lock:
                    self.dead.clear()
                    for p in self.proxies:
                        self.scores[p] = max(self.scores[p], 0)
                return

            print(f"[ProxyManager] Probing {len(untested)} candidate proxies against /case/104436/ ...", flush=True)
            verified = []
            ex = concurrent.futures.ThreadPoolExecutor(max_workers=60)
            try:
                futs = {ex.submit(self._probe_one, p): p for p in untested}
                for fut in concurrent.futures.as_completed(futs, timeout=25):
                    try:
                        res = fut.result()
                        if res:
                            verified.append(res)
                            if len(verified) >= desired_new:
                                break
                    except Exception:
                        pass
            except concurrent.futures.TimeoutError:
                pass
            finally:
                ex.shutdown(wait=False, cancel_futures=True)

            with self.lock:
                for p in verified:
                    if p not in self.scores:
                        self.proxies.append(p)
                    self.dead.discard(p)
                    self.scores[p] = 12
                    self.cooldown_until[p] = 0.0
            print(f"[ProxyManager] Added {len(verified)} newly verified live proxies!", flush=True)
        finally:
            with self.lock:
                self.refreshing = False

    def acquire_proxy(self, exclude=None):
        exclude = exclude or set()
        for _ in range(90):
            need_replenish = False
            with self.lock:
                now = time.time()
                live_proven = [p for p in self.proxies if p not in self.dead and self.scores[p] >= 1]
                if len(live_proven) < 5 and not self.refreshing:
                    need_replenish = True

                candidates = [
                    p for p in live_proven
                    if p not in exclude and p not in self.in_use
                    and self.cooldown_until[p] <= now
                ]
                if candidates:
                    candidates.sort(key=lambda p: self.scores[p] + random.uniform(0, 0.3), reverse=True)
                    chosen = candidates[0]
                    self.in_use.add(chosen)
                    return chosen

            if need_replenish:
                self.replenish()
            else:
                time.sleep(0.35)
        return None

    def release_proxy(self, proxy, success, penalty=1, cooldown_override=None):
        if not proxy:
            return
        with self.lock:
            self.in_use.discard(proxy)
            now = time.time()
            if success:
                self.scores[proxy] = min(self.scores[proxy] + 3, 150)
                self.dead.discard(proxy)
                self.cooldown_until[proxy] = now + PER_PROXY_COOLDOWN
            else:
                self.scores[proxy] -= penalty
                if self.scores[proxy] <= -3:
                    self.dead.add(proxy)
                if cooldown_override:
                    self.cooldown_until[proxy] = now + cooldown_override
                else:
                    self.cooldown_until[proxy] = now + 2.0

    def stats(self):
        with self.lock:
            live = [p for p in self.proxies if p not in self.dead]
            proven = [p for p in live if self.scores[p] >= 1]
            top = sorted(proven, key=lambda p: self.scores[p], reverse=True)[:3]
            top_str = ", ".join(f"{p}(s={self.scores[p]})" for p in top)
            return len(live), len(proven), top_str

# ---------------------------------------------------------------------------
# HTML Parsing (All Courts Supported)
# ---------------------------------------------------------------------------
TAG_RE = re.compile(r"<[^>]+>")

def strip_tags(s):
    return re.sub(r"\s+", " ", TAG_RE.sub(" ", unescape(s))).strip()

def parse_citation_parts(raw):
    raw = (raw or "").strip()
    ym = re.search(r"\b(19\d\d|20\d\d)\b", raw)
    year = int(ym.group(1)) if ym else None

    rep = re.sub(r"^\(?\s*(19\d\d|20\d\d)\s*\)?\.?\s*", "", raw)
    rep = re.sub(r"\s*[\(\[]?\s*\d{1,4}[a-z]*\s*[\)\]]?\s*$", "", rep, flags=re.I)
    rep = rep.strip().rstrip(".,")

    pm = re.search(r"(\d{1,5}[a-z]*)\s*[\)\]]?\s*$", raw, re.I)
    page = pm.group(1) if pm else ""
    return year, rep, page

def parse_referred_html(html, target_meta):
    """Extracts complete case metadata & full judgment text from any court on pakistancaselaw.com."""
    m_body = re.search(r'<section class="body"[^>]*>(.*?)</section>', html, re.DOTALL)
    if not m_body:
        return None
    raw_body = m_body.group(1).strip()
    is_stub = "No judgment text available" in raw_body

    # Citation
    m_cite = re.search(r'<div class="p-cite">([^<]+)</div>', html)
    citation = unescape(m_cite.group(1).strip()) if m_cite else target_meta.get("hint_citation", "")
    year, reporter, page = parse_citation_parts(citation)

    # Court (kept for ALL courts!)
    m_court = re.search(r'<div class="p-court">\[?([^\]<]+)\]?</div>', html)
    court = unescape(m_court.group(1).strip()) if m_court else ""

    # Bench members
    m_bench = re.search(r'<div class="p-bench">Present:\s*(.*?)</div>', html, re.DOTALL)
    bench_raw = strip_tags(m_bench.group(1)) if m_bench else ""
    bench_raw = re.sub(r",?\s*\b(JJ?\.?|Members?|Chairm[ae]n|C\.?\s*J\.?)\s*$", "", bench_raw, flags=re.I)
    bench_members = [
        n.strip() for n in re.split(r",\s*|\s+and\s+", bench_raw)
        if n.strip() and n.strip().upper().rstrip(".") not in {"J", "JJ", "MEMBER", "MEMBERS", "CJ"}
    ]

    # Parties
    m_parties = re.search(
        r'<h1 class="p-parties"><span>(.*?)</span>\s*<span class="p-vs">.*?</span>\s*<span>(.*?)</span></h1>',
        html, re.DOTALL
    )
    if m_parties:
        petitioner = strip_tags(m_parties.group(1))
        respondent = strip_tags(m_parties.group(2))
        case_name_full = f"{petitioner} vs {respondent}"
    else:
        petitioner = ""
        respondent = ""
        case_name_full = target_meta.get("hint_case_name", "")

    # Appeal number & decision date
    m_caseno = re.search(r'<div class="p-caseno">(.*?)</div>', html, re.DOTALL)
    caseno_raw = strip_tags(m_caseno.group(1)) if m_caseno else ""
    m_date = re.search(r"decided on (.+?)\.?\s*$", caseno_raw, re.I)
    decision_date = m_date.group(1).strip() if m_date else ""

    # Outcome & authored_by
    m_more = re.search(r'<div class="p-more">(.*?)</div>', html, re.DOTALL)
    more_raw = strip_tags(m_more.group(1)) if m_more else ""
    outcome = ""
    m_out = re.search(r"Result:\s*(.+)", more_raw, re.I)
    if m_out:
        r_low = m_out.group(1).strip().lower()
        if "allow" in r_low:
            outcome = "allowed"
        elif "dismiss" in r_low:
            outcome = "dismissed"
        elif "partly" in r_low or "partial" in r_low:
            outcome = "partly allowed"
        else:
            outcome = m_out.group(1).strip()
    m_auth = re.search(r"Authored by <a[^>]+>([^<]+)</a>", html)
    authored_by = unescape(m_auth.group(1).strip()) if m_auth else ""

    # Summary / Headnote
    m_sum = re.search(r'<section class="headnote">.*?<p>(.*?)</p>', html, re.DOTALL)
    summary = strip_tags(m_sum.group(1)) if m_sum else ""

    # Questions
    questions = []
    m_qs = re.search(r'<div class="hn-qs">.*?<ul>(.*?)</ul>', html, re.DOTALL)
    if m_qs:
        questions = [strip_tags(li) for li in re.findall(r"<li>(.*?)</li>", m_qs.group(1), re.DOTALL)]

    # Laws
    laws = []
    m_laws = re.search(r'<div class="hn-laws">.*?<ul>(.*?)</ul>', html, re.DOTALL)
    if m_laws:
        for li in re.findall(r"<li>(.*?)</li>", m_laws.group(1), re.DOTALL):
            txt = strip_tags(li)
            parts = txt.split(",", 1)
            laws.append({"provision": parts[0].strip(), "act": parts[1].strip() if len(parts) == 2 else ""})

    # Keywords
    keywords = [unescape(k) for k in re.findall(r'<span class="hn-tag">([^<]+)</span>', html)]

    # Outgoing precedents inside body
    precedents = [
        {"citation": unescape(cm.group(3).strip()), "site_id": int(cm.group(1)), "name": ""}
        for cm in re.finditer(r'<a class="cl" href="/case/(\d+)/([^"]*)">([^<]+)</a>', raw_body)
    ]

    # Incoming citedby cases
    cited_by = []
    m_cb = re.search(r'<section class="citedby"[^>]*>(.*?)</section>', html, re.DOTALL)
    if m_cb:
        for cm in re.finditer(r'<li>\s*<a[^>]+href="/case/(\d+)/[^"]*"[^>]*>(.*?)</a>(?:\s*<span class="cbc">(.*?)</span>)?', m_cb.group(1), re.DOTALL):
            cited_by.append({
                "site_id": int(cm.group(1)),
                "name": strip_tags(cm.group(2)),
                "citation": unescape(cm.group(3).strip()) if cm.group(3) else "",
            })

    # Canonical source URL from page script
    m_url = re.search(r"var URL_=['\"]([^'\"]+)['\"]", html)
    source_url = m_url.group(1) if m_url else target_meta.get("source_url", f"{BASE_URL}/case/{target_meta['case_id']}/")

    full_text = "" if is_stub else strip_tags(raw_body)
    if not is_stub and len(full_text) < 20:
        return None

    return {
        "case_id": int(target_meta["case_id"]),
        "referred_from_case_ids": target_meta["referred_from_case_ids"],
        "reference_direction": target_meta["reference_direction"],
        "cited_by_fst_case_ids": target_meta["cited_by_fst_case_ids"],
        "cites_fst_case_ids": target_meta["cites_fst_case_ids"],
        "referred_from_site_ids": target_meta["referred_from_site_ids"],
        "referred_from_citations": target_meta["referred_from_citations"],
        "site_id": int(target_meta["site_id"]),
        "citation": citation,
        "year": year if year is not None else "",
        "reporter": reporter,
        "page": page,
        "court": court,
        "case_name_full": case_name_full,
        "petitioner": petitioner,
        "respondent": respondent,
        "appeal_number": caseno_raw,
        "decision_date": decision_date,
        "bench_members": json.dumps(bench_members, ensure_ascii=False),
        "outcome": outcome,
        "authored_by": authored_by,
        "summary": summary,
        "questions_json": json.dumps(questions, ensure_ascii=False),
        "laws_json": json.dumps(laws, ensure_ascii=False),
        "keywords": ", ".join(keywords),
        "precedents_json": json.dumps(precedents, ensure_ascii=False),
        "cited_by_json": json.dumps(cited_by, ensure_ascii=False),
        "full_text": full_text,
        "source_url": source_url,
        "enriched": 0 if is_stub else 1,
    }

# ---------------------------------------------------------------------------
# SQLite + Windows-Safe CSV Storage
# ---------------------------------------------------------------------------
def init_db():
    con = sqlite3.connect(DB_FILE, check_same_thread=False)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    cols_ddl = ", ".join(
        f"{c} INTEGER PRIMARY KEY" if c == "case_id" else f"{c} TEXT"
        for c in CSV_FIELDS
    )
    con.execute(f"CREATE TABLE IF NOT EXISTS referred_cases ({cols_ddl})")
    con.execute("""
        CREATE TABLE IF NOT EXISTS referred_case_edges (
            referred_case_id INTEGER NOT NULL REFERENCES referred_cases(case_id),
            fst_case_id      TEXT NOT NULL,
            direction        TEXT NOT NULL,
            PRIMARY KEY (referred_case_id, fst_case_id, direction)
        )
    """)
    con.commit()
    return con

def save_record_to_db(con, rec, target_meta):
    placeholders = ", ".join("?" for _ in CSV_FIELDS)
    cols = ", ".join(CSV_FIELDS)
    con.execute(
        f"INSERT OR REPLACE INTO referred_cases ({cols}) VALUES ({placeholders})",
        [rec[c] for c in CSV_FIELDS],
    )
    cid = rec["case_id"]
    for fst_id in filter(None, target_meta["cited_by_fst_case_ids"].split(";")):
        con.execute(
            "INSERT OR IGNORE INTO referred_case_edges (referred_case_id, fst_case_id, direction) VALUES (?, ?, 'cited_by_fst')",
            (cid, fst_id),
        )
    for fst_id in filter(None, target_meta["cites_fst_case_ids"].split(";")):
        con.execute(
            "INSERT OR IGNORE INTO referred_case_edges (referred_case_id, fst_case_id, direction) VALUES (?, ?, 'cites_fst')",
            (cid, fst_id),
        )
    con.commit()

def export_csv_from_db(con):
    con.row_factory = sqlite3.Row
    rows = con.execute(f"SELECT {', '.join(CSV_FIELDS)} FROM referred_cases ORDER BY case_id ASC").fetchall()
    tmp = CSV_FILE.with_suffix(".tmp")
    try:
        with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
            w.writeheader()
            for r in rows:
                w.writerow(dict(r))
        for _ in range(5):
            try:
                tmp.replace(CSV_FILE)
                return len(rows)
            except (PermissionError, OSError):
                time.sleep(0.3)
        shutil.copyfile(tmp, CSV_FILE)
        tmp.unlink(missing_ok=True)
        return len(rows)
    except Exception as e:
        print(f"[Warning] CSV export delayed due to lock: {e}", flush=True)
        return len(rows)

# ---------------------------------------------------------------------------
# Network Fetcher
# ---------------------------------------------------------------------------
def fetch_html(url, pm, max_retries=5):
    tried = set()
    for _ in range(max_retries):
        proxy = pm.acquire_proxy(exclude=tried)
        if not proxy:
            break
        tried.add(proxy)
        op = urllib.request.build_opener(urllib.request.ProxyHandler({"http": f"http://{proxy}", "https": f"http://{proxy}"}))
        req = urllib.request.Request(url, headers=get_headers())
        try:
            with op.open(req, timeout=PROXY_TIMEOUT) as resp:
                raw = resp.read()
                enc = resp.info().get("Content-Encoding", "")
                html = gzip.decompress(raw).decode("utf-8", "ignore") if enc == "gzip" else raw.decode("utf-8", "ignore")
                if '<section class="body"' in html:
                    pm.release_proxy(proxy, success=True)
                    return html, proxy, 200
                pm.release_proxy(proxy, success=False, penalty=1)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                # Don't penalize proxy for target 404
                pm.release_proxy(proxy, success=True)
                return None, proxy, 404
            elif e.code == 429:
                pm.release_proxy(proxy, success=False, penalty=2, cooldown_override=120.0)
            else:
                pm.release_proxy(proxy, success=False, penalty=1)
        except Exception:
            pm.release_proxy(proxy, success=False, penalty=1)
    return None, None, 0

# ---------------------------------------------------------------------------
# Main Runner
# ---------------------------------------------------------------------------
def run(limit=0, workers=4, resume=True):
    manifest = json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))
    if limit > 0:
        manifest = manifest[:limit]

    con = init_db()
    db_lock = threading.Lock()

    already_in_db = set()
    if resume:
        already_in_db = {r[0] for r in con.execute("SELECT case_id FROM referred_cases").fetchall()}

    # 1. Immediately ingest any locally cached HTML snapshots not yet in DB
    pending = deque()
    loaded_from_disk = 0
    for item in manifest:
        cid = int(item["case_id"])
        if cid in already_in_db:
            continue
        snap_path = SNAP_DIR / f"{cid}.html"
        if snap_path.exists():
            html = snap_path.read_text(encoding="utf-8", errors="ignore")
            rec = parse_referred_html(html, item)
            if rec:
                save_record_to_db(con, rec, item)
                loaded_from_disk += 1
                continue
        pending.append(item)

    if loaded_from_disk:
        print(f"[Resume] Loaded {loaded_from_disk} already-snapped cases from disk.", flush=True)

    total_targets = len(pending)
    print("=" * 72, flush=True)
    print(f"REFERRED CASES SCRAPER (All Courts | {workers} Concurrent Proxies)", flush=True)
    print(f"Total Manifest: {len(manifest)} | Already Collected: {len(already_in_db) + loaded_from_disk} | Remaining: {total_targets}", flush=True)
    print("=" * 72, flush=True)

    if total_targets == 0:
        cnt = export_csv_from_db(con)
        print(f"All {cnt} referred cases already collected and exported to {CSV_FILE}!", flush=True)
        con.close()
        return

    pm = ConcurrentProxyManager()
    queue_lock = threading.Lock()
    stats = {"ok": 0, "stubs": 0, "requeued": 0, "failed": 0}
    pass_counts = defaultdict(int)
    stop_event = threading.Event()

    def worker_fn(wid):
        while not stop_event.is_set():
            with queue_lock:
                if not pending:
                    return
                item = pending.popleft()
                rem = len(pending)

            cid = int(item["case_id"])
            url = item["source_url"]
            html, used_proxy, status_code = fetch_html(url, pm, max_retries=5)

            if html:
                rec = parse_referred_html(html, item)
                if rec:
                    (SNAP_DIR / f"{cid}.html").write_text(html, encoding="utf-8", errors="replace")
                    with db_lock:
                        save_record_to_db(con, rec, item)
                        if rec["enriched"] == 0:
                            stats["stubs"] += 1
                        else:
                            stats["ok"] += 1
                        done_total = stats["ok"] + stats["stubs"]
                        if done_total % 25 == 0:
                            exported = export_csv_from_db(con)
                            live_c, prov_c, top_s = pm.stats()
                            print(
                                f"  >>> Checkpoint: {exported}/{len(manifest)} saved "
                                f"(+{stats['ok']} ok, {stats['stubs']} stubs, {rem} left) | "
                                f"Live: {live_c} (Proven: {prov_c}) | Top: {top_s}",
                                flush=True,
                            )
                    print(
                        f"[W{wid} | {rem:4d} left] case_id={cid} [{rec['court'] or '?'}] {rec['citation']} -> OK via {used_proxy} ({len(rec['full_text'])}c)",
                        flush=True,
                    )
                    continue

            pass_counts[cid] += 1
            if status_code == 404 or pass_counts[cid] >= 4:
                with queue_lock:
                    stats["failed"] += 1
                print(f"[W{wid} | {rem:4d} left] case_id={cid} ({item['hint_citation']}) -> Permanent skip (HTTP {status_code}, passes={pass_counts[cid]})", flush=True)
            else:
                with queue_lock:
                    pending.append(item)
                    stats["requeued"] += 1
                print(f"[W{wid} | {rem:4d} left] case_id={cid} ({item['hint_citation']}) -> Requeued (pass {pass_counts[cid]})", flush=True)
                time.sleep(0.5)

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(worker_fn, i + 1) for i in range(workers)]
        for f in concurrent.futures.as_completed(futs):
            f.result()

    final_count = export_csv_from_db(con)
    con.close()
    print("\n" + "=" * 72, flush=True)
    print(f"COMPLETE! Total rows in {CSV_FILE}: {final_count}", flush=True)
    print("=" * 72, flush=True)

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--no-resume", action="store_true")
    args = p.parse_args()
    run(limit=args.limit, workers=args.workers, resume=not args.no_resume)
