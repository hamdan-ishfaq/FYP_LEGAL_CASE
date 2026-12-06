"""Headnotes of FST judgments, read from the saved case pages.

pakistancaselaw.com prints a headnote above judgments from about 2000 onward:
a summary, the legal questions decided, the laws applied and subject tags. The
referred and Supreme Court databases carry these fields, but ``fst.db`` has them
only for the 28 judgments entered by hand, although the pages saved in
``dataset/snapshots/`` hold them for about 975. This module reads them into a
separate file, ``dataset/fst_headnotes.db``, so ``fst.db`` itself is never
changed. Ingestion (``cases.load_cases``) fills only the fields that are empty
in ``fst.db``, so what is already there, including the hand-entered records, wins.

The site is not trusted: text that reads like instructions to a model, or that
carries markup or links, is set aside rather than stored, and each page's hash
is kept so a stored headnote can be traced to the exact file it came from.

Run: ``python -m fstlegal.corpus.headnotes``
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import sqlite3
from collections import Counter
from pathlib import Path

from .cases import DATASET

SNAPSHOTS = DATASET / "snapshots"
HEADNOTES_DB = DATASET / "fst_headnotes.db"

FIELDS = ("summary", "questions_json", "laws_json", "keywords", "bench_members",
          "appeal_number", "decision_date", "authored_by", "precedents_json")

_SCHEMA = """
CREATE TABLE headnotes (
    site_id INTEGER PRIMARY KEY,
    summary TEXT, questions_json TEXT, laws_json TEXT, keywords TEXT,
    bench_members TEXT, appeal_number TEXT, decision_date TEXT, authored_by TEXT,
    precedents_json TEXT,
    snapshot TEXT NOT NULL,
    snapshot_sha256 TEXT NOT NULL
);
CREATE TABLE rejected (
    site_id INTEGER, field TEXT, reason TEXT, text TEXT
);
"""

# Wording aimed at a language model rather than a reader of a judgment, plus markup
# and links, which a headnote never needs.
_SUSPECT = re.compile(
    r"ignore (?:all |any )?(?:the )?(?:previous|prior|above)|disregard (?:the |all )?"
    r"(?:previous|prior|above)|system prompt|you are (?:an? )?(?:ai|assistant|language model"
    r"|chatgpt|claude)|as an ai\b|\bassistant\s*:|\buser\s*:|\bsystem\s*:|"
    r"<\s*/?\s*(?:script|iframe|img|a|style)\b|javascript:|https?://|www\.|"
    r"\b(?:prompt injection|jailbreak|new instructions|instead,? (?:you|reply|respond|output))",
    re.I)


def _parser():
    """``parse_page`` from the dataset's own parser, which also produced the
    headnote fields of the referred and Supreme Court databases."""
    path = DATASET / "parse_case_html.py"
    spec = importlib.util.spec_from_file_location("parse_case_html", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.parse_page


def suspect(text: str) -> str | None:
    m = _SUSPECT.search(text or "")
    return m.group(0) if m else None


def screen(page: dict) -> tuple[dict, list[tuple[str, str, str]]]:
    """Headnote fields of one parsed page, with any text that looks injected or
    carries markup removed. Returns (fields, [(field, reason, text) ...])."""
    rejected: list[tuple[str, str, str]] = []

    def clean_list(name: str, items: list[str]) -> list[str]:
        kept = []
        for x in items:
            hit = suspect(x)
            if hit:
                rejected.append((name, f"suspect text: {hit!r}", x))
            else:
                kept.append(x)
        return kept

    summary = page.get("summary") or ""
    if suspect(summary):
        rejected.append(("summary", f"suspect text: {suspect(summary)!r}", summary))
        summary = ""
    questions = clean_list("questions_json", page.get("questions") or [])
    keywords = clean_list("keywords", page.get("keywords") or [])
    bench = clean_list("bench_members", page.get("bench_members") or [])
    laws = []
    for law in page.get("laws") or []:
        text = f"{law.get('provision', '')}, {law.get('act', '')}"
        hit = suspect(text)
        if hit:
            rejected.append(("laws_json", f"suspect text: {hit!r}", text))
        else:
            laws.append({"provision": law.get("provision", ""), "act": law.get("act", "")})
    precedents = [p for p in page.get("precedents") or []
                  if not suspect(p.get("citation", ""))]
    singles = {}
    for name in ("appeal_number", "decision_date", "authored_by"):
        value = page.get(name) or ""
        if suspect(value):
            rejected.append((name, f"suspect text: {suspect(value)!r}", value))
            value = ""
        singles[name] = value or None

    def js(x: list) -> str | None:
        return json.dumps(x, ensure_ascii=False) if x else None

    fields = {"summary": summary or None, "questions_json": js(questions),
              "laws_json": js(laws), "keywords": ", ".join(keywords) or None,
              "bench_members": js(bench), "precedents_json": js(precedents), **singles}
    return fields, rejected


def build(snapshots: Path = SNAPSHOTS, out: Path = HEADNOTES_DB) -> Counter:
    """Read every saved page into ``out`` (rebuilt from scratch)."""
    parse_page = _parser()
    tmp = out.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    con.executescript(_SCHEMA)
    counts: Counter = Counter()
    for path in sorted(snapshots.glob("*.html")):
        raw = path.read_bytes()
        page = parse_page(raw.decode("utf-8", errors="replace"))
        counts["pages"] += 1
        if not page:
            counts["pages without a case ID"] += 1
            continue
        if str(page["site_id"]) != path.stem:
            counts["pages whose case ID differs from the file name"] += 1
            continue
        fields, rejected = screen(page)
        con.executemany("INSERT INTO rejected VALUES (?, ?, ?, ?)",
                        [(page["site_id"], f, r, t) for f, r, t in rejected])
        counts["fields set aside as suspect"] += len(rejected)
        con.execute(
            f"INSERT INTO headnotes (site_id, {', '.join(FIELDS)}, snapshot, snapshot_sha256) "
            f"VALUES (?, {', '.join('?' * len(FIELDS))}, ?, ?)",
            (page["site_id"], *(fields[f] for f in FIELDS),
             path.relative_to(DATASET).as_posix(), hashlib.sha256(raw).hexdigest()))
        for f in FIELDS:
            if fields[f]:
                counts[f] += 1
    con.commit()
    con.close()
    tmp.replace(out)
    return counts


def load(path: Path = HEADNOTES_DB) -> dict[int, dict]:
    """site ID -> headnote fields; empty when the file has not been built."""
    if not path.exists():
        return {}
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    rows = {r["site_id"]: {f: r[f] for f in FIELDS}
            for r in con.execute("SELECT * FROM headnotes")}
    con.close()
    return rows


def main() -> None:
    counts = build()
    print(f"{HEADNOTES_DB}:")
    for key, n in counts.items():
        print(f"  {key}: {n}")


if __name__ == "__main__":
    main()
