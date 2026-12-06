"""Fetch the FST case pages that were never saved, and write what they hold to a CSV.

Reads output/coverage/fst_pages_to_fetch.csv (site IDs of FST cases with no page in
dataset/snapshots/), requests only https://pakistancaselaw.com/case/<site_id>/ for
each, one at a time with a pause between requests, and:

  - saves each page as dataset/snapshots/<site_id>.html (only if the page is the
    case that was asked for)
  - writes output/coverage/fst_fetched_pages.csv: one row per case with the
    headnote fields (summary, questions, laws, keywords, bench, appeal number,
    decision date, author) and a status

Pages already saved are skipped, so the script can be stopped and run again.
Nothing else on the site is requested.

Usage:
    python dataset/fetch_fst_pages.py                       # direct
    python dataset/fetch_fst_pages.py --proxy socks5://127.0.0.1:9050   # e.g. Tor
    python dataset/fetch_fst_pages.py --proxy http://user:pass@host:port
    python dataset/fetch_fst_pages.py --proxy-file pk.txt in.txt   # rotate through lists
A proxy list holds one proxy per line (scheme://host:port; a bare host:port is read as
http). Each page goes through a different proxy, a proxy that fails is dropped, and
certificate checks stay on, so a proxy can neither read nor change the page.
SOCKS proxies need:  pip install "httpx[socks]"
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
import time
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TARGETS = ROOT / "output" / "coverage" / "fst_pages_to_fetch.csv"
OUT_CSV = ROOT / "output" / "coverage" / "fst_fetched_pages.csv"
SNAPSHOTS = HERE / "snapshots"
BASE = "https://pakistancaselaw.com"
HEADERS = {
    "User-Agent": ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/131.0 Safari/537.36"),
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "en-US,en;q=0.9",
}
COLUMNS = ["site_id", "citation", "link", "status", "summary", "questions", "laws",
           "keywords", "bench_members", "appeal_number", "decision_date", "authored_by",
           "precedents"]

sys.path.insert(0, str(HERE))
from parse_case_html import parse_page  # noqa: E402


def row_from(site_id: str, link: str, citation: str, status: str, page: dict | None) -> dict:
    row = dict.fromkeys(COLUMNS, "")
    row.update(site_id=site_id, link=link, citation=citation, status=status)
    if page:
        row.update(
            citation=page.get("citation") or citation,
            summary=page.get("summary", ""),
            questions=json.dumps(page.get("questions", []), ensure_ascii=False),
            laws=json.dumps(page.get("laws", []), ensure_ascii=False),
            keywords=", ".join(page.get("keywords", [])),
            bench_members=json.dumps(page.get("bench_members", []), ensure_ascii=False),
            appeal_number=page.get("appeal_number", ""),
            decision_date=page.get("decision_date", ""),
            authored_by=page.get("authored_by", ""),
            precedents=json.dumps(page.get("precedents", []), ensure_ascii=False))
    return row


def read_proxies(files: list[str]) -> list[str]:
    seen: dict[str, None] = {}
    for name in files:
        for line in Path(name).read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            seen[line if "://" in line else f"http://{line}"] = None
    proxies = list(seen)
    random.shuffle(proxies)
    return proxies


def fetch_once(site_id: str, proxy: str | None, timeout: float) -> tuple[str | None, str, bool]:
    """(html, status, proxy_is_usable). Only the case page itself is requested."""
    url = f"{BASE}/case/{site_id}/"
    try:
        with httpx.Client(headers=HEADERS, proxy=proxy, follow_redirects=True,
                          timeout=timeout, verify=True) as client:
            r = client.get(url)
    except Exception as e:  # dead, slow or refusing proxy
        return None, f"network error: {type(e).__name__}", False
    # the case URL redirects to a longer one on the same site; anything else is refused
    if r.url.host != "pakistancaselaw.com" or not r.url.path.startswith(f"/case/{site_id}"):
        return None, f"redirected away to {r.url.host}", False
    if r.status_code == 200:
        return r.text, "ok", True
    if r.status_code == 404 or r.status_code == 410:
        return None, f"HTTP {r.status_code}", True  # the page really is not there
    return None, f"HTTP {r.status_code}", False


def fetch(site_id: str, proxies: list[str], direct: str | None, max_tries: int
          ) -> tuple[str | None, str]:
    status = "no attempt"
    for _ in range(max_tries):
        proxy = proxies.pop() if proxies else direct
        if proxy is None and direct is None and not proxies and _ > 0:
            break
        html, status, usable = fetch_once(site_id, proxy, 8 if proxy else 60)
        if html or (usable and status.startswith("HTTP 4")):
            return html, status
        if proxy and not usable:
            continue  # dropped: popped from the list and not put back
        time.sleep(random.uniform(10, 20))
    return None, status


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--proxy", help="one proxy URL, e.g. socks5://127.0.0.1:9050")
    parser.add_argument("--proxy-file", nargs="+", metavar="FILE",
                        help="proxy list file(s) to rotate through, one page per proxy")
    parser.add_argument("--tries", type=int, default=25, help="proxies to try per page")
    parser.add_argument("--min-wait", type=float, default=6.0, help="seconds between requests")
    parser.add_argument("--max-wait", type=float, default=12.0)
    args = parser.parse_args()

    with TARGETS.open(newline="", encoding="utf-8") as f:
        targets = list(csv.DictReader(f))
    SNAPSHOTS.mkdir(exist_ok=True)
    rows = []
    proxies = read_proxies(args.proxy_file) if args.proxy_file else []
    print(f"{len(targets)} pages; {len(proxies)} proxies in the rotation", flush=True)
    for i, t in enumerate(targets, 1):
        sid, link, citation = t["site_id"], t["link"], t["citation"]
        saved = SNAPSHOTS / f"{sid}.html"
        if saved.exists():
            page = parse_page(saved.read_text(encoding="utf-8", errors="replace"))
            rows.append(row_from(sid, link, citation, "already saved", page))
            continue
        html, status = fetch(sid, proxies, args.proxy, args.tries)
        page = parse_page(html) if html else None
        if html and (not page or str(page["site_id"]) != sid):
            status, page = "page is not the case asked for", None
        if page:
            saved.write_text(html, encoding="utf-8")
            if not page.get("questions"):
                status = "ok, no headnote on page"
        rows.append(row_from(sid, link, citation, status, page))
        print(f"[{i}/{len(targets)}] {sid}: {status} ({len(proxies)} proxies left)", flush=True)
        time.sleep(random.uniform(args.min_wait, args.max_wait))

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    ok = sum(r["status"].startswith("ok") or r["status"] == "already saved" for r in rows)
    print(f"{ok}/{len(rows)} pages saved; details in {OUT_CSV}")


if __name__ == "__main__":
    main()
