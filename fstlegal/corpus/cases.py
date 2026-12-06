"""Loading every case collection into one clean list of judgments.

The scraped data comes in three SQLite databases with similar but not equal
columns (see DATASET.md):

- ``dataset/fst.db``: Federal Service Tribunal judgments
- ``dataset/referred_cases.db``: judgments of other courts that FST judgments cite
  or that cite them
- ``dataset/supreme_court.db``: Supreme Court judgments, stored in git as split
  gzip parts and restored here when missing

Each record is checked and normalized the same way whichever database it came
from. A record that cannot be used is dropped, and a field that cannot be read
is emptied; both are counted by reason in an ``IngestReport`` so nothing is
lost silently. A site ID appears in one database only; if it ever appears in
two, the first source listed in ``CASE_SOURCES`` is kept.

Run ``python -m fstlegal.corpus.cases`` to check the sources without building.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import html
import json
import re
import shutil
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .citations import citation_key
from .judgments import Judgment, Precedent, looks_truncated, split_paragraphs
from .laws import LawRef, mentions, resolve
from .outcomes import normalize_outcome
from .sources import ROOT

DATASET = ROOT / "dataset"
PARTS_MANIFEST = DATASET / "parts" / "manifest.json"

MIN_TEXT_CHARS = 200  # shorter texts are portal stubs ("No judgment text available.")

# Judgments that pakistancaselaw.com itself serves cut off before the ruling.
# Their laws and precedents are usable; their outcome is not reliable.
TRUNCATED_SITE_IDS = frozenset({196802, 196007, 194790})

# The columns every source query returns, in this order.
COLUMNS = ("site_id", "citation", "year", "court", "title", "petitioner", "respondent",
           "appeal_number", "decision_date", "bench_members", "outcome", "authored_by",
           "summary", "questions_json", "laws_json", "keywords", "precedents_json",
           "cited_by_json", "full_text", "source_url")


class SourceError(RuntimeError):
    """A source database is missing or does not have the expected columns."""


@dataclass(frozen=True)
class CaseSource:
    name: str
    db: Path
    query: str  # returns COLUMNS
    default_court: str
    restore_from_parts: bool = False


CASE_SOURCES: tuple[CaseSource, ...] = (
    CaseSource("fst", DATASET / "fst.db", """
        SELECT site_id, citation, year, court,
               COALESCE(NULLIF(TRIM(case_name_full), ''), case_name) AS title,
               petitioner, respondent, appeal_number, decision_date, bench_members, outcome,
               NULL AS authored_by, summary, questions_json, laws_json, keywords,
               precedents_json, NULL AS cited_by_json, full_text, source_url
        FROM cases ORDER BY site_id, id""", "Federal Service Tribunal"),
    CaseSource("referred", DATASET / "referred_cases.db", """
        SELECT site_id, citation, year, court, case_name_full AS title, petitioner, respondent,
               appeal_number, decision_date, bench_members, outcome, authored_by, summary,
               questions_json, laws_json, keywords, precedents_json, cited_by_json,
               full_text, source_url
        FROM referred_cases ORDER BY CAST(site_id AS INTEGER), case_id""", "Unknown court"),
    CaseSource("sc", DATASET / "supreme_court.db", """
        SELECT site_id, citation, year, court, case_name_full AS title, petitioner, respondent,
               appeal_number, decision_date, bench_members, outcome, authored_by, summary,
               questions_json, laws_json, keywords, precedents_json, cited_by_json,
               full_text, source_url
        FROM cases ORDER BY site_id""", "Supreme Court of Pakistan", restore_from_parts=True),
)
SOURCE_NAMES = tuple(s.name for s in CASE_SOURCES)


# --------------------------------------------------------------------------- report

@dataclass
class IngestReport:
    rows: Counter = field(default_factory=Counter)  # per source
    kept: Counter = field(default_factory=Counter)  # per source
    dropped: defaultdict = field(default_factory=lambda: defaultdict(Counter))
    fixed: defaultdict = field(default_factory=lambda: defaultdict(Counter))
    links: Counter = field(default_factory=Counter)  # referred-link table outcomes

    def drop(self, source: str, reason: str) -> None:
        self.dropped[source][reason] += 1

    def fix(self, source: str, what: str, n: int = 1) -> None:
        if n:
            self.fixed[source][what] += n

    def markdown(self) -> str:
        lines = ["## Sources", "", "| Source | Records | Kept | Dropped |", "|---|---|---|---|"]
        for s in self.rows:
            lines.append(f"| {s} | {self.rows[s]} | {self.kept[s]} | "
                         f"{sum(self.dropped[s].values())} |")
        for s in self.rows:
            if self.dropped[s]:
                lines += ["", f"Dropped from {s}:"]
                lines += [f"- {reason}: {n}" for reason, n in self.dropped[s].most_common()]
            if self.fixed[s]:
                lines += ["", f"Repaired or filled in for {s}:"]
                lines += [f"- {what}: {n}" for what, n in sorted(self.fixed[s].items())]
        if self.links:
            lines += ["", "Referred-case link table:"]
            lines += [f"- {what}: {n}" for what, n in sorted(self.links.items())]
        return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- restoring

def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def restore_from_parts(target: Path, manifest: Path = PARTS_MANIFEST) -> None:
    """Rebuild a file stored as split gzip parts, checking every checksum. A
    file already there with the size the manifest gives is left alone."""
    if not manifest.exists():
        raise SourceError(f"{target} is missing and there is no {manifest} to restore it from")
    entries = {Path(e["target"]).name: e for e in json.loads(manifest.read_text())["files"]}
    entry = entries.get(target.name)
    if entry is None:
        raise SourceError(f"{manifest} has no entry for {target.name}")
    if target.exists() and target.stat().st_size == entry["raw_bytes"]:
        return
    tmp_gz = target.with_name(f".{target.name}.gz.tmp")
    tmp = target.with_name(f".{target.name}.tmp")
    try:
        with tmp_gz.open("wb") as out:
            for part in entry["parts"]:
                p = manifest.parent / part["file"]
                if not p.exists():
                    raise SourceError(f"missing part {p}")
                if _sha256(p) != part["sha256"]:
                    raise SourceError(f"checksum mismatch in {p}; fetch it again from git")
                with p.open("rb") as f:
                    shutil.copyfileobj(f, out)
        with gzip.open(tmp_gz, "rb") as src, tmp.open("wb") as out:
            shutil.copyfileobj(src, out)
        if _sha256(tmp) != entry["raw_sha256"]:
            raise SourceError(f"restored {target.name} does not match its checksum")
        tmp.replace(target)
    finally:
        tmp_gz.unlink(missing_ok=True)
        tmp.unlink(missing_ok=True)


def _open(source: CaseSource) -> sqlite3.Connection:
    if not source.db.exists():
        if not source.restore_from_parts:
            raise SourceError(f"{source.name}: {source.db} not found")
        restore_from_parts(source.db)
    con = sqlite3.connect(f"file:{source.db.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def read_rows(source: CaseSource) -> list[dict]:
    con = _open(source)
    try:
        cur = con.execute(source.query)
    except sqlite3.Error as e:
        raise SourceError(f"{source.name}: {source.db} does not have the expected "
                          f"columns ({e}). Has the scraper's schema changed?") from e
    names = [d[0] for d in cur.description]
    if tuple(names) != COLUMNS:
        raise SourceError(f"{source.name}: query returns {names}, expected {list(COLUMNS)}")
    rows = [dict(r) for r in cur]
    con.close()
    return rows


# --------------------------------------------------------------------------- fields

_TAG = re.compile(r"<[a-zA-Z/!][^>]{0,200}>")


def clean_text(value) -> tuple[str, bool]:
    """Plain judgment text with normalized whitespace, and whether HTML had to
    be removed."""
    if not isinstance(value, str):
        return "", False
    s = html.unescape(value)
    had_html = bool(_TAG.search(s))
    if had_html:
        s = _TAG.sub(" ", s)
    s = s.replace("\r\n", "\n").replace("\xa0", " ")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n\n", s)
    return s.strip(), had_html


def _str(value) -> str:
    if value is None:
        return ""
    s = " ".join(str(value).split())
    return "" if s.lower() in ("nan", "none", "null") else s


def _int(value) -> int | None:
    try:
        n = int(float(value))
    except (TypeError, ValueError):
        return None
    return n


def json_list(value) -> tuple[list, bool]:
    """A JSON list field, and False if the field held something that is not a
    JSON list (it is then read as empty)."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return [], True
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        return [], False
    return (parsed, True) if isinstance(parsed, list) else ([], False)


_ORDINAL = re.compile(r"(\d)(st|nd|rd|th)\b", re.IGNORECASE)
_MONTHS = {m: i for i, m in enumerate(
    ("january", "february", "march", "april", "may", "june", "july", "august", "september",
     "october", "november", "december"), 1)}
_MONTHS.update({m[:3]: i for m, i in list(_MONTHS.items())})
_MONTHS["sept"] = 9
_DATE_DMY = re.compile(r"(\d{1,2})\s*[- ]?\s*([a-z]+)\.?\s*,?\s*(\d{4})")
_DATE_MDY = re.compile(r"([a-z]+)\.?\s+(\d{1,2})\s*,?\s*(\d{4})")
_DATE_NUM = re.compile(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})")
_DATE_ISO = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
_DECIDED_ON = re.compile(r"decided\s+on\s*:?\s*(.{6,30}?\d{4})", re.IGNORECASE)


def parse_date(value) -> str | None:
    """ISO date from forms such as '21st August, 2025', 'August 21, 2025',
    '21-8-2025' or '2025-08-21'. None when no valid date is found."""
    s = _ORDINAL.sub(r"\1", _str(value)).lower()
    if not s:
        return None
    candidates = []
    if m := _DATE_ISO.search(s):
        candidates.append((m[1], m[2], m[3]))
    if m := _DATE_DMY.search(s):
        if m[2] in _MONTHS:
            candidates.append((m[3], _MONTHS[m[2]], m[1]))
    if m := _DATE_MDY.search(s):
        if m[1] in _MONTHS:
            candidates.append((m[3], _MONTHS[m[1]], m[2]))
    if m := _DATE_NUM.search(s):
        candidates.append((m[3], m[2], m[1]))
    for y, mo, d in candidates:
        try:
            parsed = date(int(y), int(mo), int(d))
        except ValueError:
            continue
        if 1900 <= parsed.year <= date.today().year + 1:
            return parsed.isoformat()
    return None


_YEAR_IN_CITATION = re.compile(r"\b(19\d\d|20\d\d)\b")


def valid_year(value) -> int | None:
    y = _int(value)
    return y if y is not None and 1900 <= y <= date.today().year + 1 else None


# Judge names: words that are titles or offices, not names
_NOT_A_NAME = frozenset("""chairman member actg acting chief justice judge cj j retd rtd mr hon
ble the two na n a and others presiding senior puisne""".split())
_BENCH_SPLIT = re.compile(r"\s+(?:and|&)\s+|;")


_JUDGE_TITLES = re.compile(
    r"\b(justice|\(retd\.?\)|\(rtd\.?\)|retd\.?|chairman|member|mr\.?|mrs\.?|ms\.?|dr\.?|"
    r"syed|hon'?ble|actg\.?|acting)\b", re.IGNORECASE)


def judge_id(name: str) -> str:
    """Canonical judge node ID: titles dropped, letters only, lower case."""
    bare = _JUDGE_TITLES.sub(" ", name)
    bare = re.sub(r"[^a-z ]", " ", bare.lower())
    return "JUDGE:" + "-".join(bare.split())


def _name_words(name: str) -> list[str]:
    return [w for w in judge_id(name).removeprefix("JUDGE:").split("-")
            if w and w not in _NOT_A_NAME]


def clean_bench(names: list) -> tuple[list[str], int]:
    """Judge names with titles, fragments and OCR noise removed ("C. J.",
    "Actg.", "lJ .", "Chairman and Asim Akram" -> "Asim Akram"). Returns the
    names kept and how many entries were dropped."""
    kept: list[str] = []
    seen: set[str] = set()
    dropped = 0
    for raw in names:
        if not isinstance(raw, str):
            dropped += 1
            continue
        for part in _BENCH_SPLIT.split(raw):
            name = " ".join(part.split()).strip(" ,.-:")
            words = _name_words(name)
            ok = (len(words) >= 2 and any(len(w) >= 3 for w in words)) or \
                 (len(words) == 1 and len(words[0]) >= 7)
            if not ok:
                dropped += 1
                continue
            key = "-".join(words)
            if key not in seen:
                seen.add(key)
                kept.append(name)
    return kept, dropped


# "JUSTICE (RETD.) ROOH-UL-AMIN KHAN, CHAIRMAN. ---" or "CH. HASAN NAWAZ (MEMBER) .--"
_AUTHOR_LINE = re.compile(
    r"^\s*(?P<name>(?:(?:mr\.?\s+)?justice\s*(?:\(r(?:etd|td)\.?\)\s*)?)?"
    r"[a-z][a-z.'\- ]{2,60}?)\s*(?:,\s*|\(\s*)"
    r"(?:acting\s+)?(?:chairman|member(?:\s*\([a-z]+\))?|j\.|c\.\s*j\.)\s*\)?\s*[.:]?\s*[-‐-―]+",
    re.IGNORECASE)


def author_from_text(text: str) -> str | None:
    """The judge who wrote the judgment, from its opening line."""
    m = _AUTHOR_LINE.match(text[:200])
    if not m:
        return None
    name = " ".join(m["name"].split()).strip(" ,.")
    name = re.sub(r"^(?:mr\.?\s+)?justice\s*(?:\(r(?:etd|td)\.?\)\s*)?", "", name,
                  flags=re.IGNORECASE)
    if name.isupper():
        name = name.title()
    return name if _name_words(name) else None


_PROCEEDING = (r"(?:appeals?|petitions?|applications?|revisions?|leave(?: to appeal)?|suits?|"
               r"writs?|reference|complaint)")
_VERDICT = (r"(?:partly allowed|partially allowed|allowed|accepted|dismissed|disposed of|refused|"
            r"declined|granted|remanded|withdrawn|fails?|succeeds?|set aside)")
_VERB = r"(?:partly allow|allow|accept|dismiss|dispose of|refuse|decline|grant|remand)"
_DECISION = re.compile(
    rf"\b{_PROCEEDING}\b[^.;]{{0,80}}?\b{_VERDICT}\b|\b{_VERB}\b[^.;]{{0,40}}?\b{_PROCEEDING}\b",
    re.IGNORECASE)
_LAST_SENTENCES = re.compile(r"(?<=[.;])\s+")
_PAST = {"partly allow": "partly allowed", "allow": "allowed", "accept": "accepted",
         "dismiss": "dismissed", "dispose of": "disposed of", "refuse": "refused",
         "decline": "declined", "grant": "granted", "remand": "remanded"}
_VERB_FORM = re.compile(rf"\b{_VERB}\b", re.IGNORECASE)


def outcome_from_ruling(text: str) -> str:
    """The outcome stated in the last sentences of a judgment, read only from an
    explicit disposal of the proceeding ("the appeal is dismissed", "we accept
    this appeal"). 'unknown' when there is none."""
    tail = " ".join(_LAST_SENTENCES.split(text[-1500:])[-4:])
    for phrase in reversed(_DECISION.findall(tail)):
        # "we accept this appeal" -> "accepted"
        phrase = _VERB_FORM.sub(lambda m: _PAST[m[0].lower()], phrase)
        label = normalize_outcome(phrase)
        if label != "unknown":
            return label
    return "unknown"


def keyword_list(value) -> list[str]:
    seen: set[str] = set()
    out = []
    for k in _str(value).split(","):
        k = k.strip(" .;")
        if k and k.lower() not in seen:
            seen.add(k.lower())
            out.append(k)
    return out


def _precedents(items: list, src: str, report: IngestReport, what: str) -> list[Precedent]:
    out = []
    for p in items:
        if not isinstance(p, dict):
            report.fix(src, f"{what}: entries that are not objects, skipped")
            continue
        citation = _str(p.get("citation"))
        site_id = _int(p.get("site_id"))
        if site_id is not None and site_id <= 0:
            site_id = None
        if not citation and site_id is None:
            report.fix(src, f"{what}: entries with neither citation nor site ID, skipped")
            continue
        out.append(Precedent(citation, citation_key(citation) if citation else "", site_id))
    return out


def _law_refs(items: list, text: str, src: str, report: IngestReport
              ) -> tuple[list[LawRef], str]:
    refs = []
    for x in items:
        if isinstance(x, dict):
            refs.append(resolve(_str(x.get("provision")), _str(x.get("act"))))
        else:
            report.fix(src, "laws_json: entries that are not objects, skipped")
    if refs:
        return refs, "laws_json"
    found = [LawRef(raw=u, act_id=u.split(":")[0], unit_ids=[u]) for u in mentions(text)]
    if found:
        report.fix(src, "law references read from the judgment text (record had none)")
        return found, "full_text"
    return [], "none"


# --------------------------------------------------------------------------- records

def normalize(row: dict, source: CaseSource, report: IngestReport) -> Judgment | None:
    """One clean judgment from a source row, or None (with the reason counted)."""
    src = source.name
    site_id = _int(row["site_id"])
    if site_id is None or site_id <= 0:
        report.drop(src, "no site ID (catalog-only record, no judgment page)")
        return None
    text, had_html = clean_text(row["full_text"])
    if not text:
        report.drop(src, "no judgment text")
        return None
    if len(text) < MIN_TEXT_CHARS:
        report.drop(src, f"judgment text under {MIN_TEXT_CHARS} characters (portal stub)")
        return None
    report.fix(src, "HTML tags removed from judgment text", had_html)
    citation = _str(row["citation"])
    if not citation:
        report.drop(src, "no citation")
        return None

    fields = {}
    for name in ("bench_members", "questions_json", "laws_json", "precedents_json",
                 "cited_by_json"):
        fields[name], ok = json_list(row[name])
        if not ok:
            report.fix(src, f"{name}: not a JSON list, read as empty")

    bench, n_dropped = clean_bench(fields["bench_members"])
    report.fix(src, "bench entries dropped (titles, fragments, OCR noise)", n_dropped)
    authored_by = _str(row["authored_by"]) or None
    if authored_by and not _name_words(authored_by):
        authored_by = None
    if authored_by is None:
        authored_by = author_from_text(text)
        report.fix(src, "author read from the opening line", authored_by is not None)
    if not bench and authored_by:
        bench = [authored_by]
        report.fix(src, "bench taken from the author (record had none)")

    year = valid_year(row["year"])
    if year is None and (m := _YEAR_IN_CITATION.search(citation)):
        year = int(m[1])
        report.fix(src, "year taken from the citation")
    decision_date = parse_date(row["decision_date"])
    if decision_date is None and (m := _DECIDED_ON.search(_str(row["appeal_number"]))):
        decision_date = parse_date(m[1])
        report.fix(src, "decision date read from the appeal number", decision_date is not None)

    laws, law_source = _law_refs(fields["laws_json"], text, src, report)
    questions = [q for q in (_str(x) for x in fields["questions_json"]) if q]
    petitioner, respondent = _str(row["petitioner"]), _str(row["respondent"])
    title = _str(row["title"]) or (f"{petitioner} v. {respondent}" if petitioner else citation)
    summary, _ = clean_text(row["summary"])

    j = Judgment(
        site_id=site_id,
        citations=[citation],
        title=title,
        petitioner=petitioner,
        respondent=respondent,
        year=year,
        decision_date=decision_date,
        appeal_number=_str(row["appeal_number"]) or None,
        bench=bench,
        outcome=normalize_outcome(row["outcome"]),
        summary=summary,
        questions=questions,
        keywords=keyword_list(row["keywords"]),
        law_refs=laws,
        precedents=_precedents(fields["precedents_json"], src, report, "precedents_json"),
        full_text=text,
        text_truncated=site_id in TRUNCATED_SITE_IDS or looks_truncated(text),
        source_url=_str(row["source_url"]),
        paragraphs=split_paragraphs(text),
        court=_str(row["court"]) or source.default_court,
        source=src,
        authored_by=authored_by,
        cited_by=_precedents(fields["cited_by_json"], src, report, "cited_by_json"),
        law_source=law_source,
    )
    if j.outcome == "unknown":
        from_text = "unknown" if j.text_truncated else outcome_from_ruling(text)
        if from_text != "unknown":
            j.outcome, j.outcome_source = from_text, "text"
            report.fix(src, "outcome read from the ruling (record had none or unreadable)")
        else:
            j.outcome_source = "none"
    return j


def load_cases(sources: tuple[str, ...] = SOURCE_NAMES,
               report: IngestReport | None = None) -> list[Judgment]:
    """Clean judgments from the named sources, in a fixed order."""
    unknown = set(sources) - set(SOURCE_NAMES)
    if unknown:
        raise SourceError(f"unknown sources {sorted(unknown)}; choose from {SOURCE_NAMES}")
    report = report if report is not None else IngestReport()
    judgments: list[Judgment] = []
    seen: dict[int, str] = {}
    for source in CASE_SOURCES:
        if source.name not in sources:
            continue
        extra = _headnotes() if source.name == "fst" else {}
        for row in read_rows(source):
            report.rows[source.name] += 1
            if extra:
                _fill_headnote(row, extra.get(_int(row["site_id"])), source.name, report)
            j = normalize(row, source, report)
            if j is None:
                continue
            if j.site_id in seen:
                report.drop(source.name, f"site ID already loaded from {seen[j.site_id]}")
                continue
            seen[j.site_id] = source.name
            judgments.append(j)
            report.kept[source.name] += 1
    return judgments


_EMPTY = ("", "[]", "{}", "null")


def _headnotes() -> dict[int, dict]:
    from .headnotes import load  # imported here: headnotes.py imports this module
    return load()


def _fill_headnote(row: dict, note: dict | None, source: str, report: IngestReport) -> None:
    """Fill the fields that ``fst.db`` leaves empty from the page's headnote
    (dataset/fst_headnotes.db). A value already in the row is never replaced."""
    if not note:
        return
    for name, value in note.items():
        if value and str(row.get(name) or "").strip() in _EMPTY:
            row[name] = value
            report.fix(source, f"{name} filled in from the saved page's headnote")


def referred_links(report: IngestReport | None = None) -> list[tuple[int, int]]:
    """(citing site ID, cited site ID) pairs from the referred-case link table,
    which records FST case row IDs; they are mapped to site IDs here."""
    report = report if report is not None else IngestReport()
    by_case = sources_by_name()
    fst = _open(by_case["fst"])
    fst_site = {r[0]: _int(r[1]) for r in fst.execute("SELECT id, site_id FROM cases")}
    fst.close()
    ref = _open(by_case["referred"])
    rows = ref.execute("""SELECT e.fst_case_id, e.direction, r.site_id
                          FROM referred_case_edges e
                          JOIN referred_cases r ON r.case_id = e.referred_case_id""").fetchall()
    ref.close()
    pairs = []
    for fst_case_id, direction, ref_site in rows:
        fst_id, ref_id = fst_site.get(_int(fst_case_id)), _int(ref_site)
        if not fst_id or not ref_id:
            report.links["rows naming an FST case without a site ID"] += 1
            continue
        if direction in ("cited_by_fst", "both"):
            pairs.append((fst_id, ref_id))
        if direction in ("cites_fst", "both"):
            pairs.append((ref_id, fst_id))
        if direction not in ("cited_by_fst", "cites_fst", "both"):
            report.links[f"rows with unknown direction {direction!r}"] += 1
    report.links["citation pairs read"] = len(pairs)
    return pairs


def sources_by_name() -> dict[str, CaseSource]:
    return {s.name: s for s in CASE_SOURCES}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sources", default=",".join(SOURCE_NAMES),
                        help=f"comma-separated subset of {','.join(SOURCE_NAMES)}")
    args = parser.parse_args()
    report = IngestReport()
    judgments = load_cases(tuple(args.sources.split(",")), report)
    print(f"{len(judgments)} judgments")
    print(report.markdown())


if __name__ == "__main__":
    main()
