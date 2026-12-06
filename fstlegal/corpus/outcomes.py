"""Normalizing the free-text outcome of a judgment to a fixed label."""

from __future__ import annotations

import re

LABELS = ("allowed", "partly_allowed", "dismissed", "disposed_of", "remanded", "withdrawn",
          "leave_granted", "unknown")

# First match wins, so the more specific wordings come first. A Supreme Court
# order at the leave stage is not a decision on the appeal: "leave refused"
# ends the case (dismissed), "leave granted" only lets the appeal be heard.
_RULES: tuple[tuple[str, str], ...] = (
    (r"\b(partly|partially|partial)\b", "partly_allowed"),
    (r"\bsentence\b.*\b(reduced|altered|modified|converted)\b", "partly_allowed"),
    (r"\bremand", "remanded"),
    (r"\bwithdrawn\b", "withdrawn"),
    (r"\bleave\b.*\b(refused|declined|dismissed|rejected)\b", "dismissed"),
    (r"\bleave\b.*\bgranted\b", "leave_granted"),
    (r"\b(allowed|accepted|succeeds?|set aside|granted|acquitted)\b", "allowed"),
    (r"\b(dismissed|rejected|regretted|not maintainable|fails?|refused|declined)\b",
     "dismissed"),
    (r"\b(disposed|orders?[\s-]+accordingl|ordered accordingl|order according|infructuous|closed|"
     r"abated?)", "disposed_of"),
)


def normalize_outcome(raw: str | None) -> str:
    """Map an outcome such as 'Appeal accepted.' to a label in LABELS."""
    if not raw or not str(raw).strip():
        return "unknown"
    text = str(raw).lower()
    for pattern, label in _RULES:
        if re.search(pattern, text):
            return label
    return "unknown"
