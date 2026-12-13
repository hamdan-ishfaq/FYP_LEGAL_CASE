import json

from fstlegal.cluster.queue import JobQueue
from fstlegal.cluster.worker import Worker
from fstlegal.llm.client import Completion
from fstlegal.pipeline import router
from fstlegal.pipeline.baseline import SECTIONS, Source
from fstlegal.pipeline.router import Router, choose_route, merge_sources, split_question


def test_single_question_is_not_split():
    q = "Can a civil servant be removed without a show cause notice?"
    assert split_question(q) == [q]
    assert choose_route(q) == "single"


def test_numbered_parts_are_split_and_lead_in_dropped():
    q = ("Please advise on:\n1. Is the appeal time-barred?\n"
         "2. Was the inquiry under the 2020 rules lawful?")
    assert split_question(q) == ["Is the appeal time-barred?",
                                 "Was the inquiry under the 2020 rules lawful?"]
    assert choose_route(q) == "split"


def test_two_question_marks_are_split():
    q = "Is the appeal within time under section 4? Can the penalty of removal stand?"
    assert split_question(q) == ["Is the appeal within time under section 4?",
                                 "Can the penalty of removal stand?"]


def test_rlm_only_when_enabled_and_papers_long():
    papers = "x" * (router.LONG_PAPERS + 1)
    assert choose_route("One question?", papers) == "single"
    assert choose_route("One question?", papers, use_rlm=True) == "rlm"


def test_merge_keeps_each_source_once_and_maps_labels():
    a = [Source("S1", "U-1", "s.1", "t"), Source("C1", "J-1", "c1", "t")]
    b = [Source("S1", "U-2", "s.2", "t"), Source("S2", "U-1", "s.1", "t"),
         Source("C1", "J-1", "c1", "t")]
    merged, maps = merge_sources([a, b])
    assert [(s.label, s.ref_id) for s in merged] == [("S1", "U-1"), ("C1", "J-1"),
                                                     ("S2", "U-2")]
    assert maps == [{"S1": "S1", "C1": "C1"}, {"S1": "S2", "S2": "S1", "C1": "C1"}]


class FakeLLM:
    """Part answers cite S1; the synthesis cites the merged labels it was shown plus one
    invented label, which the check must drop."""

    def __init__(self, cut_off=False, points=(1, 2, 1)):
        self.points = points
        self.log = []
        self.synthesis_prompt = None
        self.max_tokens = 2048
        self.cut_off = cut_off

    def _brief(self, labels, points=None):
        out = {s: [] for s in SECTIONS}
        out["relevant_law"] = [
            {"text": (f"Point {points[i]}: " if points else "") + f"from {lbl}",
             "sources": [lbl]} for i, lbl in enumerate(labels)]
        return out

    def complete(self, messages, json_schema=None):
        return Completion(json.dumps(self._brief(["S1"])), 10, 5, 0.0)

    def complete_json(self, messages, schema):
        self.synthesis_prompt = messages[1]["content"]
        self.log.append({"prompt_tokens": 7, "completion_tokens": 3})
        assert self.max_tokens == router.SYNTHESIS_TOKENS
        if self.cut_off:
            return json.loads('{"relevant_law": [')
        return self._brief(["S1", "S2", "S9"], self.points)


def _run_split(monkeypatch, llm):
    one, two = "Is the appeal within time?", "Can the penalty of removal stand?"
    sources = {one: [Source("S1", "U-1", "s.1", "one")], two: [Source("S1", "U-2", "s.2", "two")]}
    monkeypatch.setattr(router, "gather_sources",
                        lambda corpus, retriever, q, exclude=None, case_papers="": sources[q])
    queue = JobQueue()
    worker = Worker(queue, llm, "local-1").start()
    try:
        out = Router(None, None, llm, queue).run(f"{one} {two}")
    finally:
        worker.stop()
    return one, two, out


def test_split_runs_parts_on_workers_and_checks_the_synthesis(monkeypatch):
    llm = FakeLLM()
    one, two, out = _run_split(monkeypatch, llm)
    assert out.route == "split"
    assert out.parts == [one, two]
    assert out.workers == ["local-1", "local-1"]
    assert "[S1] s.1" in llm.synthesis_prompt and "[S2] s.2" in llm.synthesis_prompt
    kept = [c["sources"] for c in out.brief.sections["relevant_law"]]
    assert kept == [["S1"], ["S2"]]  # S9 was never given, so its claim is dropped
    assert out.brief.invalid_citations == ["S9"]
    assert set(out.brief.sources) == {"S1", "S2"}
    assert out.tokens == 2 * 15 + 10
    assert llm.max_tokens == 2048  # restored after the synthesis


def test_cut_off_synthesis_falls_back_to_the_parts(monkeypatch):
    _, _, out = _run_split(monkeypatch, FakeLLM(cut_off=True))
    assert out.note.startswith("synthesis cut off")
    kept = [c["sources"] for c in out.brief.sections["relevant_law"]]
    assert kept == [["S1"], ["S2"]]  # each part's S1, relabelled into the merged list


def test_a_point_the_synthesis_left_out_is_put_back(monkeypatch):
    llm = FakeLLM()
    original = llm.complete_json

    def only_part_one(messages, schema):
        original(messages, schema)
        return llm._brief(["S1"], (1,))

    llm.complete_json = only_part_one
    _, _, out = _run_split(monkeypatch, llm)
    texts = [c["text"] for c in out.brief.sections["relevant_law"]]
    assert texts == ["Point 1: from S1", "Point 2: from S1"]
    assert [c["sources"] for c in out.brief.sections["relevant_law"]] == [["S1"], ["S2"]]
    assert out.note.startswith("synthesis left out point(s) 2")


def test_a_part_counts_as_covered_when_its_sources_are_cited():
    from fstlegal.pipeline.baseline import Brief
    part = {s: [] for s in SECTIONS}
    part["relevant_law"] = [{"text": "x", "sources": ["S1"]}]
    briefs = [Brief("a", dict(part), {}), Brief("b", dict(part), {})]
    maps = [{"S1": "S1"}, {"S1": "S2"}]
    assert router._uncovered({"checklist": [{"text": "y", "sources": ["[S2]"]}]},
                             briefs, maps) == [1]


def test_rlm_route_reads_the_papers_with_the_structured_rlm():
    from fstlegal.pipeline.baseline import Brief
    from fstlegal.rlm.structured import StructuredResult, StructuredRLM

    class FakeRLM(StructuredRLM):
        def __init__(self):
            self.seen = None

        def run(self, question, papers="", exclude=None):
            self.seen = (question, papers)
            return StructuredResult(Brief(question, {}, {}), 3, ["limitation"], 3, 100, 1.0,
                                    ["local-1"] * 3)

    rlm = FakeRLM()
    out = Router(None, None, None, None, rlm=rlm).run("Is it time-barred?", "x" * 50,
                                                      route="rlm")
    assert rlm.seen == ("Is it time-barred?", "x" * 50)
    assert out.route == "rlm" and out.workers == ["local-1"] * 3
    assert "3 parts" in out.note and "limitation" in out.note
