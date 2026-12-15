from fstlegal.corpus import structure
from fstlegal.corpus.structure import arguments, sections, sentences, side_of, treatments

TEXT = (
    "The appellant was removed from service on 1.1.2020 without a show cause notice. "
    "His departmental appeal was rejected. "
    "Learned counsel for the appellant contended that no regular inquiry was held. "
    "He further argued that 1999 SCMR 100 applies to the case. "
    "The learned D.R. for the respondents argued that the absence was admitted, relying on "
    "2005 PLC (C.S.) 55. "
    "We have heard the arguments and perused the record. "
    "The facts of 2005 PLC (C.S.) 55 are different and it is distinguishable. "
    "Reliance is placed on PLD 1990 SC 612 where it was held that notice is mandatory. "
    "The appeal is accepted."
)


def test_side_comes_from_the_party_named_before_the_verb():
    assert side_of("Learned counsel for the appellant contended that x.") == "appellant"
    assert side_of("The learned D.R. for the respondents argued that y.") == "department"
    assert side_of("The appellant was removed from service.") is None


def test_follow_on_sentences_keep_the_side():
    args = arguments(sentences(TEXT))
    assert [(side, s[:12]) for _, side, s in args] == [
        ("appellant", "Learned coun"), ("appellant", "He further a"),
        ("department", "The learned ")]


def test_sections_split_at_arguments_and_reasons():
    sec = sections(TEXT, "The appeal is accepted.")
    assert sec["facts"].startswith("The appellant was removed")
    assert sec["arguments"].startswith("Learned counsel")
    assert sec["reasons"].startswith("We have heard")
    assert "The appeal is accepted" not in sec["reasons"]
    assert sec["decision"] == "The appeal is accepted."


def test_treatment_by_counsel_and_by_court():
    out = {t["citation"]: t["treatment"] for t in treatments(TEXT, [
        ("J-1", "1999 SCMR 100"), ("J-2", "2005 PLC (C.S.) 55"), ("J-3", "PLD 1990 SC 612"),
        ("J-4", "PLD 2001 SC 1")])}
    assert out == {"1999 SCMR 100": "cited_by_appellant",
                   "2005 PLC (C.S.) 55": "cited_by_department",  # first place it is cited
                   "PLD 1990 SC 612": "followed"}


def test_points_and_principles_are_the_courts_own():
    sents = [
        "The point for determination is whether the appeal is time barred.",
        "Learned counsel contended that it is settled law that no one be condemned unheard.",
        "It is well settled law that a time barred departmental appeal is incompetent.",
    ]
    assert structure.statements(sents, structure._POINT) == sents[:1]
    assert structure.statements(sents, structure._PRINCIPLE) == sents[2:]
