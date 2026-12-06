"""Normalizing law-report citations such as ``2005 SCMR 890`` or ``2026 PLC(CS) 1296``.

Judgments write the same reporter several ways (``PLC (C.S.)``, ``PLC(CS)``,
``SCM R``, ``PLD 1999 S.C.``) and in either order (``PLD 1970 SC 1``,
``1970 PLD Supreme Court 1``). ``citation_key`` gives one comparable form so a
precedent can be matched to a judgment in the corpus even without a site ID.
"""

from __future__ import annotations

import re

_REPLACEMENTS = (
    (r"\bSCM\s+R\b", "SCMR"),
    (r"\bSUPREME\s+COURT\b", "SC"),
    (r"\bS\s*C\b", "SC"),
    (r"\bKAR\b", "KARACHI"),
    (r"\b(LAH|LHR)\b", "LAHORE"),
    (r"\bPESH\b", "PESHAWAR"),
    (r"\bQUETTA\b|\bQTA\b", "QUETTA"),
    (r"\bDHAKA\b", "DACCA"),
    (r"\(\s*C\s*S\s*\)", "(CS)"),
    (r"\bTR\s*C\b", "TRC"),
    (r"\(\s*SERVICES?\s*\)", "(SERVICES)"),
)


_REPORTER_FIRST = re.compile(
    r"^(?P<reporter>[A-Z][A-Z ()&]*?) (?P<year>(?:18|19|20)\d\d) (?P<rest>.+)$")


def citation_key(citation: str) -> str:
    """Return a canonical key: upper case, no dots, single spaces, known
    reporter spellings unified."""
    s = citation.upper().replace(".", " ").replace(",", " ")
    s = re.sub(r"\s+", " ", s).strip(" ()")
    for pattern, repl in _REPLACEMENTS:
        s = re.sub(pattern, repl, s)
    s = re.sub(r"\s*\(", " (", s)
    s = re.sub(r"\s+", " ", s).strip()
    # "PLD 1970 SC 1" and "1970 PLD Supreme Court 1" are the same report
    if m := _REPORTER_FIRST.match(s):
        s = f"{m['year']} {m['reporter']} {m['rest']}"
    return s
