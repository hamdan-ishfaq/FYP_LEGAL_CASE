"""Query routing: send each question to the pipeline that suits it (D-010).

    single question         -> baseline: retrieve, then one model call
    several questions       -> split: each part retrieved and answered as its own job on the
                               queue (any trusted laptop can take it), then one call relates
                               the answers into a single brief
    very long case papers   -> RLM, only when ``use_rlm`` is set; it does not yet beat the
                               baseline (docs/reports/rlm_vs_baseline.md), so it is off by default

The routing rules are plain checks on the text, in the spirit of Adaptive-RAG (Jeong et al.,
NAACL 2024), which routes by query complexity; no classifier is trained.

Each part's answer cites only the sources retrieved for that part. The parts' sources are
merged and relabelled, so the final brief is checked against every source a part was given.
"""

from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import dataclass, field

from ..cluster.queue import JobQueue
from ..llm.client import ChatClient
from ..retrieval.hybrid import Retriever
from ..retrieval.store import Corpus
from .baseline import (
    BRIEF_SCHEMA,
    PAPER_CHARS,
    SECTIONS,
    Brief,
    Source,
    answer,
    build_messages,
    check_citations,
    gather_sources,
)

LONG_PAPERS = 3 * PAPER_CHARS  # beyond this the baseline sees under a third of the papers
MAX_PARTS = 4
SYNTHESIS_TOKENS = 3500  # the joined brief is longer than one part's; 2,048 cut it off

# "1. ...", "(2) ...", "(b) ...", "ii) ..." at the start of a line or after a full stop
_ENUM = re.compile(r"(?:^|\n|(?<=[.?;:])\s)\s*(?:\(?\d{1,2}[.)]|\([a-hA-H]\)|[a-hA-H]\)|"
                   r"\(?(?:i{1,3}|iv|v)\))\s+")

SYNTHESIS = """You are a research assistant to a lawyer appearing before the Federal Service \
Tribunal of Pakistan. The lawyer asked a question with several parts. Each part was researched \
separately; its findings are below, each with the source labels it rests on.

Write one brief that answers the whole question: bring the parts together, say how they bear \
on each other, and keep every claim tied to the labels of the findings it uses. Use ONLY the \
labels shown. Do not add facts, cases or provisions that are not in the findings. Keep it \
tight: at most five claims per section, one or two sentences each.

Answer EVERY part. Start each claim with the part it answers, as "Point 1:", "Point 2:" (or \
"Points 1 and 2:" when it relates them). Each part needs at least one claim in relevant_law \
and one in our_arguments.

Sections: relevant_law, similar_cases, law_changes (only if a finding reports a change in the \
law; otherwise empty), opposing_arguments, our_arguments, checklist."""


def split_question(question: str) -> list[str]:
    """The separate questions in ``question``: numbered or lettered items, or else
    sentences ending in a question mark. One part means it is a single question."""
    items = [p.strip(" \n;") for p in _ENUM.split(question) if p and p.strip(" \n;")]
    if len(items) >= 2:
        # text before the first number is usually a lead-in ("Please advise on:")
        if not _ENUM.match(question) and not items[0].endswith("?"):
            items = items[1:]
        if len(items) >= 2:
            return items[:MAX_PARTS]
    asked = [s.strip() for s in re.findall(r"[^?]+\?", question) if len(s.strip()) > 15]
    return asked[:MAX_PARTS] if len(asked) >= 2 else [question.strip()]


def choose_route(question: str, case_papers: str = "", use_rlm: bool = False) -> str:
    if use_rlm and len(case_papers) > LONG_PAPERS:
        return "rlm"
    return "split" if len(split_question(question)) > 1 else "single"


@dataclass
class Routed:
    route: str
    brief: Brief | None
    parts: list[str] = field(default_factory=list)
    part_briefs: list[Brief] = field(default_factory=list)
    workers: list[str] = field(default_factory=list)  # who ran each part's job
    seconds: float = 0.0
    tokens: int = 0
    note: str = ""


def merge_sources(per_part: list[list[Source]]) -> tuple[list[Source], list[dict[str, str]]]:
    """One list of sources with fresh labels (S1.., C1..), the same source kept once, and for
    each part a map from its old labels to the new ones."""
    merged: list[Source] = []
    by_ref: dict[str, str] = {}
    maps: list[dict[str, str]] = []
    counts = {"S": 0, "C": 0}
    for sources in per_part:
        m = {}
        for s in sources:
            if s.ref_id not in by_ref:
                kind = s.label[0]
                counts[kind] += 1
                label = f"{kind}{counts[kind]}"
                merged.append(Source(label, s.ref_id, s.citation, s.text, s.law_since))
                by_ref[s.ref_id] = label
            m[s.label] = by_ref[s.ref_id]
        maps.append(m)
    return merged, maps


def _findings(parts: list[str], briefs: list[Brief], maps: list[dict[str, str]],
              merged: list[Source]) -> str:
    cite = {s.label: s.citation for s in merged}
    out = []
    for n, (q, b, m) in enumerate(zip(parts, briefs, maps, strict=True), 1):
        out.append(f"PART {n}: {q}")
        for name in SECTIONS:
            for c in b.sections[name]:
                labels = [m[x] for x in c["sources"] if x in m]
                refs = ", ".join(f"[{x}] {cite[x]}" for x in labels)
                out.append(f"- ({name}) {c['text']}  <- {refs}")
        out.append("")
    return "\n".join(out)


class Router:
    """Routes questions and runs the split parts as jobs on ``queue``. Workers (local, or
    remote laptops through the hub) must be serving the queue."""

    def __init__(self, corpus: Corpus, retriever: Retriever, llm: ChatClient, queue: JobQueue,
                 rlm=None, part_timeout: float = 900):
        self.corpus, self.retriever, self.llm, self.queue = corpus, retriever, llm, queue
        self.rlm = rlm
        self.part_timeout = part_timeout

    def run(self, question: str, case_papers: str = "", exclude: set[str] | None = None,
            route: str | None = None) -> Routed:
        start = time.perf_counter()
        route = route or choose_route(question, case_papers, self.rlm is not None)
        if route == "rlm":
            from ..rlm.structured import StructuredRLM
            if isinstance(self.rlm, StructuredRLM):  # D-012: reads the whole file in parts
                r = self.rlm.run(question, case_papers, exclude=exclude)
                note = (f"Read the case papers in {r.parts} parts; issues found: "
                        + "; ".join(r.issues) if r.parts else "")
                out = Routed("rlm", r.brief, workers=r.workers, tokens=r.tokens,
                             note=" ".join(x for x in (note, r.reason) if x))
            else:
                r = self.rlm.run(question, {"case_file": case_papers} if case_papers else None,
                                 exclude=exclude)
                out = Routed("rlm", r.brief, tokens=r.tokens,
                             note=f"{r.status} {r.reason}".strip())
        elif route == "split":
            out = self._split(question, case_papers, exclude)
        else:
            n = len(self.llm.log)
            brief = answer(question, self.corpus, self.retriever, self.llm, case_papers, exclude)
            out = Routed("single", brief, tokens=sum(c["prompt_tokens"] + c["completion_tokens"]
                                                     for c in self.llm.log[n:]))
        out.seconds = time.perf_counter() - start
        return out

    def _split(self, question: str, case_papers: str, exclude: set[str] | None) -> Routed:
        parts = split_question(question)
        sources = [gather_sources(self.corpus, self.retriever, p, exclude=exclude,
                                  case_papers=case_papers) for p in parts]
        payloads = [{"messages": build_messages(p, s, case_papers), "json_schema": BRIEF_SCHEMA}
                    for p, s in zip(parts, sources, strict=True)]
        ids = self.queue.submit(uuid.uuid4().hex, payloads)
        results = self.queue.wait(ids, self.part_timeout)
        workers = [self.queue.worker_of(i) or "" for i in ids]
        briefs = []
        for p, s, r in zip(parts, sources, results, strict=True):
            b = check_citations(_json(r["text"]), s)
            b.question = p
            briefs.append(b)
        tokens = sum(r["prompt_tokens"] + r["completion_tokens"] for r in results)

        merged, maps = merge_sources(sources)
        messages = [{"role": "system", "content": SYNTHESIS},
                    {"role": "user", "content": f"QUESTION: {question}\n\nFINDINGS:\n"
                     + _findings(parts, briefs, maps, merged)}]
        n, note = len(self.llm.log), ""
        cap, self.llm.max_tokens = self.llm.max_tokens, SYNTHESIS_TOKENS
        try:
            raw = self.llm.complete_json(messages, BRIEF_SCHEMA)
        except json.JSONDecodeError:  # cut off before the JSON closed: keep the parts' claims
            raw, note = _relabelled(briefs, maps), "synthesis cut off; parts merged as they are"
        finally:
            self.llm.max_tokens = cap
        missing = _uncovered(raw, briefs, maps)
        if missing and not note:  # the synthesis dropped a part: put that part's claims back
            extra = _relabelled([briefs[i - 1] for i in missing], [maps[i - 1] for i in missing],
                                numbers=missing)
            for name in SECTIONS:
                raw.setdefault(name, []).extend(extra[name])
            note = "synthesis left out point(s) " + ", ".join(map(str, missing)) + \
                "; their own findings are added as they are"
        final = check_citations(raw, merged)
        tokens += sum(c["prompt_tokens"] + c["completion_tokens"] for c in self.llm.log[n:])
        final.question = question
        cited = {lbl for claims in final.sections.values() for c in claims for lbl in c["sources"]}
        final.sources = {k: v for k, v in final.sources.items() if k in cited}
        return Routed("split", final, parts, briefs, workers, tokens=tokens, note=note)


def _relabelled(briefs: list[Brief], maps: list[dict[str, str]],
                numbers: list[int] | None = None) -> dict:
    """The parts' claims with their labels moved to the merged list, each marked
    "Point N:" so the reader can tell the parts apart."""
    numbers = numbers or list(range(1, len(briefs) + 1))
    out: dict[str, list[dict]] = {name: [] for name in SECTIONS}
    for n, b, m in zip(numbers, briefs, maps, strict=True):
        for name in SECTIONS:
            out[name] += [{"text": f"Point {n}: {c['text']}",
                           "sources": [m[x] for x in c["sources"] if x in m]}
                          for c in b.sections[name]]
    return out


def _uncovered(raw: dict, briefs: list[Brief], maps: list[dict[str, str]]) -> list[int]:
    """Parts (1-based) none of whose cited sources the synthesis cites: the model left them
    out. (Asking it to mark claims "Point N" is not reliable with an 8B model.)"""
    cited = {str(lbl).strip("[] ") for name in SECTIONS for c in raw.get(name, [])
             if isinstance(c, dict) for lbl in c.get("sources", [])}
    missing = []
    for i, (b, m) in enumerate(zip(briefs, maps, strict=True), 1):
        own = {m[x] for name in SECTIONS for c in b.sections[name] for x in c["sources"] if x in m}
        if own and not own & cited:
            missing.append(i)
    return missing


def _json(text: str) -> dict:
    try:
        return json.loads(text)
    except json.JSONDecodeError:  # cut off at the window: treat as no claims
        return {}
