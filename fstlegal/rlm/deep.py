"""Deep research mode: the structured RLM with more time spent on each answer.

Latency is not the constraint for a lawyer preparing a hearing; a correct, checked brief
is. Each option below spends more model calls to that end, and can be switched on alone so
its effect is measured separately (``reports/deep_research.md``):

- ``whole``: read every part of the case file (no cap of 12) and search up to six issues;
- ``wide``: keep the structured RLM's sources, gather a pool of about 30 further candidates
  (every provision the papers name, deeper retrieval, each issue's), have the model screen
  them in batches, and add those it rates 3 of 3. A first version let screening *replace*
  the retrieved sources; it fell from 0.61 to 0.39 of the correct provisions, because the
  8B model's ratings demoted the graph's best candidates, so screening may now only add;
- ``think``: before writing, one call with Qwen3's reasoning on works out which provisions
  govern and why; its conclusions are passed to the writing call;
- ``verify``: every claim is checked against the sources it cites, and claims the sources do
  not support are removed (FR-13, FR-14);
- ``vote``: screening runs three times at a higher temperature, and a source is kept when at
  least two of the three runs keep it.

Every model call, the final one included, is a job on the queue, so every connected worker
shares the load; with one laptop the same jobs simply run one after another.
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field

from ..cluster.queue import JobFailed, JobQueue
from ..pipeline.baseline import (
    BRIEF_SCHEMA,
    SECTIONS,
    Brief,
    Source,
    build_messages,
    check_citations,
    named_units,
    statute_ids,
    unit_citation,
)
from ..retrieval.hybrid import Retriever
from ..retrieval.store import Corpus
from . import structured as srlm

OPTIONS = ("whole", "wide", "think", "verify", "vote")

POOL_STATUTES, POOL_CASES = 24, 8  # candidates screened in "wide"
PER_ISSUE_STATUTES, PER_ISSUE_CASES = 4, 2
BATCH = 6  # sources per screening job
ADD_STATUTES, ADD_CASES = 4, 1  # at most this many screened extras join the sources
WHOLE_ISSUES = 6

SCREEN_SYSTEM = """You screen sources for a lawyer preparing a Federal Service Tribunal \
matter. For EACH numbered source, rate how directly it governs or decides the question on \
these facts: 3 = governs the outcome, 2 = relevant, 1 = background only, 0 = not relevant. \
Judge only from the source text. Return every label given."""

SCREEN_SCHEMA = {"type": "object", "properties": {"ratings": {"type": "array", "items": {
    "type": "object", "properties": {"label": {"type": "string"},
                                     "score": {"type": "integer", "enum": [0, 1, 2, 3]}},
    "required": ["label", "score"]}}}, "required": ["ratings"]}

THINK_SYSTEM = """You advise a lawyer before a Federal Service Tribunal hearing. Using ONLY \
the numbered sources, work out: which provisions govern each issue and why; which cited \
cases are closest on the facts and what they decided; the strongest point for each side. \
Answer in at most 12 short lines, each naming the source labels it rests on."""

VERIFY_SYSTEM = """Check one claim from a legal brief against the sources it cites. \
Answer "supported" if the sources state it or it follows directly, "partly" if only part \
of it is in the sources, "not_supported" otherwise. Judge only from the source text."""

VERIFY_SCHEMA = {"type": "object", "properties": {
    "verdict": {"type": "string", "enum": ["supported", "partly", "not_supported"]}},
    "required": ["verdict"]}


@dataclass
class DeepResult:
    brief: Brief | None
    parts: int
    issues: list[str]
    subcalls: int
    tokens: int
    seconds: float
    pool: int = 0
    claims_unsupported: int = 0
    claims_partly: int = 0
    workers: list[str] = field(default_factory=list)
    status: str = "complete"
    reason: str = ""


class DeepRLM:
    def __init__(self, corpus: Corpus, retriever: Retriever, queue: JobQueue,
                 options: set[str] = frozenset(), timeout: float = 3600):
        unknown = set(options) - set(OPTIONS)
        if unknown:
            raise ValueError(f"unknown options {sorted(unknown)}")
        self.corpus, self.retriever, self.queue = corpus, retriever, queue
        self.options, self.timeout = set(options), timeout
        self.subcalls = self.tokens = 0
        self.workers: list[str] = []

    # every model call goes through here: one batch of jobs, all queued at once
    def _calls(self, payloads: list[dict]) -> list[str]:
        if not payloads:
            return []
        ids = self.queue.submit(uuid.uuid4().hex, payloads)
        results = self.queue.wait(ids, self.timeout)
        self.subcalls += len(ids)
        self.tokens += sum(r["prompt_tokens"] + r["completion_tokens"] for r in results)
        self.workers += [self.queue.worker_of(i) or "" for i in ids]
        return [r["text"] for r in results]

    # 1. read the file
    def read(self, question: str, papers: str) -> tuple[list[str], list[dict]]:
        cap = srlm.MAX_PARTS
        if "whole" in self.options:
            srlm.MAX_PARTS = 10_000
        try:
            parts = srlm.split_parts(papers)
        finally:
            srlm.MAX_PARTS = cap
        texts = self._calls([{"messages": [
            {"role": "system", "content": srlm.READ_SYSTEM},
            {"role": "user", "content": f"QUESTION: {question}\n\nPART {i} OF {len(parts)}:\n{p}"}],
            "json_schema": srlm.READ_SCHEMA} for i, p in enumerate(parts, 1)])
        return parts, [srlm._read(t) for t in texts]

    # 2. sources: the structured RLM's, or a screened wide pool
    def _statute(self, label: str, unit_id: str) -> Source | None:
        unit = self.corpus.unit(unit_id)
        return Source(label, unit_id, unit_citation(self.corpus, unit_id),
                      f"{unit['title']}: {unit['text'][:1000]}") if unit else None

    def _case(self, label: str, ranked) -> Source:
        j = self.corpus.judgment(ranked.id)
        passages = "\n".join(p.text[:900] for p in ranked.passages[:2])
        ruling = "" if j["text_truncated"] else f"\nRuling: {j['operative_order'][:600]}"
        return Source(label, ranked.id, j["citations"][0],
                      f"{j['title']} ({j['court']}, {j['outcome']})\n{passages}{ruling}")

    def pool(self, question: str, issues: list[str], papers: str,
             exclude: set[str] | None) -> list[Source]:
        cases = self.retriever.search_cases(question, POOL_CASES, exclude)
        units = named_units(self.corpus, papers, 99) + statute_ids(
            self.corpus, self.retriever, question, [c.id for c in cases], POOL_STATUTES,
            exclude, papers, n_applied=8)
        for issue in issues:
            q = f"{question} {issue}"
            units += [r.id for r in self.retriever.search_statutes(q, PER_ISSUE_STATUTES, exclude)]
            cases += self.retriever.search_cases(q, PER_ISSUE_CASES, exclude)
        units = list(dict.fromkeys(units))
        seen, uniq = set(), []
        for c in cases:
            if c.id not in seen:
                seen.add(c.id)
                uniq.append(c)
        statutes = [s for i, u in enumerate(units, 1) if (s := self._statute(f"S{i}", u))]
        return statutes + [self._case(f"C{i}", c) for i, c in enumerate(uniq, 1)]

    def screen(self, question: str, notes: str, pool: list[Source]) -> dict[str, float]:
        """Mean rating of each source over one or three screening passes."""
        runs = 3 if "vote" in self.options else 1
        batches = [pool[i:i + BATCH] for i in range(0, len(pool), BATCH)]
        payloads = []
        for _ in range(runs):
            for b in batches:
                blocks = "\n\n".join(f"[{s.label}] {s.citation}\n{s.text[:1500]}" for s in b)
                payloads.append({"messages": [
                    {"role": "system", "content": SCREEN_SYSTEM},
                    {"role": "user", "content": f"QUESTION: {question}\n\n{notes[:2500]}\n\n"
                                                f"SOURCES:\n{blocks}"}],
                    "json_schema": SCREEN_SCHEMA, "max_tokens": 400,
                    "temperature": 0.7 if runs > 1 else None})
        votes: dict[str, list[int]] = {s.label: [] for s in pool}
        for text in self._calls(payloads):
            try:
                ratings = json.loads(text)["ratings"]
            except (json.JSONDecodeError, KeyError, TypeError):
                continue
            for r in ratings:
                label = str(r.get("label", "")).strip("[] ")
                if label in votes:
                    votes[label].append(int(r.get("score", 0)))
        if runs == 1:
            return {k: (v[0] if v else 0) for k, v in votes.items()}
        # kept by the vote: rated 2 or more in at least two of the three runs
        return {k: (sum(v) / len(v) if sum(x >= 2 for x in v) >= 2 else min(1, sum(v) / 3))
                for k, v in votes.items() if v} | {k: 0 for k, v in votes.items() if not v}

    def select(self, base: list[Source], pool: list[Source],
               scores: dict[str, float]) -> list[Source]:
        """The base sources, then the extras screening rated 3 (best first, ties in
        retrieval order), relabelled S1.., C1.."""
        order = {s.label: i for i, s in enumerate(pool)}

        def extras(prefix: str, n: int) -> list[Source]:
            items = [s for s in pool
                     if s.label.startswith(prefix) and scores.get(s.label, 0) >= 2.5]
            return sorted(items, key=lambda s: (-scores[s.label], order[s.label]))[:n]

        statutes = [s for s in base if s.label.startswith("S")] + extras("S", ADD_STATUTES)
        cases = [s for s in base if s.label.startswith("C")] + extras("C", ADD_CASES)
        out = [Source(f"S{i}", s.ref_id, s.citation, s.text) for i, s in enumerate(statutes, 1)]
        return out + [Source(f"C{i}", s.ref_id, s.citation, s.text)
                      for i, s in enumerate(cases, 1)]

    # 3. write, after an optional reasoning step
    def write(self, question: str, sources: list[Source], notes: str) -> dict | None:
        if "think" in self.options:
            msgs = build_messages(question, sources, notes)
            msgs[0] = {"role": "system", "content": THINK_SYSTEM}
            analysis = self._calls([{"messages": msgs, "think": True, "max_tokens": 4000}])[0]
            notes += ("\n\nANALYSIS OF THE SOURCES (use it, cite the labels):\n"
                      f"{analysis[:2500]}")
        payload = {"json_schema": BRIEF_SCHEMA, "max_tokens": srlm.FINAL_TOKENS}
        try:
            try:
                text = self._calls([{"messages": srlm._final(question, sources, notes),
                                     **payload}])[0]
            except JobFailed:  # over the window: fewer sources and a shorter digest
                statutes = [s for s in sources if s.label.startswith("S")][:8]
                cases = [s for s in sources if s.label.startswith("C")][:3]
                sources[:] = statutes + cases
                text = self._calls([{"messages": srlm._final(question, sources, notes[:4000]),
                                     **payload}])[0]
            return json.loads(text)
        except (json.JSONDecodeError, JobFailed):
            return None

    # 4. check each claim
    def verify(self, brief: Brief) -> tuple[int, int]:
        claims = [(name, c) for name in SECTIONS if name != "law_changes"
                  for c in brief.sections[name]]
        payloads = []
        for _, c in claims:
            cited = "\n\n".join(f"[{s}] {brief.sources[s].citation}\n{brief.sources[s].text}"
                                for s in c["sources"])
            payloads.append({"messages": [
                {"role": "system", "content": VERIFY_SYSTEM},
                {"role": "user", "content": f"CLAIM: {c['text']}\n\nSOURCES:\n{cited[:6000]}"}],
                "json_schema": VERIFY_SCHEMA, "max_tokens": 60})
        unsupported = partly = 0
        for (name, c), text in zip(claims, self._calls(payloads), strict=True):
            try:
                verdict = json.loads(text)["verdict"]
            except (json.JSONDecodeError, KeyError):
                continue
            if verdict == "not_supported":
                brief.sections[name].remove(c)
                brief.dropped_claims.append({"section": name, "reason": "not supported", **c})
                unsupported += 1
            elif verdict == "partly":
                c["partly"] = True
                partly += 1
        return unsupported, partly

    def run(self, question: str, papers: str = "",
            exclude: set[str] | None = None) -> DeepResult:
        start = time.perf_counter()
        self.subcalls = self.tokens = 0
        self.workers = []
        parts, readings = self.read(question, papers) if papers else ([], [])
        cap = srlm.MAX_ISSUES
        srlm.MAX_ISSUES = WHOLE_ISSUES if "whole" in self.options else cap
        try:
            issues = srlm.issues_of(readings, question)
        finally:
            srlm.MAX_ISSUES = cap
        notes = srlm.digest(readings, len(parts)) if readings else ""
        n_pool = 0
        # the structured RLM's sources (question + top issues)
        sources = srlm.StructuredRLM(self.corpus, self.retriever, None, self.queue).sources(
            question, issues, papers, exclude)
        if "wide" in self.options:  # screened extras, never replacing these
            have = {s.ref_id for s in sources}
            pool = [s for s in self.pool(question, issues, papers, exclude)
                    if s.ref_id not in have]
            n_pool = len(pool)
            sources = self.select(sources, pool, self.screen(question, notes, pool))
        raw = self.write(question, sources, notes)
        if raw is None:
            return DeepResult(None, len(parts), issues, self.subcalls, self.tokens,
                              time.perf_counter() - start, n_pool, workers=self.workers,
                              status="no_answer", reason="brief cut off before its JSON closed")
        brief = check_citations(raw, sources)
        brief.question = question
        unsupported = partly = 0
        if "verify" in self.options:
            unsupported, partly = self.verify(brief)
        return DeepResult(brief, len(parts), issues, self.subcalls, self.tokens,
                          time.perf_counter() - start, n_pool, unsupported, partly,
                          sorted(set(self.workers)))
