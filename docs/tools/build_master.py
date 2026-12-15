"""Assemble docs/MASTER_HANDOFF.md: the hand-written narrative plus the controlled documents.

    python docs/tools/build_master.py     # then: python docs/tools/build_docs.py

Part A is docs/tools/master_parts/A_narrative.md. Part B copies the other documents unchanged,
so the master cannot drift from them: their title, revision tables and heading numbers are
dropped or kept as plain text (headings start with a section mark, which the Word builder
leaves unnumbered).
"""

from __future__ import annotations

import re
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1]
PARTS = Path(__file__).with_name("master_parts")
APPENDICES = [
    ("B", "Software Requirements Specification", "SRS.md"),
    ("C", "Software Design Specification", "SDS.md"),
    ("D", "Test Plan", "TEST_PLAN.md"),
    ("E", "Decision log", "DECISIONS.md"),
    ("F", "Literature review", "LITERATURE_REVIEW.md"),
    ("G", "Mid-evaluation status and results", "reports/mideval_status.md"),
    ("H", "Master and standby failover", "HA.md"),
    ("I", "Demo guide", "DEMO.md"),
    ("J", "Earlier handoff note", "HANDOFF.md"),
    ("K", "Implementation plan", "IMPLEMENTATION_PLAN.md"),
]
SKIP = ("Revision History", "Application Evaluation History")


def join_items(text: str) -> str:
    """Put a list item's wrapped lines back on one line (the Word builder reads one line per
    item); code blocks are left alone."""
    out, fenced = [], False
    for line in text.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        item = re.match(r"\s*([-*]|\d+\.) ", out[-1]) if out else None
        if (not fenced and item and line.startswith("  ") and line.strip()
                and not re.match(r"\s*([-*]|\d+\.) ", line)):
            out[-1] += " " + line.strip()
        else:
            out.append(line)
    return "\n".join(out)


def embed(path: Path) -> str:
    out, skipping = [], False
    for line in join_items(path.read_text(encoding="utf-8")).splitlines():
        m = re.match(r"(#{1,4}) +(.*)", line)
        if m:
            level, title = len(m[1]), m[2].strip()
            if level == 1:
                continue
            skipping = title in SKIP
            if not skipping:
                line = f"{'#' * min(level + 1, 4)} § {title}"
        elif skipping and (line.startswith("|") or not line.strip()):
            continue
        elif line.startswith("```") is False and line.startswith("#"):
            pass
        if not skipping:
            out.append(line)
    return "\n".join(out)


def report_index() -> str:
    rows = ["| File | What it is |", "|---|---|"]
    for f in sorted((DOCS / "reports").iterdir()):
        first = ""
        if f.suffix == ".md":
            first = next((ln.lstrip("# ").strip() for ln in f.read_text(encoding="utf-8")
                          .splitlines() if ln.startswith("#")), "")
        rows.append(f"| `docs/reports/{f.name}` | {first} |")
    return "\n".join(rows)


def main() -> None:
    parts = [join_items((PARTS / "A_narrative.md").read_text(encoding="utf-8")).rstrip(), "",
             "## Appendix contents", "",
             "The controlled documents follow unchanged. Appendix L lists the report files that "
             "hold every number in this document.", ""]
    parts += [f"- Appendix {a}: {t} (`docs/{f}`)" for a, t, f in APPENDICES]
    parts += ["- Appendix L: Report index", ""]
    for letter, title, name in APPENDICES:
        parts += [f"## Appendix {letter}: {title}", "", embed(DOCS / name), ""]
    parts += ["## Appendix L: Report index", "", report_index(), ""]
    (DOCS / "MASTER_HANDOFF.md").write_text("\n".join(parts), encoding="utf-8")
    print("docs/MASTER_HANDOFF.md written")


if __name__ == "__main__":
    main()
