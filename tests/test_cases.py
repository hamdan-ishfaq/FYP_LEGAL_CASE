import gzip
import hashlib
import json
import sqlite3

import pytest

from fstlegal.corpus import cases
from fstlegal.corpus.cases import (
    CaseSource,
    IngestReport,
    SourceError,
    author_from_text,
    clean_bench,
    clean_text,
    json_list,
    load_cases,
    normalize,
    outcome_from_ruling,
    parse_date,
    read_rows,
    restore_from_parts,
)

TEXT = ("JUSTICE (RETD.) ROOH-UL-AMIN KHAN, CHAIRMAN. --- The appellant was removed from "
        "service under Rule 4(1)(b) of the Efficiency and Discipline Rules, 1973 without an "
        "inquiry. 2. The appeal under Section 4 of the Service Tribunals Act, 1973 is within "
        "time. 3. For the reasons above, the appeal is accepted and the appellant reinstated. "
        "No order as to costs.")


def row(**over):
    r = dict.fromkeys(cases.COLUMNS)
    r.update(site_id=1001, citation="2020 PLC(CS) 5", year=2020, title="A v. B",
             full_text=TEXT, outcome="Appeal accepted.")
    r.update(over)
    return r


SOURCE = CaseSource("fst", cases.DATASET / "fst.db", "", "Federal Service Tribunal")


@pytest.mark.parametrize("raw, iso", [
    ("21st August, 2025", "2025-08-21"),
    ("August 21, 2025", "2025-08-21"),
    ("3rd Sept. 1999", "1999-09-03"),
    ("21-8-2025", "2025-08-21"),
    ("2025-08-21", "2025-08-21"),
    ("31st February, 2020", None),
    ("", None),
    (None, None),
])
def test_parse_date(raw, iso):
    assert parse_date(raw) == iso


def test_clean_bench_drops_titles_and_fragments():
    names, dropped = clean_bench(["Hamoodur Rahman", "C. J.", "M. R. Khan", "Actg. C. .1.",
                                  "lJ .", "Chairman and Asim Akram", "N/A", "Khoso",
                                  "Justice (Retd.) Rooh-ul-Amin Khan", "Rooh-ul-Amin Khan", 7])
    assert names == ["Hamoodur Rahman", "M. R. Khan", "Asim Akram",
                     "Justice (Retd.) Rooh-ul-Amin Khan"]
    assert dropped == 7  # titles, fragments and the non-string entry; duplicates are not drops


@pytest.mark.parametrize("opening, author", [
    ("JUSTICE (RETD.) ROOH-UL-AMIN KHAN, CHAIRMAN. --- By this judgment", "Rooh-Ul-Amin Khan"),
    ("CH. HASAN NAWAZ (MEMBER) .--This appeal under section 4", "Ch. Hasan Nawaz"),
    ("MOAZZAM HAYAT (MEMBER) --- With this judgment", "Moazzam Hayat"),
    ("HAMOODUR RAHMAN, C. J. -The petitioner", "Hamoodur Rahman"),
    ("The appellant joined service in 1990.", None),
])
def test_author_from_opening_line(opening, author):
    assert author_from_text(opening) == author


@pytest.mark.parametrize("ending, label", [
    ("For the reasons above, this appeal is dismissed. No order as to costs.", "dismissed"),
    ("We, therefore, accept this appeal and set aside the order.", "allowed"),
    ("Leave to appeal is accordingly refused in both these petitions.", "dismissed"),
    ("Leave granted.", "leave_granted"),
    ("He was allowed to join and the department accepted it. Parties be informed.", "unknown"),
])
def test_outcome_from_ruling_needs_an_explicit_disposal(ending, label):
    assert outcome_from_ruling("Facts of the case. " * 20 + ending) == label


def test_json_list():
    assert json_list('[{"a": 1}]') == ([{"a": 1}], True)
    assert json_list(None) == ([], True)
    assert json_list("") == ([], True)
    assert json_list("{not json") == ([], False)
    assert json_list('{"a": 1}') == ([], False)


def test_clean_text_removes_html_and_entities():
    text, had_html = clean_text("<p>Appeal&nbsp;dismissed &amp; closed.</p>\r\n\r\n\r\nEnd")
    assert had_html
    assert text == "Appeal dismissed & closed. \n\nEnd"


def test_normalize_fills_in_from_the_text():
    report = IngestReport()
    j = normalize(row(), SOURCE, report)
    assert j.id == "J-1001"
    assert j.authored_by == "Rooh-Ul-Amin Khan" and j.bench == ["Rooh-Ul-Amin Khan"]
    assert j.law_source == "full_text"
    assert {u for r in j.law_refs for u in r.unit_ids} == {"ED-1973:r-4", "STA-1973:s-4"}
    assert j.outcome == "allowed" and j.outcome_source == "field"
    assert j.court == "Federal Service Tribunal"


def test_normalize_prefers_the_enrichment():
    laws = json.dumps([{"provision": "Article 212", "act": "Constitution of Pakistan 1973"}])
    j = normalize(row(laws_json=laws, bench_members='["Asim Akram", "C. J."]'), SOURCE,
                  IngestReport())
    assert j.law_source == "laws_json"
    assert [u for r in j.law_refs for u in r.unit_ids] == ["CONST-1973:art-212"]
    assert j.bench == ["Asim Akram"]


def test_normalize_reads_outcome_from_ruling_when_missing():
    j = normalize(row(outcome=None), SOURCE, IngestReport())
    assert (j.outcome, j.outcome_source) == ("allowed", "text")


@pytest.mark.parametrize("over, reason", [
    ({"site_id": None}, "no site ID"),
    ({"site_id": "abc"}, "no site ID"),
    ({"full_text": None}, "no judgment text"),
    ({"full_text": "No judgment text available."}, "portal stub"),
    ({"citation": ""}, "no citation"),
])
def test_normalize_drops_unusable_records(over, reason):
    report = IngestReport()
    assert normalize(row(**over), SOURCE, report) is None
    assert any(reason in r for r in report.dropped["fst"])


def test_bad_json_fields_are_read_as_empty_and_counted():
    report = IngestReport()
    j = normalize(row(precedents_json="{broken", questions_json='"not a list"'), SOURCE, report)
    assert j.precedents == [] and j.questions == []
    assert report.fixed["fst"]["precedents_json: not a JSON list, read as empty"] == 1


def test_precedents_without_citation_or_site_are_skipped():
    p = json.dumps([{"citation": "2005 SCMR 890", "site_id": 104436}, {"citation": "",
                    "site_id": None}, "junk", {"citation": "PLD 2002 SC 800", "site_id": 0}])
    j = normalize(row(precedents_json=p), SOURCE, IngestReport())
    assert [(x.citation, x.site_id) for x in j.precedents] == [("2005 SCMR 890", 104436),
                                                               ("PLD 2002 SC 800", None)]


def test_wrong_schema_is_reported(tmp_path):
    db = tmp_path / "x.db"
    sqlite3.connect(db).execute("CREATE TABLE cases (id INTEGER)").connection.commit()
    with pytest.raises(SourceError, match="expected columns"):
        read_rows(CaseSource("fst", db, cases.CASE_SOURCES[0].query, "FST"))


def test_unknown_source_is_refused():
    with pytest.raises(SourceError, match="unknown sources"):
        load_cases(("fst", "nope"))


def _parts(tmp_path, payload: bytes, corrupt: bool = False):
    gz = gzip.compress(payload)
    halves = [gz[: len(gz) // 2], gz[len(gz) // 2:]]
    parts = []
    for i, data in enumerate(halves, 1):
        (tmp_path / f"t.db.gz.part_0{i}").write_bytes(data)
        sha = hashlib.sha256(data).hexdigest()
        parts.append({"file": f"t.db.gz.part_0{i}", "bytes": len(data),
                      "sha256": "0" * 64 if corrupt and i == 2 else sha})
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"files": [{
        "target": "dataset/t.db", "raw_bytes": len(payload),
        "raw_sha256": hashlib.sha256(payload).hexdigest(), "parts": parts}]}))
    return manifest


def test_restore_from_parts(tmp_path):
    payload = b"sqlite bytes " * 1000
    manifest = _parts(tmp_path, payload)
    target = tmp_path / "t.db"
    restore_from_parts(target, manifest)
    assert target.read_bytes() == payload


def test_restore_refuses_a_corrupt_part(tmp_path):
    manifest = _parts(tmp_path, b"x" * 5000, corrupt=True)
    target = tmp_path / "t.db"
    with pytest.raises(SourceError, match="checksum"):
        restore_from_parts(target, manifest)
    assert not target.exists()


def test_headnote_fills_only_empty_fields():
    report = IngestReport()
    r = row(summary="Entered by hand.", keywords="", authored_by=None)
    note = {"summary": "From the page.", "keywords": "dismissal, natural justice",
            "authored_by": "Asim Akram", "laws_json": None}
    cases._fill_headnote(r, note, "fst", report)
    assert r["summary"] == "Entered by hand."  # an existing value is never replaced
    assert r["keywords"] == "dismissal, natural justice" and r["authored_by"] == "Asim Akram"
    assert r["laws_json"] is None  # nothing to fill it with
    assert sum(report.fixed["fst"].values()) == 2
    cases._fill_headnote(r, None, "fst", report)  # a case with no saved page changes nothing
