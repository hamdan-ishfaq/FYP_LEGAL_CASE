"""
build_referred_manifest.py
==========================
Scans dataset/fst_cases.csv (precedents_json) and dataset/snapshots/*.html
(both <section class="body"> outgoing links and <section class="citedby"> incoming links)
to build the complete, deterministic manifest of external referred cases (any court)
along with their Foreign Key mappings back to fst_cases.csv.

Output: dataset/referred_targets_manifest.json
"""

import csv
import json
import os
import re
import sys
from collections import defaultdict
from html import unescape
from pathlib import Path

try:
    csv.field_size_limit(sys.maxsize)
except OverflowError:
    csv.field_size_limit(2147483647)

HERE = Path(__file__).parent
CSV_FILE = HERE / "fst_cases.csv"
SNAP_DIR = HERE / "snapshots"
MANIFEST_FILE = HERE / "referred_targets_manifest.json"

def main():
    with open(CSV_FILE, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    fst_sids = set()
    sid_to_fst_rows = defaultdict(list)
    id_to_fst_row = {}

    for r in rows:
        cid = str(r.get("id", "")).strip()
        sid = str(r.get("site_id", "")).strip()
        id_to_fst_row[cid] = r
        if sid:
            fst_sids.add(sid)
            sid_to_fst_rows[sid].append(r)

    # Map external referred site_id -> metadata & FKs
    # Note: If a site_id is in fst_sids, exclude it per user preference (external cases only).
    targets = defaultdict(lambda: {
        "case_id": "",
        "hint_citation": "",
        "hint_case_name": "",
        "source_url": "",
        "cited_by_fst_case_ids": set(),   # FST cases whose judgment body cites this case
        "cites_fst_case_ids": set(),      # FST cases whose citedby section says this case cites them
        "referred_from_site_ids": set(),
        "referred_from_citations": set(),
    })

    # 1. From precedents_json in fst_cases.csv (outgoing citations)
    for r in rows:
        fst_id = str(r.get("id", "")).strip()
        fst_sid = str(r.get("site_id", "")).strip()
        fst_cit = str(r.get("citation", "")).strip()
        pj = (r.get("precedents_json") or "").strip()
        if not pj or pj == "[]":
            continue
        try:
            items = json.loads(pj)
        except Exception:
            continue
        for it in items:
            rsid = str(it.get("site_id", "")).strip()
            if not rsid or rsid in fst_sids:
                continue
            t = targets[rsid]
            t["case_id"] = rsid
            if not t["hint_citation"] and it.get("citation"):
                t["hint_citation"] = str(it["citation"]).strip()
            if not t["hint_case_name"] and it.get("name"):
                t["hint_case_name"] = str(it["name"]).strip()
            if not t["source_url"]:
                t["source_url"] = f"https://pakistancaselaw.com/case/{rsid}/"
            t["cited_by_fst_case_ids"].add(fst_id)
            if fst_sid:
                t["referred_from_site_ids"].add(fst_sid)
            if fst_cit:
                t["referred_from_citations"].add(fst_cit)

    # 2. From snapshots/*.html (outgoing <section class="body"> + incoming <section class="citedby">)
    snap_files = sorted(SNAP_DIR.glob("*.html"))
    for sf in snap_files:
        fst_sid = sf.stem
        fst_rows = sid_to_fst_rows.get(fst_sid, [])
        html = sf.read_text(encoding="utf-8", errors="ignore")

        # Outgoing body links
        m_body = re.search(r'<section class="body"[^>]*>(.*?)</section>', html, re.DOTALL)
        if m_body:
            for lm in re.finditer(r'<a[^>]+href="/case/(\d+)/([^"]*)"[^>]*>(.*?)</a>', m_body.group(1), re.DOTALL):
                rsid = lm.group(1)
                if rsid in fst_sids:
                    continue
                slug = lm.group(2)
                cite_txt = unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', lm.group(3))).strip())
                t = targets[rsid]
                t["case_id"] = rsid
                if not t["hint_citation"] and cite_txt:
                    t["hint_citation"] = cite_txt
                t["source_url"] = f"https://pakistancaselaw.com/case/{rsid}/{slug}"
                for fr in fst_rows:
                    t["cited_by_fst_case_ids"].add(str(fr["id"]).strip())
                    if fr.get("citation"):
                        t["referred_from_citations"].add(fr["citation"].strip())
                t["referred_from_site_ids"].add(fst_sid)

        # Incoming citedby links
        m_cb = re.search(r'<section class="citedby"[^>]*>(.*?)</section>', html, re.DOTALL)
        if m_cb:
            for lm in re.finditer(r'<li>\s*<a[^>]+href="/case/(\d+)/([^"]*)"[^>]*>(.*?)</a>(?:\s*<span class="cbc">(.*?)</span>)?', m_cb.group(1), re.DOTALL):
                rsid = lm.group(1)
                if rsid in fst_sids:
                    continue
                slug = lm.group(2)
                name_txt = unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', lm.group(3))).strip())
                cite_txt = unescape(re.sub(r'\s+', ' ', lm.group(4)).strip()) if lm.group(4) else ""
                t = targets[rsid]
                t["case_id"] = rsid
                if not t["hint_citation"] and cite_txt:
                    t["hint_citation"] = cite_txt
                if not t["hint_case_name"] and name_txt:
                    t["hint_case_name"] = name_txt
                t["source_url"] = f"https://pakistancaselaw.com/case/{rsid}/{slug}"
                for fr in fst_rows:
                    t["cites_fst_case_ids"].add(str(fr["id"]).strip())
                    if fr.get("citation"):
                        t["referred_from_citations"].add(fr["citation"].strip())
                t["referred_from_site_ids"].add(fst_sid)

    # Convert sets to sorted lists & compute union FK + direction
    def sort_id_key(x):
        return (0, int(x)) if x.isdigit() else (1, x)

    manifest = []
    cnt_cited_by_fst = 0
    cnt_cites_fst = 0
    cnt_both = 0
    for rsid in sorted(targets.keys(), key=sort_id_key):
        t = targets[rsid]
        out_ids = sorted(t["cited_by_fst_case_ids"], key=sort_id_key)
        in_ids = sorted(t["cites_fst_case_ids"], key=sort_id_key)
        all_ids = sorted(set(out_ids) | set(in_ids), key=sort_id_key)

        if out_ids and in_ids:
            direction = "both"
            cnt_both += 1
        elif out_ids:
            direction = "cited_by_fst"
            cnt_cited_by_fst += 1
        else:
            direction = "cites_fst"
            cnt_cites_fst += 1

        manifest.append({
            "case_id": int(rsid),
            "site_id": int(rsid),
            "hint_citation": t["hint_citation"],
            "hint_case_name": t["hint_case_name"],
            "source_url": t["source_url"] or f"https://pakistancaselaw.com/case/{rsid}/",
            "reference_direction": direction,
            "referred_from_case_ids": ";".join(all_ids),
            "cited_by_fst_case_ids": ";".join(out_ids),
            "cites_fst_case_ids": ";".join(in_ids),
            "referred_from_site_ids": ";".join(sorted(t["referred_from_site_ids"], key=sort_id_key)),
            "referred_from_citations": "; ".join(sorted(t["referred_from_citations"])),
        })

    MANIFEST_FILE.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Manifest saved to: {MANIFEST_FILE}")
    print(f"Total external referred cases: {len(manifest)}")
    print(f"  - cited_by_fst (cited inside FST judgments): {cnt_cited_by_fst}")
    print(f"  - cites_fst (citedby section referring to FST): {cnt_cites_fst}")
    print(f"  - both directions: {cnt_both}")

if __name__ == "__main__":
    main()
