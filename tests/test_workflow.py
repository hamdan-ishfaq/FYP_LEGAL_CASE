import io
import zipfile

import pymupdf
import pytest

from fstlegal.pipeline.baseline import SECTIONS, Brief, Source
from fstlegal.pipeline.router import Routed
from fstlegal.workflow.analysis import generate, question_from_remarks
from fstlegal.workflow.extract import paper_text
from fstlegal.workflow.store import CaseStore


@pytest.fixture
def store():
    s = CaseStore(":memory:")
    a = s.add_case("Ahmed v. Federation", "Appeal 12/2026", papers="Removal order dated 1.1.2026")
    b = s.add_case("Bibi v. FBR", "Appeal 40/2026")
    s.add_case("No hearings yet")
    s.add_hearing(a, "2026-12-01", "1. Is the appeal time-barred?\n2. Was notice served?")
    s.add_hearing(a, "2026-12-20")
    s.add_hearing(b, "2026-12-12")
    return s


def test_previous_and_next_hearing(store):
    cases = store.cases(today="2026-12-10")
    assert [(c["title"], c["previous"], c["next"]) for c in cases] == [
        ("Bibi v. FBR", None, "2026-12-12"),
        ("Ahmed v. Federation", "2026-12-01", "2026-12-20"),
        ("No hearings yet", None, None),
    ]


def test_upcoming_window_and_closed_cases(store):
    assert [h["title"] for h in store.upcoming(7, today="2026-12-10")] == ["Bibi v. FBR"]
    assert len(store.upcoming(14, today="2026-12-10")) == 2
    store.update_case(2, closed=1)
    assert [h["title"] for h in store.upcoming(14, today="2026-12-10")] == [
        "Ahmed v. Federation"]
    assert all(c["title"] != "Bibi v. FBR" for c in store.cases(today="2026-12-10"))


def test_bad_input_is_refused(store):
    with pytest.raises(ValueError):
        store.add_case("  ")
    with pytest.raises(ValueError):
        store.add_hearing(99, "2026-12-01")
    with pytest.raises(ValueError):
        store.add_hearing(1, "next Tuesday")
    with pytest.raises(ValueError):
        store.update_case(1, id=5)
    with pytest.raises(ValueError):
        question_from_remarks("   ")


class FakeRouter:
    def __init__(self):
        self.seen = None

    def run(self, question, case_papers=""):
        self.seen = (question, case_papers)
        sections = {s: [] for s in SECTIONS}
        sections["relevant_law"] = [{"text": "Section 4 sets 90 days.", "sources": ["S1"]}]
        src = {"S1": Source("S1", "STA-1973:s-4", "Service Tribunals Act 1973, s.4", "t")}
        return Routed("split", Brief(question, sections, src), parts=["a", "b"], note="")


def test_analysis_document_is_built_and_saved(store):
    router = FakeRouter()
    doc_id, md = generate(store, router, 1, 1)
    assert router.seen == ("1. Is the appeal time-barred?\n2. Was notice served?",
                           "Removal order dated 1.1.2026")
    assert "# Case analysis: Ahmed v. Federation" in md
    assert "**Next hearing:** 2026-12-20" in md
    assert "> 1. Is the appeal time-barred?" in md
    assert "Section 4 sets 90 days. (Service Tribunals Act 1973, s.4)" in md
    assert "- [S1] Service Tribunals Act 1973, s.4" in md
    assert store.documents(1)[0]["id"] == doc_id


def test_analysis_needs_remarks_and_a_matching_hearing(store):
    with pytest.raises(ValueError):
        generate(store, FakeRouter(), 1, 2)  # no remarks entered yet
    with pytest.raises(ValueError):
        generate(store, FakeRouter(), 2, 1)  # hearing belongs to another case


def test_a_reminder_shows_within_the_cases_lead_time():
    store = CaseStore(":memory:")
    cid = store.add_case("A v. B")
    store.add_hearing(cid, "2026-01-10")
    assert store.due(today="2026-01-06") == []
    assert [h["days"] for h in store.due(today="2026-01-07")] == [3]
    store.update_case(cid, remind_days=7)
    assert [h["days"] for h in store.due(today="2026-01-03")] == [7]


def test_uploaded_papers_are_read_or_refused():
    assert paper_text("a.txt", b" facts ") == "facts"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "The appellant was removed.")
    assert "appellant was removed" in paper_text("a.pdf", doc.tobytes())
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", "<w:p><w:t>One &amp; two</w:t></w:p>")
    assert paper_text("a.docx", buf.getvalue()) == "One & two"
    for name, data in (("a.exe", b"x"), ("a.pdf", b"not a pdf"), ("a.txt", b"  ")):
        with pytest.raises(ValueError):
            paper_text(name, data)
