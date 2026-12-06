"""The judgment record, and splitting judgment text into numbered paragraphs.

Records are built from the case databases by ``cases.load_cases``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .laws import LawRef

# A paragraph marker: "12. " after the end of a sentence, followed by a capital
# letter or an opening bracket.
_PARA_MARK = re.compile(r"(?:(?<=[.:;)\]])|^)\s*(\d{1,3})\.\s+(?=[A-Z(\"'])")

# Words that appear in an operative order ("the appeal is dismissed").
_DISPOSAL = re.compile(
    r"\b(allow(?:ed|ing)?|dismiss(?:ed|ing|al)?|dispos(?:ed|ing) of|accept(?:ed|ing)?|set[- ]aside|"
    r"quash(?:ed|ing)?|confirm(?:ed|ing)?|succeeds?|vacated|grant leave|"
    r"remand(?:ed|ing)|regretted|orders? accordingly|stands vacated|reinstated|"
    r"refused|declined|granted|acquitt(?:ed|al)|upheld|maintained|converted|abated)\b",
    re.IGNORECASE)

_SENTENCE_END = re.compile(r"(?<=[.:;])\s+(?=\d{1,3}\.\s|[A-Z(])")
_OPERATIVE_SENTENCES = 12  # how far back from the end the disposal is looked for

# Phrases a complete judgment ends with.
_CLOSING = re.compile(
    r"(no order as to cost|parties (?:may |shall |be )?(?:be )?informed|"
    r"announced|file be consigned|order accordingly|disposed of|\bcosts?\b|\binformed\b|"
    r"consigned|registered (?:mail|cover|post)|copies? of (?:this|the) judgment|interference)",
    re.IGNORECASE)


@dataclass
class Precedent:
    citation: str
    key: str
    site_id: int | None


@dataclass
class Paragraph:
    number: int  # 1 for the opening paragraph, which has no number in the text
    text: str


@dataclass
class Judgment:
    site_id: int
    citations: list[str]
    title: str
    petitioner: str
    respondent: str
    year: int | None
    decision_date: str | None
    appeal_number: str | None
    bench: list[str]
    outcome: str
    summary: str
    questions: list[str]
    keywords: list[str]
    law_refs: list[LawRef]
    precedents: list[Precedent]
    full_text: str
    text_truncated: bool
    source_url: str
    paragraphs: list[Paragraph] = field(default_factory=list)
    court: str = "Federal Service Tribunal"
    source: str = "fst"  # which dataset the record came from: fst, referred or sc
    authored_by: str | None = None
    # later judgments that cite this one, as listed on the source page
    cited_by: list[Precedent] = field(default_factory=list)
    # where law_refs came from: "laws_json" (enrichment), "full_text" (found in the
    # text because the record had no law list) or "none"
    law_source: str = "laws_json"
    # where outcome came from: "field", "text" (read from the ruling) or "none"
    outcome_source: str = "field"

    @property
    def id(self) -> str:
        return f"J-{self.site_id}"

    @property
    def operative_order(self) -> str:
        """The closing sentences that state the disposal, starting from the
        first sentence with disposal wording among the last few. Empty when the
        text is truncated or no disposal wording is found near the end."""
        if self.text_truncated:
            return ""
        sentences = _SENTENCE_END.split(self.full_text)[-_OPERATIVE_SENTENCES:]
        for i, s in enumerate(sentences):
            if _DISPOSAL.search(s):
                return " ".join(sentences[i:]).strip()
        return ""


def split_paragraphs(text: str) -> list[Paragraph]:
    """Split on paragraph numbers. Only a marker that continues the sequence
    (the next number, or up to two skipped) starts a new paragraph, so numbered lists
    inside a paragraph are not mistaken for paragraph breaks."""
    paras: list[Paragraph] = []
    start, current = 0, 1
    for m in _PARA_MARK.finditer(text):
        n = int(m.group(1))
        if current < n <= current + 3:
            chunk = text[start:m.start()].strip()
            if chunk:
                paras.append(Paragraph(current, chunk))
            start, current = m.start(1), n
    tail = text[start:].strip()
    if tail:
        paras.append(Paragraph(current, tail))
    return paras


def looks_truncated(text: str) -> bool:
    """True when the last part of a judgment has none of the usual closing
    phrases. A heuristic; the manual flag from the cleaning step wins."""
    end = text[-600:]
    return not (_CLOSING.search(end) or _DISPOSAL.search(end[-300:]))
