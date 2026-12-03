"""
sc_scraper.py
=============
Phase 3 & 4: High-throughput, scalable Supreme Court of Pakistan case collector.

Design for ~35,354 cases:
  - Uses sc_proxy_pool.ConcurrentProxyManager (10-14 workers, 1.8s per-IP cooldown)
  - Saves raw HTML losslessly as gzipped snapshots: dataset/sc_snapshots/{site_id}.html.gz
  - Writes incrementally ONLY to SQLite WAL DB (dataset/supreme_court.db) with GraphRAG
    normalized tables (cases, judges, case_judges, laws, case_laws, precedents, cited_by_edges)
  - Streams export to standalone dataset/supreme_court_cases.csv every 2,500 cases & on exit
  - Never touches fst_cases.csv, fst.db, referred_cases.csv, or referred_cases.db.
"""

import argparse
import concurrent.futures
import csv
import gzip
import json
import re
import shutil
import sqlite3
import sys
import threading
import time
from collections import defaultdict, deque
from html import unescape
from pathlib import Path

from sc_proxy_pool import BASE_URL, ConcurrentProxyManager, fetch_url_via_proxy

try:
    csv.field_size_limit(sys.maxsize)
except OverflowError:
    csv.field_size_limit(2147483647)

HERE = Path(__file__).parent
MANIFEST_FILE = HERE / "sc_targets_manifest.json"
SNAP_DIR = HERE / "sc_snapshots"
DB_FILE = HERE / "supreme_court.db"
CSV_FILE = HERE / "supreme_court_cases.csv"
FAILED_FILE = HERE / "sc_failed.json"
LOG_FILE = HERE / "sc_scrape_run_v3.log"

SNAP_DIR.mkdir(exist_ok=True)

CSV_FIELDS = [
    "case_id",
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

    def close(self):
        with self._lock:
            self._f.flush()
            self._f.close()


TAG_RE = re.compile(r"<[^>]+>")


def strip_tags(s):
    return re.sub(r"\s+", " ", TAG_RE.sub(" ", unescape(s))).strip()


def parse_citation_parts(raw, hint_year=None):
    raw = (raw or "").strip()
    ym = re.search(r"\b(19\d\d|20\d\d)\b", raw)
    year = int(ym.group(1)) if ym else hint_year

    rep = re.sub(r"^\(?\s*(19\d\d|20\d\d)\s*\)?\.?\s*", "", raw)
    rep = re.sub(r"\s*[\(\[]?\s*\d{1,5}[a-z]*\s*[\)\]]?\s*$", "", rep, flags=re.I)
    rep = rep.strip().rstrip(".,")

    pm = re.search(r"(\d{1,5}[a-z]*)\s*[\)\]]?\s*$", raw, re.I)
    page = pm.group(1) if pm else ""
    return year, rep, page


def parse_sc_html(html, meta):
    m_body = re.search(r'<section class="body"[^>]*>(.*?)</section>', html, re.DOTALL)
    if not m_body:
        return None
    raw_body = m_body.group(1).strip()
    is_stub = "No judgment text available" in raw_body

    m_cite = re.search(r'<div class="p-cite">([^<]+)</div>', html)
    citation = unescape(m_cite.group(1).strip()) if m_cite else meta.get("hint_citation", "")
    year, reporter, page = parse_citation_parts(citation, meta.get("hint_year"))

    m_court = re.search(r'<div class="p-court">\[?([^\]<]+)\]?</div>', html)
    court = unescape(m_court.group(1).strip()) if m_court else "Supreme Court of Pakistan"

    m_bench = re.search(r'<div class="p-bench">Present:\s*(.*?)</div>', html, re.DOTALL)
    bench_raw = strip_tags(m_bench.group(1)) if m_bench else ""
    bench_raw = re.sub(r",?\s*\b(JJ?\.?|Members?|Chairm[ae]n|C\.?\s*J\.?)\s*$", "", bench_raw, flags=re.I)
    bench_members = [
        n.strip() for n in re.split(r",\s*|\s+and\s+", bench_raw)
        if n.strip() and n.strip().upper().rstrip(".") not in {"J", "JJ", "MEMBER", "MEMBERS", "CJ"}
    ]

    m_parties = re.search(
        r'<h1 class="p-parties"><span>(.*?)</span>\s*<span class="p-vs">.*?</span>\s*<span>(.*?)</span></h1>',
        html, re.DOTALL,
    )
    if m_parties:
        petitioner = strip_tags(m_parties.group(1))
        respondent = strip_tags(m_parties.group(2))
        case_name_full = f"{petitioner} vs {respondent}"
    else:
        petitioner = ""
        respondent = ""
        case_name_full = meta.get("hint_case_name", "")

    m_caseno = re.search(r'<div class="p-caseno">(.*?)</div>', html, re.DOTALL)
    caseno_raw = strip_tags(m_caseno.group(1)) if m_caseno else ""
    m_date = re.search(r"decided on (.+?)\.?\s*$", caseno_raw, re.I)
    decision_date = m_date.group(1).strip() if m_date else ""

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

    m_sum = re.search(r'<section class="headnote">.*?<p>(.*?)</p>', html, re.DOTALL)
    summary = strip_tags(m_sum.group(1)) if m_sum else ""

    questions = []
    m_qs = re.search(r'<div class="hn-qs">.*?<ul>(.*?)</ul>', html, re.DOTALL)
    if m_qs:
        questions = [strip_tags(li) for li in re.findall(r"<li>(.*?)</li>", m_qs.group(1), re.DOTALL)]

    laws = []
    m_laws = re.search(r'<div class="hn-laws">.*?<ul>(.*?)</ul>', html, re.DOTALL)
    if m_laws:
        for li in re.findall(r"<li>(.*?)</li>", m_laws.group(1), re.DOTALL):
            txt = strip_tags(li)
            parts = txt.split(",", 1)
            laws.append({"provision": parts[0].strip(), "act": parts[1].strip() if len(parts) == 2 else ""})

    keywords = [unescape(k) for k in re.findall(r'<span class="hn-tag">([^<]+)</span>', html)]

    precedents = [
        {"citation": unescape(cm.group(3).strip()), "site_id": int(cm.group(1)), "name": ""}
        for cm in re.finditer(r'<a class="cl" href="/case/(\d+)/([^"]*)">([^<]+)</a>', raw_body)
    ]

    cited_by = []
    m_cb = re.search(r'<section class="citedby"[^>]*>(.*?)</section>', html, re.DOTALL)
    if m_cb:
        for cm in re.finditer(
            r'<li>\s*<a[^>]+href="/case/(\d+)/[^"]*"[^>]*>(.*?)</a>(?:\s*<span class="cbc">(.*?)</span>)?',
            m_cb.group(1), re.DOTALL,
        ):
            cited_by.append({
                "site_id": int(cm.group(1)),
                "name": strip_tags(cm.group(2)),
                "citation": unescape(cm.group(3).strip()) if cm.group(3) else "",
            })

    m_url = re.search(r"var URL_=['\"]([^'\"]+)['\"]", html)
    source_url = m_url.group(1) if m_url else meta.get("source_url", f"{BASE_URL}/case/{meta['case_id']}/")

    full_text = "" if is_stub else strip_tags(raw_body)
    if not is_stub and len(full_text) < 20:
        return None

    return {
        "case_id": int(meta["case_id"]),
        "site_id": int(meta["site_id"]),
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
        "_bench_list": bench_members,
        "_laws_list": laws,
        "_prec_list": precedents,
        "_cb_list": cited_by,
    }


def init_db():
    con = sqlite3.connect(DB_FILE, check_same_thread=False)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript("""
        CREATE TABLE IF NOT EXISTS cases (
            case_id         INTEGER PRIMARY KEY,
            site_id         INTEGER UNIQUE NOT NULL,
            citation        TEXT,
            year            INTEGER,
            reporter        TEXT,
            page            TEXT,
            court           TEXT,
            case_name_full  TEXT,
            petitioner      TEXT,
            respondent      TEXT,
            appeal_number   TEXT,
            decision_date   TEXT,
            bench_members   TEXT,
            outcome         TEXT,
            authored_by     TEXT,
            summary         TEXT,
            questions_json  TEXT,
            laws_json       TEXT,
            keywords        TEXT,
            precedents_json TEXT,
            cited_by_json   TEXT,
            full_text       TEXT,
            source_url      TEXT,
            enriched        INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS judges (
            id   INTEGER PRIMARY KEY,
            name TEXT UNIQUE NOT NULL
        );
        CREATE TABLE IF NOT EXISTS case_judges (
            case_id  INTEGER NOT NULL REFERENCES cases(case_id),
            judge_id INTEGER NOT NULL REFERENCES judges(id),
            PRIMARY KEY (case_id, judge_id)
        );
        CREATE TABLE IF NOT EXISTS laws (
            id        INTEGER PRIMARY KEY,
            provision TEXT NOT NULL,
            act       TEXT NOT NULL,
            UNIQUE (provision, act)
        );
        CREATE TABLE IF NOT EXISTS case_laws (
            case_id INTEGER NOT NULL REFERENCES cases(case_id),
            law_id  INTEGER NOT NULL REFERENCES laws(id),
            PRIMARY KEY (case_id, law_id)
        );
        CREATE TABLE IF NOT EXISTS precedents (
            case_id       INTEGER NOT NULL REFERENCES cases(case_id),
            cited_site_id INTEGER NOT NULL,
            cited_citation TEXT,
            PRIMARY KEY (case_id, cited_site_id)
        );
        CREATE TABLE IF NOT EXISTS cited_by_edges (
            case_id        INTEGER NOT NULL REFERENCES cases(case_id),
            citing_site_id INTEGER NOT NULL,
            citing_citation TEXT,
            PRIMARY KEY (case_id, citing_site_id)
        );
        CREATE INDEX IF NOT EXISTS idx_sc_year ON cases(year);
        CREATE INDEX IF NOT EXISTS idx_sc_enriched ON cases(enriched);
    """)
    con.commit()
    return con


def save_record_to_db(con, rec, commit=False):
    cid = rec["case_id"]
    placeholders = ", ".join("?" for _ in CSV_FIELDS)
    cols = ", ".join(CSV_FIELDS)
    con.execute(
        f"INSERT OR REPLACE INTO cases ({cols}) VALUES ({placeholders})",
        [rec[c] if rec[c] != "" or c != "year" else None for c in CSV_FIELDS],
    )
    for jname in rec["_bench_list"]:
        con.execute("INSERT OR IGNORE INTO judges(name) VALUES (?)", (jname,))
        jid = con.execute("SELECT id FROM judges WHERE name=?", (jname,)).fetchone()[0]
        con.execute("INSERT OR IGNORE INTO case_judges(case_id, judge_id) VALUES (?, ?)", (cid, jid))
    for l in rec["_laws_list"]:
        prov, act = l["provision"], l["act"]
        con.execute("INSERT OR IGNORE INTO laws(provision, act) VALUES (?, ?)", (prov, act))
        lid = con.execute("SELECT id FROM laws WHERE provision=? AND act=?", (prov, act)).fetchone()[0]
        con.execute("INSERT OR IGNORE INTO case_laws(case_id, law_id) VALUES (?, ?)", (cid, lid))
    for p in rec["_prec_list"]:
        con.execute(
            "INSERT OR IGNORE INTO precedents(case_id, cited_site_id, cited_citation) VALUES (?, ?, ?)",
            (cid, p["site_id"], p["citation"]),
        )
    for cb in rec["_cb_list"]:
        con.execute(
            "INSERT OR IGNORE INTO cited_by_edges(case_id, citing_site_id, citing_citation) VALUES (?, ?, ?)",
            (cid, cb["site_id"], cb["citation"]),
        )
    if commit:
        con.commit()


def export_csv_streaming(con):
    """Streams rows from SQLite to supreme_court_cases.csv cleanly without holding all text in RAM."""
    tmp = CSV_FILE.with_suffix(".tmp")
    con.row_factory = sqlite3.Row
    cur = con.execute(f"SELECT {', '.join(CSV_FIELDS)} FROM cases ORDER BY year DESC, case_id ASC")
    count = 0
    try:
        with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
            w.writeheader()
            while True:
                batch = cur.fetchmany(500)
                if not batch:
                    break
                for row in batch:
                    d = dict(row)
                    if d["year"] is None:
                        d["year"] = ""
                    w.writerow(d)
                    count += 1
        for _ in range(5):
            try:
                tmp.replace(CSV_FILE)
                return count
            except (PermissionError, OSError):
                time.sleep(0.3)
        shutil.copyfile(tmp, CSV_FILE)
        tmp.unlink(missing_ok=True)
        return count
    except Exception as e:
        print(f"[Warning] Streaming CSV export delayed: {e}", flush=True)
        return count


def run(limit=0, workers=10, resume=True, export_only=False, start_id=None, skip_gaps=False, log_file=None):
    log_path = Path(log_file) if log_file else LOG_FILE
    tee = Tee(log_path)
    orig_stdout, orig_stderr = sys.stdout, sys.stderr
    sys.stdout = tee
    sys.stderr = tee

    con = init_db()
    try:
        if export_only:
            n = export_csv_streaming(con)
            print(f"Exported {n:,} rows -> {CSV_FILE}", flush=True)
            return

        manifest = json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))

        already_in_db = set()
        if resume:
            already_in_db = {r[0] for r in con.execute("SELECT case_id FROM cases").fetchall()}
        max_db_id = max(already_in_db) if already_in_db else 0

        after_max = []
        earlier_gaps = []
        loaded_disk = 0
        for item in manifest:
            cid = int(item["case_id"])
            if cid in already_in_db:
                continue
            snap_gz = SNAP_DIR / f"{cid}.html.gz"
            if snap_gz.exists():
                try:
                    html = gzip.decompress(snap_gz.read_bytes()).decode("utf-8", errors="ignore")
                    rec = parse_sc_html(html, item)
                    if rec:
                        save_record_to_db(con, rec, commit=(loaded_disk % 50 == 0))
                        loaded_disk += 1
                        if cid > max_db_id:
                            max_db_id = cid
                        continue
                except Exception:
                    pass
            if start_id is not None and cid < start_id:
                continue
            if cid > max_db_id:
                after_max.append(item)
            elif not skip_gaps:
                earlier_gaps.append(item)
        if loaded_disk:
            con.commit()
            print(f"[Resume] Ingested {loaded_disk:,} cached .html.gz snapshots from disk.", flush=True)

        ordered_pending = after_max + earlier_gaps
        if limit > 0:
            ordered_pending = ordered_pending[:limit]
        pending = deque(ordered_pending)

        next_new_id = after_max[0]["case_id"] if after_max else (pending[0]["case_id"] if pending else None)
        total_rem = len(pending)
        print("=" * 75, flush=True)
        print(f"SUPREME COURT COLLECTION PIPELINE ({workers} Concurrent Proxies)", flush=True)
        print(
            f"DB Rows: {len(already_in_db) + loaded_disk:,} | Max DB case_id: {max_db_id:,} | "
            f"Resume Start ID: {next_new_id}",
            flush=True,
        )
        print(
            f"Manifest: {len(manifest):,} | Queued: {total_rem:,} "
            f"(new>max: {len(after_max):,}, earlier_gaps: {len(earlier_gaps):,}) | Log: {log_path.name}",
            flush=True,
        )
        print("=" * 75, flush=True)

        if total_rem == 0:
            cnt = export_csv_streaming(con)
            print(f"All {cnt:,} Supreme Court cases collected & exported -> {CSV_FILE}", flush=True)
            return

        pm = ConcurrentProxyManager(per_proxy_cooldown=1.6, min_proven=max(16, workers))
        _, prov_init, _, _ = pm.stats()
        if prov_init < pm.min_proven:
            pm.replenish(desired_new=max(35, workers * 2))

        queue_lock = threading.Lock()
        db_lock = threading.Lock()
        stats = {"ok": 0, "stubs": 0, "failed": 0, "requeued": 0, "last_progress_ts": time.time()}
        pass_counts = defaultdict(int)
        failed_list = []
        t_start = time.time()
        stop_event = threading.Event()

        def watchdog_fn():
            while not stop_event.wait(60):
                with db_lock:
                    done_session = stats["ok"] + stats["stubs"]
                    idle_sec = time.time() - stats["last_progress_ts"]
                with queue_lock:
                    rem = len(pending)
                live_c, prov_c, ready_c, top_s = pm.stats()
                if idle_sec >= 45:
                    print(
                        f"  [Watchdog] {done_session:,} done ({rem:,} left) | idle={idle_sec:.0f}s | "
                        f"Proxies: {prov_c} proven ({ready_c} ready, {live_c} live)",
                        flush=True,
                    )
                    if ready_c < 6:
                        pm.replenish()

        threading.Thread(target=watchdog_fn, daemon=True).start()

        def worker_fn(wid):
            while True:
                with queue_lock:
                    if not pending:
                        return
                    item = pending.popleft()
                    rem = len(pending)

                cid = int(item["case_id"])
                url = item["source_url"]
                html, used_proxy, status_code = fetch_url_via_proxy(url, pm, marker='<section class="body"', max_retries=5, timeout=9)

                if html:
                    rec = parse_sc_html(html, item)
                    if rec:
                        (SNAP_DIR / f"{cid}.html.gz").write_bytes(gzip.compress(html.encode("utf-8", errors="replace"), compresslevel=6))
                        with db_lock:
                            if rec["enriched"] == 0:
                                stats["stubs"] += 1
                            else:
                                stats["ok"] += 1
                            stats["last_progress_ts"] = time.time()
                            done_session = stats["ok"] + stats["stubs"]
                            save_record_to_db(con, rec, commit=(done_session % 25 == 0))
                            need_csv = done_session % 500 == 0
                            if need_csv:
                                exp_n = export_csv_streaming(con)
                                print(f"  *** CSV Streaming Checkpoint: {exp_n:,} rows written to {CSV_FILE.name} ***", flush=True)
                        if done_session % 50 == 0:
                            with queue_lock:
                                rem_now = len(pending)
                            elapsed_m = max(0.01, (time.time() - t_start) / 60.0)
                            rate = done_session / elapsed_m
                            eta_m = rem_now / rate if rate > 0 else 0
                            live_c, prov_c, ready_c, top_s = pm.stats()
                            print(
                                f"  >>> Progress: {done_session:,} done ({rem_now:,} left) | "
                                f"last case_id={cid} | Rate: {rate:.1f}/min (ETA: {eta_m:.0f}m) | "
                                f"Proxies: {prov_c} proven ({ready_c} ready, {live_c} live) | Top: {top_s}",
                                flush=True,
                            )
                        continue

                with queue_lock:
                    if status_code == 404:
                        stats["failed"] += 1
                        failed_list.append({"case_id": cid, "status": status_code, "url": url})
                        skip_now = True
                    else:
                        if used_proxy is not None:
                            pass_counts[cid] += 1
                        if pass_counts[cid] >= 6:
                            stats["failed"] += 1
                            failed_list.append({"case_id": cid, "status": status_code, "url": url})
                            skip_now = True
                        else:
                            pending.append(item)
                            stats["requeued"] += 1
                            skip_now = False
                    passes_now = pass_counts[cid]

                if skip_now:
                    print(f"[W{wid} | {rem:5d} left] case_id={cid} -> Permanent skip (HTTP {status_code}, passes={passes_now})", flush=True)
                else:
                    time.sleep(0.4)

        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
                futs = [ex.submit(worker_fn, i + 1) for i in range(workers)]
                for f in concurrent.futures.as_completed(futs):
                    f.result()
        finally:
            stop_event.set()
            con.commit()
            final_cnt = export_csv_streaming(con)
            if failed_list:
                FAILED_FILE.write_text(json.dumps(failed_list, indent=2), encoding="utf-8")

        print("\n" + "=" * 75, flush=True)
        print(f"RUN FINISHED: {stats['ok']:,} ok, {stats['stubs']:,} stubs, {stats['failed']:,} skipped", flush=True)
        print(f"Total rows exported to {CSV_FILE}: {final_cnt:,}", flush=True)
        print("=" * 75, flush=True)
    finally:
        con.close()
        sys.stdout = orig_stdout
        sys.stderr = orig_stderr
        tee.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--workers", type=int, default=10)
    p.add_argument("--start-id", type=int, default=None)
    p.add_argument("--skip-gaps", action="store_true")
    p.add_argument("--log-file", type=str, default=None)
    p.add_argument("--no-resume", action="store_true")
    p.add_argument("--export-only", action="store_true")
    a = p.parse_args()
    run(
        limit=a.limit,
        workers=a.workers,
        resume=not a.no_resume,
        export_only=a.export_only,
        start_id=a.start_id,
        skip_gaps=a.skip_gaps,
        log_file=a.log_file,
    )
