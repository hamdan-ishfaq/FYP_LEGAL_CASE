"""Which FST judgments, and which cases FST judgments refer to, are missing from
the knowledge base.

Compares the scraped data with the built corpus (``data/build/corpus.db``; run
``python -m fstlegal.corpus.build`` first) and writes, to ``output/coverage/``:

- ``fst_cases_missing.csv``: FST records that are not in the corpus, and why
- ``fst_referred_missing.csv``: cases cited in FST judgments that are not in the
  corpus, one row per cited case, with its site ID and link where known
- ``fst_referred_name_only.csv``: references that give only a case name, which
  need a manual search before they can be fetched
- ``fst_referred_all.csv``: every case cited in FST judgments, with where it
  is in the corpus
- ``fst_all_missing.csv``: all of the above that is missing, in one file
- ``summary.md``

References come from two places: the precedent list on each FST judgment's
page (``precedents_json``, with site IDs), and the citations extracted from
the judgment text (``output/referred_cases.csv``). A cited citation is matched
to a site ID through every citation-to-site pairing the scraped pages give
(precedent and cited-by lists, scrape manifests) and through the corpus's own
citations.

Run: ``python scripts/fst_coverage.py``
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from fstlegal.corpus.build import DEFAULT_OUT
from fstlegal.corpus.cases import CASE_SOURCES, _int, _open, _str
from fstlegal.corpus.citations import citation_key

ROOT = Path(__file__).resolve().parents[1]
EXTRACTED = ROOT / "output" / "referred_cases.csv"
MANIFESTS = (ROOT / "dataset" / "sc_targets_manifest.json",
             ROOT / "dataset" / "referred_targets_manifest.json")
OUT_DIR = ROOT / "output" / "coverage"
SITE = "https://pakistancaselaw.com/case/{}"  # redirects to the full case page


def link(site_id: int | None, url: str = "") -> str:
    return url or (SITE.format(site_id) if site_id else "")


class SiteIndex:
    """Citation key -> site ID, with a name and URL per site where known."""

    def __init__(self, corpus: sqlite3.Connection):
        self.votes: defaultdict[str, Counter] = defaultdict(Counter)
        self.name: dict[int, str] = {}
        self.url: dict[int, str] = {}
        self.queued: set[int] = set()  # in a scrape manifest
        for key, site, title, url in corpus.execute(
                "SELECT c.key, j.site_id, j.title, j.source_url FROM citations c "
                "JOIN judgments j ON j.id = c.judgment_id"):
            self.votes[key][site] += 100  # the corpus's own citation wins
            self.name[site], self.url[site] = title, url
        for path in MANIFESTS:
            for t in json.loads(path.read_text(encoding="utf-8")):
                site = _int(t.get("site_id"))
                if not site:
                    continue
                self.queued.add(site)
                self.url.setdefault(site, t.get("source_url") or "")
                self.name.setdefault(site, _str(t.get("hint_case_name")))
                if t.get("hint_citation"):
                    self.votes[citation_key(t["hint_citation"])][site] += 10
        for source in CASE_SOURCES:
            con = _open(source)
            table = "referred_cases" if source.name == "referred" else "cases"
            cols = ["precedents_json"] + ([] if source.name == "fst" else ["cited_by_json"])
            for col in cols:
                for (value,) in con.execute(f"SELECT {col} FROM {table}"):
                    for p in _items(value):
                        site = _int(p.get("site_id"))
                        if site and p.get("citation"):
                            self.votes[citation_key(p["citation"])][site] += 1
                            if p.get("name"):
                                self.name.setdefault(site, _str(p["name"]))
            con.close()

    def site_for(self, citation: str) -> int | None:
        votes = self.votes.get(citation_key(citation))
        return votes.most_common(1)[0][0] if votes else None


_SC_REPORTS = re.compile(r"\b(SCMR|SC|SUPREME COURT|PSC|SCJ|SCP)\b")
_HC_REPORTS = re.compile(r"\b(LAHORE|KARACHI|PESHAWAR|QUETTA|ISLAMABAD|CLC|MLD|YLR|CLD|LHC|"
                         r"SHC|PHC|BHC|IHC)\b")
_OLD_REPORTS = re.compile(r"\b(AIR|DACCA|FC|IA|ILR|PC)\b")


def where_to_look(citation: str) -> str:
    """A hint for finding a cited case the scrape does not have."""
    key = citation_key(citation)
    year = int(m[1]) if (m := re.search(r"\b(1[89]\d\d|20\d\d)\b", key)) else None
    if _OLD_REPORTS.search(key):
        return "Indian, Federal Court or East Pakistan report: probably not on the site"
    if _SC_REPORTS.search(key):
        if year and year < 1970:
            return "Supreme Court before 1970: older than the SC scrape (1970 onwards)"
        return "Supreme Court: not in the SC scrape list; search the site by citation"
    if _HC_REPORTS.search(key):
        return "High Court: High Courts were not scraped except as FST references"
    if "PLC" in key:
        return "PLC service/labour report, court not stated: search the site by citation"
    return "search the site by citation"


def _items(value) -> list[dict]:
    if not isinstance(value, str) or not value.strip():
        return []
    try:
        parsed = json.loads(value)
    except ValueError:
        return []
    return [p for p in parsed if isinstance(p, dict)] if isinstance(parsed, list) else []


def write(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["none"])
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--corpus", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args()
    if not args.corpus.exists():
        raise SystemExit(f"{args.corpus} not found; run python -m fstlegal.corpus.build first")

    corpus = sqlite3.connect(f"file:{args.corpus.as_posix()}?mode=ro", uri=True)
    in_corpus = {site: (jid, src, court) for jid, site, src, court in corpus.execute(
        "SELECT id, site_id, source, court FROM judgments")}
    index = SiteIndex(corpus)

    fst_con = _open(CASE_SOURCES[0])
    fst = [dict(r) for r in fst_con.execute(
        "SELECT id, citation, year, reporter, case_name, site_id, source_url, full_text, "
        "precedents_json FROM cases ORDER BY id")]
    fst_con.close()

    # 1. FST judgments not in the corpus
    missing_fst = []
    for r in fst:
        site = _int(r["site_id"])
        if site in in_corpus:
            continue
        text = _str(r["full_text"])
        reason = ("no site ID: listed in the FST index but no judgment page was found"
                  if not site else "judgment text missing" if not text
                  else "judgment text too short (the site shows no text)")
        missing_fst.append({"fst_db_id": r["id"], "citation": r["citation"], "year": r["year"],
                            "reporter": r["reporter"], "case_name": r["case_name"],
                            "site_id": site or "", "link": link(site, _str(r["source_url"])),
                            "reason": reason})

    # 2. cases cited in FST judgments
    def bare_key(citation: str) -> str:  # some FST citations are wrapped in brackets
        return citation_key(_str(citation).strip("() "))

    fst_by_key = {bare_key(r["citation"]): r for r in fst}
    cited: dict[str, dict] = {}  # one entry per cited case

    def add(key: str, citation: str, site: int | None, name: str, court: str,
            citing: dict, via: str) -> None:
        entry = cited.setdefault(key, {"citation": citation, "site_id": site, "name": name,
                                       "court": court, "citing": {}, "via": set()})
        entry["site_id"] = entry["site_id"] or site
        entry["name"] = entry["name"] or name
        if entry["court"] in ("", "Unknown") and court:
            entry["court"] = court
        entry["citing"][citing["id"]] = citing
        entry["via"].add(via)

    for r in fst:
        for p in _items(r["precedents_json"]):
            site = _int(p.get("site_id"))
            citation = _str(p.get("citation"))
            key = f"site:{site}" if site else f"cit:{citation_key(citation)}"
            add(key, citation, site, _str(p.get("name")), "", r, "precedent list on the page")

    name_only = []
    unmatched_citing = Counter()
    with EXTRACTED.open(encoding="utf-8") as f:
        for x in csv.DictReader(f):
            raw_citing = bare_key(x["citing_case_id"])
            citing = fst_by_key.get(raw_citing) or next(
                (r for k, r in fst_by_key.items() if k.startswith(raw_citing)
                 or raw_citing.startswith(k)), None)
            if citing is None:
                unmatched_citing[x["citing_case_id"]] += 1
                continue
            citation = _str(x["cited_citation_normalised"])
            if not citation:
                name_only.append({"cited_case_name": x["cited_case_name"],
                                  "court_guess": x["cited_court"],
                                  "year": x["cited_year"], "confidence": x["confidence"],
                                  "cited_by_fst_citation": citing["citation"],
                                  "cited_by_fst_site_id": citing["site_id"] or "",
                                  "cited_by_fst_link": link(_int(citing["site_id"]),
                                                            _str(citing["source_url"])),
                                  "context": x["context_snippet"]})
                continue
            site = index.site_for(citation)
            key = f"site:{site}" if site else f"cit:{citation_key(citation)}"
            add(key, citation, site, x["cited_case_name"], x["cited_court"], citing,
                "citation in the judgment text")

    all_rows, missing_rows = [], []
    for entry in cited.values():
        site = entry["site_id"]
        hit = in_corpus.get(site) if site else None
        citing = sorted(entry["citing"].values(), key=lambda r: r["id"])
        row = {
            "cited_citation": entry["citation"],
            "cited_case_name": entry["name"] or index.name.get(site, ""),
            "site_id": site or "",
            "link": link(site, index.url.get(site, "")) if site else "",
            "times_cited_by_fst": len(citing),
            "found_via": "; ".join(sorted(entry["via"])),
            "in_knowledge_base": "yes" if hit else "no",
            "judgment_id": hit[0] if hit else "",
            "collection": hit[1] if hit else "",
            "court": hit[2] if hit else entry["court"],
            "cited_by_fst_citations": " | ".join(_str(r["citation"]) for r in citing),
            "cited_by_fst_site_ids": " | ".join(str(_int(r["site_id"]) or "") for r in citing),
        }
        all_rows.append(row)
        if not hit:
            row = dict(row)
            row["status"] = ("site ID known, in the Supreme Court scrape list but not yet "
                             "downloaded" if site and site in index.queued
                             else "site ID known, not in any scrape list" if site
                             else "citation only: no site ID found for it")
            row["where_to_look"] = ("open the link" if site
                                    else where_to_look(entry["citation"]))
            missing_rows.append(row)

    order = lambda r: (-r["times_cited_by_fst"], r["cited_citation"])  # noqa: E731
    all_rows.sort(key=order)
    missing_rows.sort(key=lambda r: (not r["site_id"], *order(r)))
    out = args.out
    write(out / "fst_cases_missing.csv", missing_fst)
    write(out / "fst_referred_missing.csv", missing_rows)
    write(out / "fst_referred_name_only.csv", name_only)
    write(out / "fst_referred_all.csv", all_rows)

    # everything missing in one file: FST judgments, then cited cases, then name-only
    combined = []
    for r in missing_fst:
        combined.append({"missing_type": "FST judgment not in the knowledge base",
                         "citation": r["citation"], "case_name": r["case_name"],
                         "site_id": r["site_id"], "link": r["link"], "fst_db_id": r["fst_db_id"],
                         "times_cited_by_fst": "", "cited_by_fst_citations": "",
                         "cited_by_fst_site_ids": "", "status": r["reason"],
                         "where_to_look": "open the link" if r["link"] else
                         "search the site by citation or party names"})
    for r in missing_rows:
        combined.append({"missing_type": "case cited by FST, not in the knowledge base",
                         "citation": r["cited_citation"], "case_name": r["cited_case_name"],
                         "site_id": r["site_id"], "link": r["link"], "fst_db_id": "",
                         "times_cited_by_fst": r["times_cited_by_fst"],
                         "cited_by_fst_citations": r["cited_by_fst_citations"],
                         "cited_by_fst_site_ids": r["cited_by_fst_site_ids"],
                         "status": r["status"], "where_to_look": r["where_to_look"]})
    for r in name_only:
        combined.append({"missing_type": "case cited by FST by name only (no citation)",
                         "citation": "", "case_name": r["cited_case_name"], "site_id": "",
                         "link": "", "fst_db_id": "", "times_cited_by_fst": 1,
                         "cited_by_fst_citations": r["cited_by_fst_citation"],
                         "cited_by_fst_site_ids": r["cited_by_fst_site_id"],
                         "status": f"name only, extraction confidence {r['confidence']}",
                         "where_to_look": "search the site by party names"})
    write(out / "fst_all_missing.csv", combined)

    status = Counter(r["status"] for r in missing_rows)
    by_coll = Counter(r["collection"] for r in all_rows if r["collection"])
    by_via = Counter(r["found_via"] for r in all_rows)
    in_kb_via = Counter(r["found_via"] for r in all_rows if r["in_knowledge_base"] == "yes")
    lines = [
        "# FST coverage of the knowledge base", "",
        f"Corpus: `{args.corpus}`", "",
        "## FST judgments", "",
        f"- FST records scraped: {len(fst)}",
        f"- In the knowledge base: {len(fst) - len(missing_fst)}",
        f"- Missing: {len(missing_fst)} (`fst_cases_missing.csv`)",
    ]
    lines += [f"  - {reason}: {n}" for reason, n in
              Counter(r["reason"] for r in missing_fst).most_common()]
    lines += [
        "", "## Cases cited in FST judgments", "",
        f"- Distinct cited cases: {len(all_rows)}",
        f"- In the knowledge base: {len(all_rows) - len(missing_rows)} "
        f"({', '.join(f'{c} {n}' for c, n in by_coll.most_common())})",
        f"- Missing: {len(missing_rows)} (`fst_referred_missing.csv`)",
    ]
    lines += [f"  - {s}: {n}" for s, n in status.most_common()]
    lines += ["", "Missing cited cases by where to look:"]
    lines += [f"- {w}: {n}" for w, n in
              Counter(r["where_to_look"] for r in missing_rows).most_common()]
    lines += ["", "By where the reference was found (in knowledge base / all):"]
    lines += [f"- {v}: {in_kb_via[v]} / {n}" for v, n in by_via.most_common()]
    lines += ["", f"- References giving only a case name: {len(name_only)} "
              "(`fst_referred_name_only.csv`)"]
    if unmatched_citing:
        lines.append(f"- Extracted references whose citing FST judgment could not be "
                     f"identified: {sum(unmatched_citing.values())}")
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
