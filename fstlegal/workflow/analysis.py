"""The case analysis document: from the judge's remarks at a hearing to a cited brief.

The remarks the lawyer typed after the hearing become the research question (numbered
points become separate parts, which the router answers one by one). The case papers go
in as data. The document keeps the remarks word for word, then the brief, then every
source it cites, so each point can be checked.
"""

from __future__ import annotations

from datetime import date

from ..pipeline.baseline import render
from ..pipeline.router import Router
from .store import CaseStore


def question_from_remarks(remarks: str) -> str:
    """The research question is the remarks themselves: the brief's fixed sections already
    ask for the law, similar cases, both sides' arguments and a checklist."""
    remarks = remarks.strip()
    if not remarks:
        raise ValueError("enter the judge's remarks for this hearing first")
    return remarks


def build_document(case: dict, hearing: dict, next_hearing: dict | None, routed) -> str:
    head = [
        f"# Case analysis: {case['title']}",
        "",
        f"- **Case number:** {case['number'] or 'not recorded'}",
        f"- **Court:** {case['court']}",
        f"- **Hearing:** {hearing['date']}",
        f"- **Next hearing:** {next_hearing['date'] if next_hearing else 'not yet fixed'}",
        f"- **Prepared:** {date.today().isoformat()} (route: {routed.route}"
        f"{', ' + str(len(routed.parts)) + ' parts' if routed.parts else ''})",
        "",
        "## Remarks of the bench (as entered)",
        "",
        *[f"> {line}" for line in hearing["remarks"].strip().splitlines()],
        "",
    ]
    if routed.brief is None:
        return "\n".join(head + ["_No analysis could be produced._", routed.note])
    body = render(routed.brief).removeprefix(f"# {routed.brief.question}\n")  # the remarks
    # are already quoted above
    sources = ["## Sources cited", ""] + [
        f"- [{label}] {s.citation}" for label, s in sorted(routed.brief.sources.items())]
    note = [f"_Note: {routed.note}_", ""] if routed.note else []
    footer = ["", "_Prepared from the cited sources only; a research aid, not legal advice._"]
    return "\n".join(head + note + [body.strip(), ""] + sources + footer)


def generate(store: CaseStore, router: Router, case_id: int, hearing_id: int) -> tuple[int, str]:
    """Research the remarks of one hearing and save the analysis document.
    Returns the document id and its Markdown."""
    case, hearing = store.case(case_id), store.hearing(hearing_id)
    if case is None or hearing is None or hearing["case_id"] != case_id:
        raise ValueError("no such hearing for this case")
    question = question_from_remarks(hearing["remarks"])
    routed = router.run(question, case["papers"])
    markdown = build_document(case, hearing, store.next_hearing(case_id, hearing["date"]), routed)
    return store.save_document(case_id, hearing_id, routed.route, markdown), markdown
