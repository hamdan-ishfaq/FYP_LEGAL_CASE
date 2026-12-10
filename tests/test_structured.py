import json

from fstlegal.cluster.queue import JobQueue
from fstlegal.cluster.worker import Worker
from fstlegal.llm.client import Completion
from fstlegal.pipeline.baseline import SECTIONS, Source
from fstlegal.rlm import structured
from fstlegal.rlm.structured import StructuredRLM, digest, issues_of, split_parts


def test_parts_cover_the_whole_text_with_overlap():
    text = ". ".join(f"Sentence number {i} of the case papers" for i in range(800))
    parts = split_parts(text)
    assert len(parts) > 3
    assert all(len(p) <= structured.PART_CHARS for p in parts)
    assert parts[0].startswith("Sentence number 0") and parts[-1].endswith("799 of the case papers")


def test_very_long_text_is_read_in_evenly_spread_parts():
    text = "word " * 200_000
    parts = split_parts(text)
    assert len(parts) == structured.MAX_PARTS


def test_issues_ranked_by_how_many_parts_raise_them():
    readings = [{"issues": ["Regular inquiry", "Appeal time limit"]},
                {"issues": ["appeal  time limit", "Back benefits"]},
                {"issues": ["Promotion"]}]
    assert issues_of(readings, "Is the appeal in time?") == [
        "appeal time limit", "regular inquiry", "back benefits"]
    assert issues_of(readings, "Was a regular inquiry needed?")[0] == "appeal time limit"


def test_digest_tags_each_part():
    d = digest([{"facts": ["Removed on 1.1.2026"], "issues": [], "provisions": ["Rule 5"]},
                {"facts": [], "issues": [], "provisions": []}], 2)
    assert "Part 1: Removed on 1.1.2026 | Provisions named: Rule 5" in d
    assert "Part 2" not in d


class FakeLLM:
    def __init__(self):
        self.log, self.final, self.max_tokens = [], None, 2048

    def complete(self, messages, json_schema=None):  # a part's reading
        part = messages[1]["content"].split("PART ")[1][:1]
        return Completion(json.dumps({"facts": [f"fact {part}"], "issues": ["inquiry"],
                                      "provisions": []}), 100, 20, 0.0)

    def complete_json(self, messages, schema):
        self.final = messages[1]["content"]
        self.log.append({"prompt_tokens": 50, "completion_tokens": 10})
        out = {s: [] for s in SECTIONS}
        out["relevant_law"] = [{"text": "law", "sources": ["S1"]},
                               {"text": "made up", "sources": ["S9"]}]
        return out


def test_run_reads_every_part_on_the_queue_and_checks_the_brief(monkeypatch):
    calls = []

    def fake_sources(corpus, retriever, q, n_statutes=8, n_cases=4, exclude=None,
                     case_papers=""):
        calls.append(q)
        return [Source("S1", f"U-{len(calls)}", f"s.{len(calls)}", "t")]

    monkeypatch.setattr(structured, "gather_sources", fake_sources)
    llm, queue = FakeLLM(), JobQueue()
    worker = Worker(queue, llm, "local-1").start()
    try:
        out = StructuredRLM(None, None, llm, queue).run("Q?", "x. " * 5000, exclude={"J-1"})
    finally:
        worker.stop()
    assert out.parts == out.subcalls >= 2
    assert set(out.workers) == {"local-1"}
    assert out.issues == ["inquiry"]
    assert calls == ["Q?", "Q? inquiry"]  # the question, then each issue
    assert "Part 1: fact 1" in llm.final and "Part 2: fact 2" in llm.final
    assert [c["text"] for c in out.brief.sections["relevant_law"]] == ["law"]
    assert out.tokens == out.parts * 120 + 60
