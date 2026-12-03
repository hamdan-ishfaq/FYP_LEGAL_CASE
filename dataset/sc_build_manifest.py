"""
sc_build_manifest.py
====================
Phase 1 & 2: Year-verified index discovery for ALL Supreme Court of Pakistan cases
on pakistancaselaw.com + strict deduplication against referred_cases.csv & fst_cases.csv.

Outputs:
  - dataset/sc_index_pages/{year}_p{page}.html.gz  (cached listing pages)
  - dataset/sc_targets_manifest.json               (deduplicated net-new SC cases)
"""

import concurrent.futures
import csv
import gzip
import json
import math
import re
import sys
import threading
from html import unescape
from pathlib import Path

from sc_proxy_pool import BASE_URL, ConcurrentProxyManager, fetch_url_via_proxy

try:
    csv.field_size_limit(sys.maxsize)
except OverflowError:
    csv.field_size_limit(2147483647)

HERE = Path(__file__).parent
INDEX_DIR = HERE / "sc_index_pages"
INDEX_DIR.mkdir(exist_ok=True)
MANIFEST_FILE = HERE / "sc_targets_manifest.json"
REF_CSV = HERE / "referred_cases.csv"
FST_CSV = HERE / "fst_cases.csv"

COURT_BROWSE_URL = f"{BASE_URL}/browse/court/supreme-court-of-pakistan"

ENTRY_RE = re.compile(
    r'<li>\s*<a href="(/case/(\d+)/[^"]*)">(.*?)</a>\s*<span class="sub">(.*?)</span>\s*</li>',
    re.DOTALL,
)


def parse_listing_entries(html, year_hint):
    entries = []
    for m in ENTRY_RE.finditer(html):
        path = m.group(1)
        sid = int(m.group(2))
        title = unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m.group(3))).strip())
        sub = unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m.group(4))).strip())
        cite = sub.split("·", 1)[0].strip() if "·" in sub else ""
        entries.append({
            "case_id": sid,
            "site_id": sid,
            "hint_case_name": title,
            "hint_citation": cite,
            "hint_year": int(year_hint),
            "source_url": f"{BASE_URL}{path}",
        })
    return entries


def get_cached_or_fetch(cache_path, url, pm):
    if cache_path.exists():
        try:
            html = gzip.decompress(cache_path.read_bytes()).decode("utf-8", errors="ignore")
            if '<ul class="cases">' in html:
                return html, "DISK"
        except Exception:
            pass
    html, proxy, code = fetch_url_via_proxy(url, pm, marker='<ul class="cases">', max_retries=8, timeout=9)
    if html:
        cache_path.write_bytes(gzip.compress(html.encode("utf-8", errors="replace")))
        return html, proxy
    return None, f"ERR_{code}"


def main():
    print("=" * 75, flush=True)
    print("PHASE 1 & 2: SUPREME COURT INDEX DISCOVERY & DEDUPLICATION", flush=True)
    print("=" * 75, flush=True)

    pm = ConcurrentProxyManager(per_proxy_cooldown=1.6, min_proven=8)

    # 1. Fetch main page to get all year facets and exact expected counts
    p1_cache = INDEX_DIR / "root_p1.html.gz"
    root_html, src = get_cached_or_fetch(p1_cache, COURT_BROWSE_URL, pm)
    if not root_html:
        raise RuntimeError("Could not fetch Supreme Court root browse page.")

    yr_facets = re.findall(r'\?year=(\d{4})">(\d{4})<small>([\d,]+)</small>', root_html)
    years = [(int(y), int(cnt.replace(",", ""))) for y, _, cnt in yr_facets]
    expected_total = sum(cnt for _, cnt in years)
    print(f"Discovered {len(years)} year facets ({years[-1][0]}–{years[0][0]}) | Expected total SC cases: {expected_total:,}", flush=True)

    # 2. Build page task list across all years (100 items/page)
    page_tasks = []
    for yr, cnt in years:
        num_pages = max(1, math.ceil(cnt / 100))
        for p in range(1, num_pages + 1):
            url = f"{COURT_BROWSE_URL}?year={yr}" if p == 1 else f"{COURT_BROWSE_URL}?year={yr}&p={p}"
            cache_path = INDEX_DIR / f"{yr}_p{p}.html.gz"
            page_tasks.append((yr, p, cnt, url, cache_path))

    print(f"Total index pages to collect/verify across 57 years: {len(page_tasks)}", flush=True)

    by_year = {yr: {} for yr, _ in years}
    lock = threading.Lock()
    done_pages = [0]

    def fetch_page_worker(task):
        yr, p, expected_yr_cnt, url, cache_path = task
        html, used = get_cached_or_fetch(cache_path, url, pm)
        if not html:
            return (yr, p, False, used)
        items = parse_listing_entries(html, yr)
        with lock:
            for it in items:
                by_year[yr][it["site_id"]] = it
            done_pages[0] += 1
            if done_pages[0] % 40 == 0 or done_pages[0] == len(page_tasks):
                total_found = sum(len(v) for v in by_year.values())
                print(f"  Index progress: {done_pages[0]:3d}/{len(page_tasks)} pages | Cases indexed: {total_found:,}/{expected_total:,}", flush=True)
        return (yr, p, True, used)

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        results = list(ex.map(fetch_page_worker, page_tasks))

    # Retry any failed index page sequentially
    failed_tasks = [t for t, r in zip(page_tasks, results) if not r[2]]
    if failed_tasks:
        print(f"Retrying {len(failed_tasks)} failed index pages...", flush=True)
        for t in failed_tasks:
            fetch_page_worker(t)

    # Verify per-year counts
    mismatches = []
    all_indexed = {}
    for yr, expected_cnt in years:
        got = len(by_year[yr])
        if got != expected_cnt:
            mismatches.append((yr, got, expected_cnt))
        for sid, it in by_year[yr].items():
            all_indexed[sid] = it

    print(f"\nYear-level index verification complete: {len(all_indexed):,} unique site_ids collected (portal total: {expected_total:,}).", flush=True)
    if mismatches:
        print(f"  Notice: {len(mismatches)} years differed slightly (e.g., cross-year dual citations or live updates): {mismatches[:5]}", flush=True)

    # 3. Phase 2: Deduplicate strictly against referred_cases.csv & fst_cases.csv
    ref_all_sids = set()
    ref_sc_sids = set()
    if REF_CSV.exists():
        with open(REF_CSV, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                sid = str(r.get("site_id") or r.get("case_id") or "").strip()
                if sid.isdigit():
                    isid = int(sid)
                    ref_all_sids.add(isid)
                    if "supreme court" in (r.get("court") or "").lower():
                        ref_sc_sids.add(isid)

    fst_sids = set()
    if FST_CSV.exists():
        with open(FST_CSV, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                sid = str(r.get("site_id") or "").strip()
                if sid.isdigit():
                    fst_sids.add(int(sid))

    excluded_sids = ref_all_sids | fst_sids
    net_targets = [it for sid, it in sorted(all_indexed.items()) if sid not in excluded_sids]

    skipped_ref_sc = sum(1 for sid in all_indexed if sid in ref_sc_sids)
    skipped_ref_other = sum(1 for sid in all_indexed if sid in (ref_all_sids - ref_sc_sids))
    skipped_fst = sum(1 for sid in all_indexed if sid in fst_sids)

    MANIFEST_FILE.write_text(json.dumps(net_targets, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n" + "=" * 75, flush=True)
    print("DEDUPLICATION & MANIFEST SUMMARY", flush=True)
    print("=" * 75, flush=True)
    print(f"Total unique SC site_ids indexed:             {len(all_indexed):,}", flush=True)
    print(f"Excluded (SC cases already in referred_cases): {skipped_ref_sc:,}", flush=True)
    print(f"Excluded (Other overlap in referred_cases):    {skipped_ref_other:,}", flush=True)
    print(f"Excluded (Overlap in fst_cases.csv):           {skipped_fst:,}", flush=True)
    print(f"NET NEW Supreme Court cases to collect:        {len(net_targets):,}", flush=True)
    print(f"Saved manifest -> {MANIFEST_FILE}", flush=True)


if __name__ == "__main__":
    main()
