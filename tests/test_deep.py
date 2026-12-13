import json

from fstlegal.cluster.queue import JobQueue
from fstlegal.cluster.worker import Worker
from fstlegal.llm.client import Completion
from fstlegal.pipeline.baseline import SECTIONS, Source
from fstlegal.rlm import deep, structured
from fstlegal.rlm.deep import DeepRLM


class FakeLLM:
    """Answers each kind of job by its system prompt, and records the options it got."""

    def __init__(self):
        self.calls = []

    def complete(self, messages, json_schema=None, **options):
        system, user = messages[0]["content"], messages[1]["content"]
        self.calls.append((system[:20], options))
        if system == structured.READ_SYSTEM:
            out = {"facts": ["fact"], "issues": ["inquiry"], "provisions": []}
        elif system == deep.SCREEN_SYSTEM:  # S2 and C1 are relevant, the rest not
            labels = [ln.split("]")[0][1:] for ln in user.split("\n") if ln.startswith("[")]
            out = {"ratings": [{"label": lb, "score": 3 if lb in ("S2", "C1") else 0}
                               for lb in labels]}
        elif system == deep.THINK_SYSTEM:
            return Completion("S1 governs.", 10, 5, 0.0)
        elif system == deep.VERIFY_SYSTEM:
            out = {"verdict": "not_supported" if "weak" in user else "supported"}
        else:  # the brief
            out = {s: [] for s in SECTIONS}
            out["relevant_law"] = [{"text": "law", "sources": ["S1"]},
                                   {"text": "weak claim", "sources": ["S2"]},
                                   {"text": "made up", "sources": ["S99"]}]
        return Completion(json.dumps(out), 100, 20, 0.0)


def _rlm(monkeypatch, options):
    pool = [Source(f"S{i}", f"U-{i}", f"s.{i}", "text") for i in range(1, 9)] + [
        Source(f"C{i}", f"J-{i}", f"case {i}", "text") for i in range(1, 4)]
    monkeypatch.setattr(DeepRLM, "pool", lambda self, q, issues, papers, exclude: pool)
    monkeypatch.setattr(structured.StructuredRLM, "sources",
                        lambda self, q, issues, papers, exclude: pool[:3])
    llm, queue = FakeLLM(), JobQueue()
    worker = Worker(queue, llm, "local-1").start()
    try:
        return DeepRLM(None, None, queue, options).run("Q?", "x. " * 5000), llm
    finally:
        worker.stop()


def test_without_options_it_is_the_structured_rlm_with_every_call_queued(monkeypatch):
    out, llm = _rlm(monkeypatch, set())
    assert out.subcalls == out.parts + 1  # the parts, then the brief, all on the queue
    assert out.workers == ["local-1"]
    assert [c["text"] for c in out.brief.sections["relevant_law"]] == ["law", "weak claim"]
    assert out.brief.invalid_citations == ["S99"]


def test_wide_keeps_the_sources_screening_rates_relevant(monkeypatch):
    out, _ = _rlm(monkeypatch, {"wide"})
    cited = [s.ref_id for s in out.brief.sources.values()]
    # S2 rated relevant comes first; too few relevant, so topped up to the minimum
    assert cited[0] == "U-2" and sum(r.startswith("U-") for r in cited) == deep.MIN_STATUTES
    assert [r for r in cited if r.startswith("J-")] == ["J-1"]
    assert out.pool == 11


def test_think_runs_with_reasoning_on_and_feeds_the_brief(monkeypatch):
    _, llm = _rlm(monkeypatch, {"think"})
    assert ("You advise a lawyer ", {"think": True, "max_tokens": 4000}) in llm.calls


def test_verify_removes_unsupported_claims(monkeypatch):
    out, _ = _rlm(monkeypatch, {"verify"})
    assert [c["text"] for c in out.brief.sections["relevant_law"]] == ["law"]
    assert out.claims_unsupported == 1
    assert out.brief.dropped_claims[-1]["reason"] == "not supported"


def test_vote_screens_three_times(monkeypatch):
    _, llm = _rlm(monkeypatch, {"wide", "vote"})
    screens = [o for s, o in llm.calls if s == deep.SCREEN_SYSTEM[:20]]
    assert len(screens) == 3 * 2 and all(o["temperature"] == 0.7 for o in screens)


def test_whole_reads_past_the_cap(monkeypatch):
    long = "word " * 200_000
    monkeypatch.setattr(DeepRLM, "pool", lambda *a: [])
    queue = JobQueue()
    worker = Worker(queue, FakeLLM(), "local-1").start()
    try:
        parts, _ = DeepRLM(None, None, queue, {"whole"}).read("Q?", long)
    finally:
        worker.stop()
    assert len(parts) > structured.MAX_PARTS == 12
