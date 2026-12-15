"""The parts of NER that need no model: reading IOB data, scoring, and turning tagged
spans into entities and graph links."""

from fstlegal.corpus import ner


def test_iob_is_read_in_chunks_and_unknown_labels_are_dropped(tmp_path):
    f = tmp_path / "d.txt"
    f.write_text("MR O\nIQBAL B-per\nREHMAN I-per\n\nApproved B-Approved\nfor O\n",
                 encoding="utf-8")
    [(words, labels)] = ner.read_iob(f)
    assert words == ["MR", "IQBAL", "REHMAN", "Approved", "for"]
    assert labels == ["O", "B-PERSON", "I-PERSON", "O", "O"]
    assert len(ner.read_iob(f, window=3)) == 2  # a sentence is not split across chunks


def test_spans_and_exact_match_scores():
    gold = ["B-PERSON", "I-PERSON", "O", "B-ORG"]
    assert ner.spans(gold) == [("PERSON", 0, 2), ("ORG", 3, 4)]
    assert ner.spans(["I-ORG", "I-DATE"]) == [("ORG", 0, 1), ("DATE", 1, 2)]
    out = ner.scores([gold], [["B-PERSON", "O", "O", "B-ORG"]])
    assert out["overall"] == {"precision": 0.5, "recall": 0.5, "f1": 0.5, "support": 2}
    assert out["types"]["ORG"]["f1"] == 1.0


def test_tagged_spans_become_entities_and_links():
    text = ("JUSTICE IQBAL REHMAN. Mr. Ali Khan, Advocate for the appellant. The WAPDA "
            "relied on Rule 5 of the E&D Rules, 2020 and 2005 SCMR 499.")

    def span(kind, value):
        return kind, text.index(value), text.index(value) + len(value)

    judgment = {"id": "J-1", "bench": ["Iqbal Rehman"]}
    found = [span("PERSON", "IQBAL REHMAN"), span("PERSON", "Ali Khan"),
             span("ORG", "The WAPDA"), span("LEGAL_REF", "Rule 5 of the E&D Rules, 2020"),
             span("CASE_CITED", "2005 SCMR 499")]
    rows, links = ner.merge(judgment, found, text, {ner.citation_key("2005 SCMR 499"): "J-2"})
    roles = {r[3]: r[5] for r in rows if r[1] == "PERSON"}
    assert roles == {"iqbal-rehman": "judge", "ali-khan": "counsel"}
    assert ("J-1", "REFERS_TO", "ED-2020:r-5") in links
    assert ("J-1", "CITES_TEXT", "J-2") in links
    assert ("J-1", "MENTIONS_ORG", "ORG:wapda") in links


def test_windows_cover_every_word_once_or_in_the_overlap():
    text = " ".join(f"w{i}" for i in range(400))
    seen = {m.group(0) for w in ner.windows(text) for m in w}
    assert len(seen) == 400 and ner.windows("") == []


def test_the_whole_entity_wins_over_the_piece_cut_at_a_window_edge():
    found = set()
    for span in (("ORG", 10, 17), ("ORG", 10, 23), ("ORG", 12, 17), ("DATE", 11, 15)):
        ner.keep_longest(found, *span)
    assert found == {("ORG", 10, 23), ("DATE", 11, 15)}
    rows, links = ner.merge({"id": "J-1", "bench": []}, [("ORG", 0, 7), ("LEGAL_REF", 8, 11)],
                            "Supreme the", {})
    assert rows == [] and links == []
