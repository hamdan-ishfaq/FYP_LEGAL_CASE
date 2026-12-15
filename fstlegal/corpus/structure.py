"""Judgment structure (Objective 2, D-013): sections, each side's arguments, and how the
court treated the cases it cites. Rule-based, from the wording of the judgments.

    sections    facts / arguments / reasons / decision, by the first argument sentence, the
                first reasoning cue after it ("we have heard", "we have considered" ...) and
                the operative order already found by the corpus build
    arguments   sentences in which counsel or a party contends, argues, submits ... with the
                side (appellant or department) and follow-on sentences ("He further ...")
    points      sentences in which the court states the point(s) for determination
    principles  sentences in which the court states a settled principle or its own view
    treatments  for every citation edge, the sentence that cites the case: relied on or
                followed by the court, distinguished, not followed, cited by one side's counsel,
                or only referred to

Older judgments are less formulaic, so coverage is partial; `report()` counts it.
Run: ``python -m fstlegal.corpus.structure`` (writes data/build/structure.db).
"""

from __future__ import annotations

import re
import sqlite3
from collections import Counter
from pathlib import Path

from ..retrieval.store import Corpus

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "data" / "build" / "structure.db"

_SENT = re.compile(r"(?<=[.?!])[\"')\]]*\s+(?=[A-Z(\"'0-9])")
_VERB = re.compile(r"\b(contend(?:s|ed)?|argu(?:es|ed)|submit(?:s|ted)|urg(?:es|ed)|"
                   r"aver(?:s|red)|plead(?:s|ed)|maintain(?:s|ed)|assert(?:s|ed)|"
                   r"took the (?:plea|stance)|vehemently|highlighted|pointed out|"
                   r"reli(?:ed|es) (?:up)?on|placed reliance|referred to)\b", re.I)
_APPELLANT = re.compile(r"\b(appellants?|petitioners?|applicants?|plaintiffs?|"
                        r"the civil servant)\b", re.I)
_DEPARTMENT = re.compile(r"\b(respondents?|department(?:al representative)?|D\.\s?R\.?|"
                         r"D\.?A\.?G\.?|A\.?A\.?G\.?|(?:deputy|assistant|additional) "
                         r"attorney[- ]general|advocate[- ]general|government|"
                         r"official respondents)\b", re.I)
_SPEAKER = re.compile(r"\b(counsel|representative|D\.\s?R\b|D\.?A\.?G|A\.?A\.?G|appellants?|"
                      r"petitioners?|respondents?|it (?:was|is|has been))\b", re.I)
_FOLLOW_ON = re.compile(r"^(?:.{0,60}\b)?(he|she|they|learned counsel|it was)\b", re.I)
_REASONS = re.compile(r"\b(we have (?:heard|considered|gone through|perused|examined)|"
                      r"(?:after|having) (?:hearing|heard|considered|perused)|"
                      r"arguments? (?:heard|have been heard)|record perused|"
                      r"we are of the (?:view|opinion|considered))", re.I)

_POINT = re.compile(
    r"\b(?:points? (?:for|of) (?:determination|consideration)|"
    r"(?:short|sole|only|main|crucial|moot|pivotal) (?:question|point|controversy|issue)\b|"
    r"(?:question|point|issue)s? (?:which |that )?(?:requir\w+|arises?|arisen|falls? for|before us|"
    r"involved|to be (?:decided|determined|resolved)|"
    r"for (?:our )?(?:determination|decision|consideration)))", re.I)
_PRINCIPLE = re.compile(
    r"\b(?:it is (?:a |now )?(?:by now )?(?:well[- ]?settled|settled|established|trite)\b|"
    r"(?:well[- ]settled|settled) (?:law|principle|proposition)|"
    r"we are of the (?:considered )?(?:view|opinion) that|"
    r"the law is (?:by now )?(?:well[- ])?settled|it has been held (?:that|by))", re.I)


def statements(sents: list[str], pattern: re.Pattern, limit: int = 3) -> list[str]:
    """Up to ``limit`` sentences in which the court itself (not a party) uses the cue."""
    def argued(s: str) -> bool:  # counsel or a party speaking, whichever side
        verb = _VERB.search(s)
        return bool(verb and _SPEAKER.search(s[:verb.start()]))

    return [s[:600] for s in sents if pattern.search(s) and not argued(s)][:limit]


TREATMENTS = {  # checked in this order; the court's own words, not counsel's
    "not_followed": re.compile(r"\b(overruled|per incuriam|not good law|not followed|"
                               r"cannot be followed|no longer good law)\b", re.I),
    "distinguished": re.compile(r"\b(distinguish\w*|not applicable|not attracted|"
                                r"facts (?:of|in) .{0,40}(?:are |were )?(?:different|"
                                r"distinct)|of no help|no help to)\b", re.I),
    "followed": re.compile(r"\b(followed|as held in|held in the case|in line with|"
                           r"guided by|squarely (?:applies|applicable|covers)|"
                           r"reliance (?:is|was|can be) placed|we (?:rely|are fortified)|"
                           r"(?:is|are) (?:fully )?applicable|ratio of|law laid down)\b", re.I),
}


# full stops that do not end a sentence: initials and abbreviations ("C.S.", "D.R.", "No.")
_ABBREV = re.compile(r"\b([A-Z]|No|Nos|Mr|Mrs|Ms|Dr|[Vv]s|Arts?|Secs?|Govt|Ltd|Co|Messrs|"
                     r"Hon|Sr|Jr|viz|i\.e|e\.g|etc)\.")
_DOT = "\u2024"  # one dot leader, put back after splitting


def sentences(text: str) -> list[str]:
    text = _ABBREV.sub(lambda m: m.group(1) + _DOT, " ".join(text.split()))
    return [s.strip().replace(_DOT, ".") for s in _SENT.split(text) if s.strip()]


def side_of(sentence: str) -> str | None:
    """Whose argument a sentence reports, from the party named before the verb."""
    verb = _VERB.search(sentence)
    if not verb or not _SPEAKER.search(sentence[:verb.start()] or sentence):
        return None
    head = sentence[:verb.start()]
    a = [m.start() for m in _APPELLANT.finditer(head)]
    d = [m.start() for m in _DEPARTMENT.finditer(head)]
    if a or d:  # the party named closest before the verb speaks
        return "appellant" if max(a, default=-1) > max(d, default=-1) else "department"
    return None


def arguments(sents: list[str]) -> list[tuple[int, str, str]]:
    """(sentence index, side, text) for argument sentences and their follow-ons."""
    out, last = [], None
    for i, s in enumerate(sents):
        side = side_of(s)
        if side is None and last is not None and _FOLLOW_ON.match(s) and _VERB.search(s):
            side = last[1]
        if side:
            out.append((i, side, s))
            last = (i, side)
        elif last and i - last[0] > 2:
            last = None
    return out


def sections(text: str, order: str) -> dict[str, str]:
    """Facts, arguments and reasons before the operative order; empty when not found."""
    body = text
    if order:
        cut = text.find(order[:60])
        body = text[:cut] if cut > 0 else text
    sents = sentences(body)
    args = arguments(sents)
    first_arg = args[0][0] if args else None
    reason_at = None
    for i in range((args[-1][0] + 1) if args else 0, len(sents)):
        if _REASONS.search(sents[i]):
            reason_at = i
            break
    if reason_at is None and not args:
        return {"facts": "", "arguments": "", "reasons": "", "decision": order or ""}
    end_args = reason_at if reason_at is not None else len(sents)
    facts_end = first_arg if first_arg is not None else reason_at
    return {"facts": " ".join(sents[:facts_end]),
            "arguments": " ".join(sents[first_arg:end_args]) if first_arg is not None else "",
            "reasons": " ".join(sents[reason_at:]) if reason_at is not None else "",
            "decision": order or ""}


def _citation_pattern(citation: str) -> re.Pattern | None:
    """The citation's tokens with any punctuation or spacing between them."""
    tokens = re.findall(r"[A-Za-z]+|\d+", citation)
    if len(tokens) < 3:
        return None
    return re.compile(r"[\W_]*".join(re.escape(t) for t in tokens), re.I)


def treatment(sentence: str) -> tuple[str, str]:
    """(treatment, by): who cites the case and how."""
    side = side_of(sentence)
    if side:
        return f"cited_by_{side}", side
    for name, pattern in TREATMENTS.items():
        if pattern.search(sentence):
            return name, "court"
    return "referred", "court"


def treatments(text: str, cited: list[tuple[str, str]]) -> list[dict]:
    """For each (case id, citation) a judgment cites, how the citing sentence treats it.
    A sentence that only says 'relied upon' is the court's only if no party speaks in it."""
    sents = sentences(text)
    spoken = {i: side for i, side, _ in arguments(sents)}  # sentences that report an argument
    out = []
    for dst, citation in cited:
        pat = _citation_pattern(citation)
        if not pat:
            continue
        for i, s in enumerate(sents):
            if pat.search(s):
                context = s if len(s) > 80 or i == 0 else f"{sents[i - 1]} {s}"
                if i in spoken:
                    name, by = f"cited_by_{spoken[i]}", spoken[i]
                else:
                    name, by = treatment(context)
                out.append({"dst": dst, "citation": citation, "treatment": name, "by": by,
                            "context": context[:600]})
                break
    return out


_SCHEMA = """
DROP TABLE IF EXISTS sections; DROP TABLE IF EXISTS arguments; DROP TABLE IF EXISTS treatments;
DROP TABLE IF EXISTS statements;
CREATE TABLE statements (judgment_id TEXT, kind TEXT, text TEXT);
CREATE INDEX statements_j ON statements(judgment_id);
CREATE TABLE sections (judgment_id TEXT PRIMARY KEY, facts TEXT, arguments TEXT, reasons TEXT,
                       decision TEXT);
CREATE TABLE arguments (judgment_id TEXT, ord INTEGER, side TEXT, text TEXT);
CREATE INDEX arguments_j ON arguments(judgment_id);
CREATE TABLE treatments (src TEXT, dst TEXT, citation TEXT, treatment TEXT, by TEXT,
                         context TEXT);
CREATE INDEX treatments_dst ON treatments(dst);
CREATE INDEX treatments_src ON treatments(src);
"""


def build(corpus: Corpus | None = None, path: Path = DEFAULT_PATH,
          collections: tuple[str, ...] = ("fst", "referred", "sc")) -> Counter:
    corpus = corpus or Corpus()
    cites: dict[str, list[tuple[str, str]]] = {}
    for src, dst, detail in corpus.con.execute(
            "SELECT src, dst, detail FROM edges WHERE rel = 'CITES'"):
        if detail:
            cites.setdefault(src, []).append((dst, detail))
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.executescript(_SCHEMA)
    counts: Counter = Counter()
    for collection in collections:
        for jid in corpus.judgment_ids(collection):
            j = corpus.judgment(jid)
            text = j["full_text"] or ""
            if not text:
                continue
            counts[f"{collection}:judgments"] += 1
            sec = sections(text, j["operative_order"] or "")
            con.execute("INSERT INTO sections VALUES (?, ?, ?, ?, ?)",
                        (jid, sec["facts"], sec["arguments"], sec["reasons"], sec["decision"]))
            counts[f"{collection}:with_reasons"] += bool(sec["reasons"])
            sents = sentences(text)
            for kind, pattern in (("point", _POINT), ("principle", _PRINCIPLE)):
                found = statements(sents, pattern)
                counts[f"{collection}:with_{kind}"] += bool(found)
                con.executemany("INSERT INTO statements VALUES (?, ?, ?)",
                                [(jid, kind, s) for s in found])
            args = arguments(sents)
            counts[f"{collection}:with_arguments"] += bool(args)
            con.executemany("INSERT INTO arguments VALUES (?, ?, ?, ?)",
                            [(jid, n, side, s) for n, (_, side, s) in enumerate(args)])
            found = treatments(text, cites.get(jid, []))
            counts[f"{collection}:citations"] += len(cites.get(jid, []))
            counts[f"{collection}:citations_located"] += len(found)
            for t in found:
                counts[f"{collection}:{t['treatment']}"] += 1
            con.executemany("INSERT INTO treatments VALUES (?, ?, ?, ?, ?, ?)",
                            [(jid, t["dst"], t["citation"], t["treatment"], t["by"],
                              t["context"]) for t in found])
        con.commit()
    con.close()
    return counts


def load(path: Path = DEFAULT_PATH):
    """Read-only access for the app and the pipelines; None if not built yet."""
    if not path.exists():
        return None
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


def main() -> None:
    counts = build()
    for key in sorted(counts):
        print(f"{key:32s} {counts[key]:>8,}")


if __name__ == "__main__":
    main()
