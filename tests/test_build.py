import sqlite3

import pytest

from fstlegal.corpus.build import build, judge_id
from fstlegal.corpus.cases import IngestReport, load_cases, referred_links
from fstlegal.corpus.chunking import MAX_WORDS, statute_chunks


def test_judge_names_share_an_id():
    assert judge_id("Justice (Retd.) Rooh-ul-Amin Khan") == judge_id("Rooh-ul-Amin Khan")
    assert judge_id("Chairman Rooh-ul-Amin Khan") == judge_id("ROOH-UL-AMIN KHAN")


def test_long_statute_unit_is_split_at_subsections():
    text = "\n".join(f"({i}) " + "word " * 120 for i in range(1, 6))
    chunks = statute_chunks("CSA-1973:s-9", "Civil Servants Act, 1973, s-9: Promotion", text)
    assert len(chunks) > 1
    assert all(c.text.startswith("Civil Servants Act") for c in chunks)
    assert all(len(c.text.split()) <= MAX_WORDS + 20 for c in chunks)


@pytest.fixture(scope="module")
def corpus(tmp_path_factory):
    # FST and referred cases: every kind of record and link, quicker than all sources
    out = tmp_path_factory.mktemp("build") / "corpus.db"
    digest = build(out, ("fst", "referred"))
    return out, digest


@pytest.mark.data
def test_build_is_deterministic(corpus, tmp_path):
    _, first = corpus
    assert build(tmp_path / "again.db", ("fst", "referred")) == first


@pytest.mark.data
def test_corpus_contents(corpus):
    out, _ = corpus
    con = sqlite3.connect(out)
    q = lambda sql: con.execute(sql).fetchone()[0]  # noqa: E731
    report = IngestReport()
    expected = len(load_cases(("fst", "referred"), report))
    assert q("SELECT COUNT(*) FROM judgments") == expected
    assert dict(con.execute("SELECT source, COUNT(*) FROM judgments GROUP BY source")) == \
        dict(report.kept)
    # the 28 hand-entered FST judgments keep their questions, and the saved pages'
    # headnotes add many more
    assert q("SELECT COUNT(*) FROM judgments WHERE source='fst' AND questions <> '[]'") >= 28
    assert q("SELECT COUNT(*) FROM statute_units WHERE id='CONST-1973:art-10A'") == 1
    assert q("SELECT COUNT(*) FROM statute_units WHERE act_id='CONST-1973' AND omitted=1") > 0
    # every edge starts at a node that exists
    assert q("""SELECT COUNT(*) FROM edges WHERE src NOT IN (SELECT id FROM judgments)
                AND src NOT IN (SELECT id FROM statute_units)""") == 0
    # a citation to a judgment points at one that exists
    assert q("""SELECT COUNT(*) FROM edges WHERE rel='CITES' AND dst LIKE 'J-%'
                AND dst NOT IN (SELECT id FROM judgments)""") == 0
    # FST and referred judgments are linked both ways
    assert q("""SELECT COUNT(*) FROM edges e JOIN judgments a ON a.id=e.src
                JOIN judgments b ON b.id=e.dst
                WHERE e.rel='CITES' AND a.source='fst' AND b.source='referred'""") > 1000
    assert q("""SELECT COUNT(*) FROM edges e JOIN judgments a ON a.id=e.src
                JOIN judgments b ON b.id=e.dst
                WHERE e.rel='CITES' AND a.source='referred' AND b.source='fst'""") > 100
    # every row of the referred-case link table is a citation edge
    pairs = referred_links()
    edges = set(con.execute("SELECT src, dst FROM edges WHERE rel='CITES'"))
    present = sum((f"J-{a}", f"J-{b}") in edges for a, b in pairs)
    assert present >= 0.99 * len(pairs)
    # no judge node is a bare title such as "C. J."
    assert q("SELECT COUNT(*) FROM edges WHERE rel='DECIDED_BY' AND dst IN "
             "('JUDGE:c-j', 'JUDGE:cj', 'JUDGE:', 'JUDGE:chairman', 'JUDGE:member')") == 0
    # full-text search works
    hits = con.execute("SELECT COUNT(*) FROM chunks_fts WHERE chunks_fts MATCH 'reinstatement'")
    assert hits.fetchone()[0] > 0
