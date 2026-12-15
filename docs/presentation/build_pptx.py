"""Build the mid-defence deck: editable PowerPoint with native tables and charts.

    python docs/presentation/build_pptx.py     # writes FYDP_Mid_Defense.pptx and .pdf

The entity figures and the highlighted example are read from the build
(data/build/entities.db, docs/reports/ner_eval.json), so they cannot drift from it.

Look: white page, ink text, the app's court green, and one highlighter yellow that is only
ever used to mark what the system read out of a judgment. Cambria and Calibri, so the file
lays out the same on any machine.
"""

from __future__ import annotations

import json
import re
import sqlite3
import subprocess
from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

from fstlegal.corpus.structure import sentences

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).with_name("FYDP_Mid_Defense.pptx")
FIG = ROOT / "docs" / "figures"

INK = RGBColor(0x16, 0x24, 0x2B)
GREEN = RGBColor(0x1F, 0x4D, 0x4B)
SLATE = RGBColor(0x5D, 0x6B, 0x72)
PALE = RGBColor(0xEE, 0xF3, 0xF2)
RULE = RGBColor(0xD5, 0xDD, 0xDC)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
MARK = "F6D64A"
HEAD, BODY = "Cambria", "Calibri"
# a slide must not show a person's identity numbers, or a sensitive allegation about them
PERSONAL = re.compile(r"passport|CNIC|N\.?I\.?C|account|phone|\d{5,}|rape|murder|sodomy|narcotic|"
                      r"bribe|embezzl|misconduct|corruption|forg|fraud|theft|arrest|accused|FIR",
                      re.I)
# a whole English sentence: starts with a capital, ends with a full stop, no OCR debris
CLEAN = re.compile(r"(?:The|On|In|He|She|It|Mr\.|That|After|Thereafter)\b[A-Za-z0-9 ,.'’()/\-]+\.")


def run(paragraph, text, size, colour=INK, bold=False, font=BODY, mark=False, italic=False):
    r = paragraph.add_run()
    r.text = text
    f = r.font
    f.size, f.bold, f.italic = Pt(size), bold, italic
    f.color.rgb = colour
    if mark:  # the highlighter; must precede the font element inside rPr
        hl = r._r.get_or_add_rPr().makeelement(qn("a:highlight"), {})
        hl.append(hl.makeelement(qn("a:srgbClr"), {"val": MARK}))
        r._r.get_or_add_rPr().append(hl)
    f.name = font
    return r


def text(slide, x, y, w, h, *paragraphs, size=20, colour=INK, space=8, font=BODY,
         bold=False, line=1.1):
    """Text box. Each paragraph is a string or a list of (text, {overrides}) runs."""
    tf = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)).text_frame
    tf.word_wrap = True
    for side in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, side, Emu(0))
    for i, para in enumerate(paragraphs):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after, p.line_spacing = Pt(space), line
        for chunk in ([(para, {})] if isinstance(para, str) else para):
            value, extra = chunk
            run(p, value, **{"size": size, "colour": colour, "font": font, "bold": bold,
                             **extra})
    return tf


def block(slide, x, y, w, h, fill):
    s = slide.shapes.add_shape(1, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    s.line.fill.background()
    style = s._element.find(qn("p:style"))  # the theme style would add a shadow
    s._element.remove(style)
    return s


def table(slide, x, y, widths, rows, size=16, row_h=0.55, first_bold=True):
    t = slide.shapes.add_table(len(rows), len(widths), Inches(x), Inches(y),
                               Inches(sum(widths)), Inches(row_h * len(rows))).table
    tbl_pr = t._tbl.tblPr
    for attr in ("bandRow", "firstRow"):
        tbl_pr.set(attr, "0")
    for i, w in enumerate(widths):
        t.columns[i].width = Inches(w)
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            cell = t.cell(r, c)
            cell.fill.solid()
            cell.fill.fore_color.rgb = GREEN if r == 0 else (PALE if r % 2 == 0 else WHITE)
            cell.margin_left = cell.margin_right = Inches(0.12)
            cell.margin_top = cell.margin_bottom = Inches(0.05)
            p = cell.text_frame.paragraphs[0]
            cell.text_frame.word_wrap = True
            run(p, value, size, WHITE if r == 0 else INK,
                bold=r == 0 or (c == 0 and first_bold))
    return t


class Deck:
    def __init__(self):
        self.p = Presentation()
        self.p.slide_width, self.p.slide_height = Inches(13.333), Inches(7.5)

    def slide(self, title, lead=None, notes="", source=None):
        s = self.p.slides.add_slide(self.p.slide_layouts[6])
        if title:
            block(s, 0, 0, 0.22, 7.5, GREEN)  # the spine of a case file
            text(s, 0.8, 0.45, 11.8, 0.7, title, size=32, font=HEAD, bold=True)
        if lead:
            text(s, 0.8, 1.25, 11.6, 0.8, lead, size=20, colour=GREEN)
        if source:
            text(s, 0.8, 6.92, 11.0, 0.3, source, size=11, colour=SLATE)
        if title:
            text(s, 12.4, 6.92, 0.6, 0.3, str(len(self.p.slides)), size=11, colour=SLATE)
        s.notes_slide.notes_text_frame.text = notes
        return s


# ------------------------------------------------------------------ data from the build

def ner_numbers() -> dict:
    report = json.loads((ROOT / "docs/reports/ner_eval.json").read_text(encoding="utf-8"))
    con = sqlite3.connect(ROOT / "data/build/entities.db")
    n_entities = con.execute("SELECT COUNT(*) FROM entities").fetchone()[0]
    n_judgments = con.execute("SELECT COUNT(DISTINCT judgment_id) FROM entities").fetchone()[0]
    n_links = con.execute("SELECT COUNT(*) FROM links").fetchone()[0]
    con.close()
    return {"test": report["test"], "entities": n_entities, "judgments": n_judgments,
            "links": n_links}


def example(shortest=170, longest=300):
    """A real sentence from a tribunal judgment with the entities the model found in it:
    the one among the first 600 with the most kinds of entity and no broken characters."""
    corpus = sqlite3.connect(ROOT / "data/build/corpus.db")
    ents = sqlite3.connect(ROOT / "data/build/entities.db")
    best = None
    rows = corpus.execute("SELECT id, full_text FROM judgments WHERE source = 'fst' "
                          "ORDER BY id LIMIT 600").fetchall()
    for jid, full in rows:
        found = ents.execute("SELECT type, text FROM entities WHERE judgment_id = ?",
                             (jid,)).fetchall()
        for sentence in sentences(full):
            if not (shortest <= len(sentence) <= longest and CLEAN.fullmatch(sentence)
                    and not PERSONAL.search(sentence)):
                continue
            here = [(k, v) for k, v in found if len(v) > 4 and v in sentence]
            kinds = [kind for _, kind in marked(sentence, here)[1]]  # as they will show
            plain = {"person", "organisation", "date", "legal reference"}
            score = (len(plain & set(kinds)), len(set(kinds)), len(kinds), -len(sentence))
            if best is None or score > best[0]:
                best = (score, sentence, here)
    corpus.close()
    ents.close()
    return best[1], best[2]


LABEL = {"PERSON": "person", "ORG": "organisation", "LOCATION": "place", "DATE": "date",
         "CASE_NUMBER": "case number", "LOWER_CASE_NUMBER": "lower case number",
         "APPEALED_COURT": "court appealed from", "LEGAL_REF": "legal reference",
         "CASE_CITED": "case cited", "COURT_CITED": "court cited", "MONEY": "amount",
         "RESPONDENT": "respondent", "FIR_NUMBER": "FIR number"}


def marked(context, found):
    """The sentence as runs, the entity spans highlighted; and the types that appear."""
    spans = []
    for kind, value in sorted(found, key=lambda f: -len(f[1])):
        at = context.find(value)
        if at >= 0 and not any(a < at + len(value) and at < b for a, b, _ in spans):
            spans.append((at, at + len(value), kind))
    runs, done = [], 0
    for a, b, _ in sorted(spans):
        runs += [(context[done:a], {}), (context[a:b], {"mark": True})]
        done = b
    runs.append((context[done:], {}))
    return [r for r in runs if r[0]], [(context[a:b], LABEL[k]) for a, b, k in sorted(spans)]


# ------------------------------------------------------------------ slides

def build():
    d = Deck()
    ner = ner_numbers()
    f1 = ner["test"]["overall"]
    context, found = example()
    runs, tagged = marked(context, found)

    s = d.slide(None, notes="Introduce the team and the idea: legal research that never leaves "
                "the firm's machines. The sentence on the right is real output of our entity "
                "model. Timing for 15 minutes: problem and questions 1 to 3 (4 min), objectives "
                "and architecture (3), results and RLM (3), cluster and security (3), demo (2).")
    block(s, 0, 0, 7.3, 7.5, GREEN)
    text(s, 0.8, 0.8, 6.0, 0.4, "FYDP mid defence, 18 December 2026", size=16, colour=WHITE)
    text(s, 0.8, 1.6, 5.9, 2.8, "Secure, offline AI for legal research and case workflow",
         size=42, font=HEAD, bold=True, colour=WHITE, line=1.0)
    text(s, 0.8, 4.5, 5.9, 0.8, "For appeals before the Federal Service Tribunal, run entirely "
         "on the firm's own computers.", size=18, colour=WHITE)
    text(s, 0.8, 5.75, 6.2, 1.4,
         "Muhammad Arshyan 462685, Abdul Moiz 464853, Muhammad Hamdan Ishfaq 455881",
         "Advisor Dr. Arham Muslim, co-advisor Dr. Adnan Rashid",
         "BS Data Science, batch 2023, SEECS, NUST", size=12, colour=WHITE, space=3)
    text(s, 8.0, 1.6, 4.6, 4.6, runs, size=22, font=HEAD, line=1.3)
    text(s, 8.0, 6.4, 4.6, 0.5, "From a tribunal judgment: what the system marked in one "
         "sentence.", size=12, colour=SLATE)


    s = d.slide("The problem and what we set out to build",
                "Service appeals turn on a few statutes and thousands of earlier judgments. "
                "Finding the one that decided a similar case is reading, not searching.",
                notes="Open here after the title. The problem in one breath: a small firm "
                "preparing a service appeal must find the rules and the earlier tribunal "
                "judgments that applied them, and today does it by hand. Online AI tools "
                "cannot take the appeal file (next three slides), and no tool is built on "
                "Pakistani service-tribunal law. Then the six objectives from the proposal; "
                "the status of each comes later in the deck.")
    table(s, 0.8, 2.45, [3.4, 8.2], [
        ["Proposal objective", "What it delivers"],
        ["1  Data pipeline", "Judgments and statutes collected, cleaned and linked in one corpus"],
        ["2  Structuring", "Each judgment split into parts, arguments, points, treatment and "
         "entities"],
        ["3  Graph retriever", "Search over a legal graph whose every link has a source"],
        ["4  Reasoning on a cluster", "Long files read in parts by several laptops"],
        ["5  Case workflow", "Hearings, remarks and reminders, with research prepared"],
        ["6  Evaluation", "Every claim measured on judgments the system has not seen"],
    ], size=16, row_h=0.56)

    s = d.slide("“Who is this for?”", "Small law firms that take service appeals to the "
                "Federal Service Tribunal.",
                notes="Committee question 1. Small firms handling service law. "
                "Service law first because one forum gives a defined body of "
                "law and a measurable answer key.")
    for i, (head, body) in enumerate([
            ("Users", "Firms of two to ten lawyers: no research staff and no budget for paid "
             "databases, but the same hearing dates as large firms."),
            ("The work", "Find the rules and similar judgments, see how each side argued, and "
             "prepare for what the bench asked at the last hearing.")]):
        y = 2.5 + i * 1.6
        block(s, 0.8, y, 11.7, 0.02, RULE)
        text(s, 0.8, y + 0.25, 2.8, 0.6, head, size=22, font=HEAD, bold=True, colour=GREEN)
        text(s, 3.8, y + 0.25, 8.5, 0.9, body, size=19)

    s = d.slide("“Aren’t these cases public anyway?”",
                "The tribunal’s judgment is published. The appeal file is not.",
                source="Service Tribunals Act 1973; Service Tribunals (Procedure) Rules 1974, "
                "S.R.O. 1199(I)/74; LJCP judicial statistics, January to June 2024",
                notes="Committee question 2. STA 1973 s.5(2): the Tribunal is deemed a civil "
                "court for deciding appeals. Rule 27: supply of copies to, and inspection of "
                "record by, parties. Rule 21: certified copies of the order to the parties, "
                "Secretary Establishment Division and Solicitor Law Division. Nothing opens the "
                "appeal file to the public. LJCP publishes pendency only: 2,221,512 on 30 June "
                "2024; no body publishes how many hearings the public attends.")
    table(s, 0.8, 2.2, [4.0, 7.7], [
        ["Source", "What it says"],
        ["Service Tribunals Act 1973, s.5(2)",
         "The Tribunal is a civil court, with CPC powers, for deciding appeals"],
        ["Procedure Rules 1974, r.27",
         "Copies and inspection of the record are for the parties to the case"],
        ["Procedure Rules 1974, r.21",
         "The signed order goes to the parties, the Establishment and Law Divisions"],
        ["The Act and Rules in full",
         "No provision gives the public the appeal, the reply or the inquiry record"],
    ], size=17, row_h=0.62)
    text(s, 0.8, 5.65, 11.6, 0.9, "What our system reads: the memorandum of appeal, the "
         "department’s reply, the inquiry record and the lawyer’s notes. None is public.",
         size=19)

    s = d.slide("“Why not upload the files to an online AI model?”",
                "Privilege and data rules keep the file on the firm’s machines.",
                source="Qanun-e-Shahadat Order 1984, Art. 9; MoITT Cloud First Policy 2022; "
                "NJPMC guidelines on AI in judicial institutions, 29 April 2026",
                notes="Committee question 3. Privilege (QSO Art. 9). For a government client, "
                "the Cloud First Policy lets only open and public data be processed abroad. "
                "NJPMC guidelines make privacy a core principle. Ishfaq Ahmed v. Mushtaq Ahmed "
                "(PLD 2025 SC 582): AI may assist but not decide. The data protection bill is "
                "not law. The 74% is our long-file test: claims of the model alone that cited a "
                "source it was never given.")
    table(s, 0.8, 2.2, [2.6, 5.9], [
        ["Rule", "What it means here"],
        ["Client privilege", "An advocate may not disclose client communications without "
         "express consent"],
        ["Government data", "Only open and public data may be processed outside Pakistan"],
        ["Judiciary’s AI guidelines", "Protect confidential court records; prefer locally "
         "developed systems"],
        ["No data protection law", "A client has no remedy if a provider misuses the data"],
    ], size=16, row_h=0.72)
    text(s, 9.8, 2.2, 2.8, 1.2, "74%", size=80, font=HEAD, bold=True, colour=GREEN)
    text(s, 9.8, 3.7, 2.7, 1.8, "Online models also invent law: this share of the model’s own "
         "claims cited a source it was never given, on 100 long case files.", size=16,
         colour=SLATE)


    s = d.slide("Market analysis: what exists today",
                "Cloud tools for large firms, web tools for Pakistani law, and none that runs "
                "on the firm's own machines for this forum.",
                source="Public vendor descriptions and the Stanford CodeX Legal Tech Index; we "
                "did not test these tools. Study: Magesh et al., J. Empirical Legal Studies "
                "2025, arXiv:2405.20362",
                notes="Be careful with claims: the first two rows are from public descriptions, "
                "not our tests, so say 'not stated' where we do not know. The one measured fact "
                "is the Stanford study: leading commercial legal research tools gave wrong or "
                "unsupported answers in 17 to 33 percent of queries. Prices are per seat and "
                "mostly not published, so we do not quote any. Our position: small firms, one "
                "forum, nothing leaves the building, every claim checked against a retrieved "
                "source.")
    table(s, 0.8, 2.15, [2.9, 2.0, 2.2, 2.0, 2.0, 1.1], [
        ["", "Runs on the firm's PCs", "Pakistani service law", "Reads the lawyer's file",
         "Checks each citation", "Hearing follow-up"],
        ["Global tools: CoCounsel, Lexis+ AI, Vincent, Harvey", "No: cloud", "Not their focus",
         "Yes, by upload", "Study: 17 to 33% wrong", "No"],
        ["Pakistani AI tools: QanoonAI, PakLegalAI, DigiLawyer, others", "Not stated",
         "Case law and statutes", "Not stated", "Not stated", "Not stated"],
        ["This project", "Yes, offline", "FST, referred cases, Supreme Court", "Yes",
         "Removed if unsupported", "Yes"],
    ], size=14, row_h=0.95)
    text(s, 0.8, 6.1, 11.7, 0.7, "Our niche: a small firm, one forum, privileged files that "
         "cannot leave the office.", size=19, colour=GREEN)

    s = d.slide("Literature review: what we built on, and the gap",
                "Retrieval and recursion are established; a checked, offline system for "
                "Pakistani service law is not.",
                source="docs/LITERATURE_REVIEW.md: 37 references; numbers in brackets are its "
                "reference numbers",
                notes="Four lines of work. Retrieval-augmented generation [1] and graph "
                "retrieval [6, 7, 8]: we use a graph, but one whose edges come from record "
                "fields and the judgment's own text, not from a model. Recursive language "
                "models [25, 26]: we copy the pattern but fix its steps, because the free-form "
                "version failed on an 8B model. Legal hallucination [33, 34]: why every claim "
                "is checked. Local inference [28, 29]: llama.cpp and Qwen3. The gap table is "
                "section 9 of the review.")
    cols = [("What we built on", ["Retrieval-augmented generation [1]",
                                  "Graph RAG and HippoRAG [6, 8]",
                                  "Recursive language models [25]",
                                  "Qwen3 on llama.cpp [28, 29]"]),
            ("What the research warns", ["Long inputs are used badly [2, 24]",
                                         "Legal tools still invent law: 17 to 33% [33, 34]",
                                         "Citations must be scored, not trusted [35, 36]"]),
            ("What was missing", ["Pakistani NLP: Urdu QA, entities in civil judgments [17, 19]",
                                  "No graph joining statutes and tribunal decisions",
                                  "No offline, checked tool for one forum"])]
    for i, (head, items) in enumerate(cols):
        x = 0.8 + i * 4.0
        block(s, x, 2.25, 3.8, 4.35, PALE)
        text(s, x + 0.25, 2.45, 3.3, 0.5, head, size=21, font=HEAD, bold=True, colour=GREEN)
        text(s, x + 0.25, 3.15, 3.3, 3.3, *items, size=16, space=12)

    s = d.slide("Approach and methodology",
                "Build one layer, measure it on judgments the system has not seen, keep what "
                "the numbers support.",
                source="docs/DECISIONS.md (14 decisions); docs/reports/",
                notes="SDS section 2: object-oriented design with data pipelines as plain "
                "functions; incremental, iterative process. The method that matters is the "
                "test: leave-one-out. We hide a judgment from search, ask about its facts, and "
                "check whether the answer cites the provisions the tribunal actually applied. "
                "Same model, prompt, source budget and checker for every setup. The four "
                "rows are real decisions the numbers made, not decorations.")
    for i, (head, body) in enumerate([
            ("Build", "One layer: corpus, graph, retrieval, brief, router, RLM, workflow"),
            ("Measure", "100 random judgments hidden from search; same model and checker"),
            ("Decide", "Keep what the numbers support; drop or demote the rest"),
            ("Record", "Each decision, with its evidence, in DECISIONS.md")]):
        x = 0.8 + i * 2.95
        block(s, x, 2.25, 2.75, 1.75, PALE)
        text(s, x + 0.2, 2.4, 2.4, 0.5, f"{i + 1}  {head}", size=22, font=HEAD, bold=True,
             colour=GREEN)
        text(s, x + 0.2, 2.95, 2.4, 1.0, body, size=15)
    table(s, 0.8, 4.3, [3.4, 5.2, 3.0], [
        ["What we tried", "What it measured", "Decision"],
        ["Free-form recursive model", "0.106 correct provisions on long files",
         "Replaced by fixed steps (0.631)"],
        ["Plain retrieval, then graph", "0.547, then 0.642 on long files", "Graph is the default"],
        ["Entity links in ranking", "Recall 0.677 to 0.660", "Kept for reading, not ranking"],
        ["More model time (deep research)", "No gain in recall", "An experiment, off by default"],
    ], size=14, row_h=0.46)

    s = d.slide("Timeline: what was done, and what comes next",
                "About four weeks of recorded work so far; the plan after the mid defence "
                "is an estimate.",
                source="Dates are those of the repository's commits (git log); 14 and 15 "
                "December are from file dates, not yet committed",
                notes="Do not claim more than the record shows. The repository's first commit "
                "is 20 November 2026 and the last commit is 13 December; the work of 14 and 15 "
                "December is on the laptops and not yet committed. The plan: logins and TLS "
                "first because the committee's security question exposed them, then retrieval "
                "round two and the claim-support check, then lawyer review and the final "
                "measurements, then packaging. The 53 working days in the implementation plan "
                "are an estimate for one person; three people work in parallel.")
    table(s, 0.8, 2.1, [1.9, 7.2, 2.5], [
        ["When", "What was done", "Evidence"],
        ["20 to 24 Nov", "Judgment parser and 2,176 FST judgments; statutes; corpus; keyword, "
         "embedding and graph search; baseline brief; first SRS, SDS, test plan; job queue and "
         "first recursive model", "Commits 20 to 24 Nov"],
        ["4 to 7 Dec", "All three collections (24,113 judgments); one ingestion pipeline; "
         "hub, trusted devices and remote worker", "Commits 4 to 7 Dec"],
        ["10 to 13 Dec", "Router and split questions; case workflow; structured RLM; "
         "arguments and treatment; graph against plain RAG; browser app; deck",
         "Commits 10 to 13 Dec"],
        ["14 to 15 Dec", "Named-entity model; upload; reminders; master and standby failover "
         "on two laptops; SRS, SDS on the SEECS templates", "Reports, tests, video"],
    ], size=13, row_h=0.62)
    for i, (when, what) in enumerate([
            ("Weeks 1 to 3", "Logins, per-case access, TLS, etcd login"),
            ("Weeks 3 to 6", "Reranker, search round two, claim-support check"),
            ("Weeks 6 to 9", "Lawyer review, final tests on the full corpus"),
            ("Weeks 9 to 11", "Installers, guides, backup, final report")]):
        x = 0.8 + i * 2.95
        block(s, x, 5.55, 2.75, 1.25, PALE)
        text(s, x + 0.15, 5.62, 2.5, 0.35, when, size=14, font=HEAD, bold=True, colour=GREEN)
        text(s, x + 0.15, 6.0, 2.5, 0.8, what, size=12)

    s = d.slide("Where each objective stands", "All six have working code. What is still "
                "open is in the last column.",
                notes="Be candid. Objective 2: sections, arguments, points and treatment are "
                "rule-based (hand check of 60 labels: treatment 29/30, side 22/30); entities come "
                "from a trained model. Objective 4 has run on two laptops. Objective 6 has no "
                "lawyer review yet.")
    table(s, 0.8, 2.2, [3.1, 5.2, 3.4], [
        ["Proposal objective", "Built", "Still open"],
        ["1  Data pipeline", "24,113 judgments, 473 provisions, 453 amendments", "New sources"],
        ["2  Structuring", "Sections, arguments, points, treatment, named entities",
         "Entity check on tribunal text"],
        ["3  Graph retriever", "Graph of record links and entity links; recall@10 0.24 to 0.69",
         "Reranking"],
        ["4  Reasoning on a cluster", "Router, structured RLM, hub, trusted workers, failover "
         "run on two laptops", "Third node, TLS"],
        ["5  Case workflow", "Hearings, reminders, remarks, analysis, PDF upload",
         "Logins, OCR"],
        ["6  Evaluation", "100-judgment tests, entity scores", "Lawyer review"],
    ], size=16, row_h=0.6)

    s = d.slide("How it works", "Search a legal graph, route by question, check every citation.",
                notes="Top to bottom. The graph has two kinds of link: from the record fields of "
                "judgments, and from named entities in their text. The router is rule-based. "
                "Every answer goes through the citation check. SDS 3.1.")
    s.shapes.add_picture(str(FIG / "architecture.png"), Inches(2.45), Inches(1.95),
                         height=Inches(4.95))

    s = d.slide("“Where is named-entity extraction?”",
                f"A model trained on annotated Pakistani judgments now reads every judgment: "
                f"{ner['entities']:,} entities in {ner['judgments']:,} judgments.",
                source="Zenodo 21671415 (CC BY 4.0): 214 annotated Supreme Court judgments. "
                "Scores: exact span and type on the authors’ held-out test split.",
                notes="The committee's comment on Objectives 2 and 3. Model: RoBERTa-base token "
                "classifier, trained on our laptop. Scores are exact matches on Supreme Court "
                "judgments it never saw; on tribunal judgments accuracy is assumed similar and "
                "not yet hand-annotated. Each entity keeps its sentence, shown in the app. The "
                "sentence on this slide is real output.")
    text(s, 0.8, 2.3, 6.3, 2.7, runs, size=20, font=HEAD, line=1.3)
    text(s, 0.8, 5.15, 6.3, 1.6, *[[(value, {"mark": True}), (f"  {kind}", {"colour": SLATE})]
                                    for value, kind in tagged[:5]], size=13, space=3)
    keys = [k for k in ("PERSON", "ORG", "DATE", "LEGAL_REF", "CASE_CITED", "CASE_NUMBER",
                        "LOCATION") if ner["test"]["types"].get(k, {}).get("support", 0) >= 40]
    table(s, 7.7, 2.3, [2.6, 0.9, 0.9], [["Entity type", "F1", "In test"]] + [
        [LABEL[k].capitalize(), f"{ner['test']['types'][k]['f1']:.2f}",
         f"{ner['test']['types'][k]['support']:,}"] for k in keys[:6]] + [
        ["All types", f"{f1['f1']:.2f}", f"{f1['support']:,}"]], size=15, row_h=0.47)

    effect = json.loads((ROOT / "docs/reports/retrieval_entities.json")
                        .read_text(encoding="utf-8"))
    s = d.slide("The entities are part of the graph",
                f"{ner['links']:,} links from judgment text, kept apart from the links taken "
                "from record fields.",
                source="Leave-one-out retrieval, docs/reports/retrieval_entities.json",
                notes="Objective 3. Entity edges have their own names so each can be checked and "
                "measured. " + effect["note"])
    s.shapes.add_picture(str(FIG / "graph_schema.png"), Inches(0.8), Inches(2.05),
                         width=Inches(7.6))
    table(s, 8.8, 2.3, [2.3, 1.5], [["Retrieval with", "Recall@10"]] + [
        [row["setup"], f"{row['recall10']:.3f}"] for row in effect["rows"]], size=15, row_h=0.6)
    text(s, 8.8, 5.6, 3.8, 1.3, effect["verdict"], size=15)

    s = d.slide("Our pipeline finds more of the law the tribunal applied",
                "Share of the provisions the tribunal applied that the answer cites. The judgment "
                "is hidden from search.", source="100 random FST judgments, Qwen3-8B, one "
                "RTX 4050; docs/reports/long_inputs.md, graphrag_vs_vanilla.md",
                notes="Same model, prompt, source budget and checker for every pipeline. Claims "
                "removed for citing unseen sources on long files: model alone 73.9%, plain RAG "
                "16.2%, graph RAG with RLM 16.3%. Time per answer 50, 53 and 95 s. Graph RAG with "
                "one call scores 0.642 on long files; the RLM ties it.")
    for i, (title, cats, vals) in enumerate([
            ("Long case files", ["Model alone", "Plain RAG", "Graph RAG", "Graph RAG + RLM"],
             [0.395, 0.547, 0.642, 0.631]),
            ("Short questions", ["Model alone", "Plain RAG", "Graph RAG"],
             [0.075, 0.167, 0.421])]):
        data = CategoryChartData()
        data.categories = cats
        data.add_series("provisions cited", vals)
        x = 0.8 + i * 6.0
        text(s, x, 2.35, 5.4, 0.4, title, size=20, font=HEAD, bold=True)
        chart = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(x), Inches(2.9),
                                   Inches(5.6), Inches(3.6), data).chart
        chart.has_legend = False
        chart.has_title = False
        chart.font.name, chart.font.size = BODY, Pt(15)
        axis = chart.value_axis
        axis.visible, axis.has_major_gridlines = False, False
        axis.minimum_scale, axis.maximum_scale = 0, 0.75
        chart.category_axis.reverse_order = True
        chart.category_axis.format.line.color.rgb = RULE
        plot = chart.plots[0]
        plot.gap_width = 45
        plot.has_data_labels = True
        plot.data_labels.number_format = "0.000"
        plot.data_labels.number_format_is_linked = False
        plot.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
        series = plot.series[0]
        for n in range(len(vals)):
            point = series.points[n].format.fill
            point.solid()
            point.fore_color.rgb = GREEN if n >= 2 else RGBColor(0xA9, 0xB7, 0xB6)

    s = d.slide("“Why use an RLM, and where does it help?”",
                "It reads a case file that is too long for one call, one part at a time.",
                source="docs/reports/long_inputs.md",
                notes="Committee question 5. The model holds about 12,000 tokens; a case file can "
                "pass 100,000 characters. The free-form RLM failed with an 8B model (0.106), so "
                "we fixed its steps (0.631). Against plain RAG: better on 26 files, worse on 10. "
                "It ties graph RAG with one call and is slightly ahead on the longest files "
                "(0.619 against 0.602, not significant). About twice the time, so the router "
                "uses it only for long files.")
    for i, (head, body) in enumerate([
            ("Split", "The file is cut into parts"), ("Read", "Each part is its own job"),
            ("Search", "Each issue found is searched in the graph"),
            ("Write", "One call writes the cited brief")]):
        x = 0.8 + i * 2.95
        block(s, x, 2.4, 2.75, 1.9, PALE)
        text(s, x + 0.2, 2.6, 2.4, 0.5, f"{i + 1}  {head}", size=22, font=HEAD, bold=True,
             colour=GREEN)
        text(s, x + 0.2, 3.2, 2.35, 1.0, body, size=17)
    table(s, 0.8, 4.7, [5.0, 3.0], [
        ["Long case files", "Correct provisions"],
        ["Free-form RLM, 8B model", "0.106"], ["Plain RAG", "0.547"],
        ["Structured RLM (ours)", "0.631"]], size=16, row_h=0.48)
    text(s, 9.2, 4.8, 3.4, 1.8, "Cost: 95 s against 53 s for one call. Every part of the file "
         "is read, not just its first pages.", size=17)

    s = d.slide("“Would this work on three PCs?”",
                "It now runs on two real laptops, and the standby takes over when the master "
                "is killed.",
                source="docs/HA.md; tests/test_ha.py, test_hub.py, test_queue.py. Run by hand on "
                "15 December: this laptop (RTX 4050) and a Windows laptop (RTX 3050, 4 GB)",
                notes="Committee question 4, answered with a run, not a plan. Facts: one "
                "two-part question was split, one part on each laptop, and finished; the "
                "second laptop is slower (about 8 tokens a second on a 4 GB card), so there is "
                "no speed-up to claim. Failover: etcd decides the master with a 15-second "
                "lease. A clean stop hands over in about 1 second; killing the master took 16 "
                "to 18 seconds; the worker followed both moves. We found and fixed two faults "
                "in the rehearsal: an old master app left running after its supervisor died, "
                "and a standby with an empty copy taking over and overwriting the device list. "
                "Limits: with two laptops, etcd runs three members and two sit on the standby; "
                "if the standby laptop dies, the master steps down. etcd has no login or TLS "
                "yet. Three PCs is the design target.")
    s.shapes.add_picture(str(FIG / "deployment.png"), Inches(0.8), Inches(2.1),
                         width=Inches(6.2))
    table(s, 7.4, 2.15, [3.3, 2.0], [
        ["Rehearsal on two laptops", "Result"],
        ["Two-part question, one part each", "Both parts done"],
        ["Master stopped cleanly", "Standby serves in 1 s"],
        ["Master killed (crash)", "Standby serves in 16 to 18 s"],
        ["Worker laptop follows the master", "Yes, both times"],
        ["Old master app left running", "Fixed, tested"],
    ], size=14, row_h=0.5)
    text(s, 7.4, 5.35, 5.2, 1.5, "A PC joins only with its own token. A standby takes over only "
         "after it holds a copy of the case store. The second laptop is slower, so we claim "
         "no speed-up.", size=15, colour=SLATE)

    s = d.slide("“What security features does it have?”",
                "Security is built into each layer, not assumed from being offline.",
                source="tests/test_hub.py, test_queue.py, test_webapp.py",
                notes="Committee question 6. Open gaps said plainly: the hub speaks HTTP on the "
                "office network, so TLS is the first FYDP-II item, with logins, per-case access, "
                "encryption at rest and an audit log.")
    table(s, 0.8, 2.05, [2.5, 7.3, 1.9], [
        ["Control", "What it does", "Status"],
        ["Device tokens", "One token per PC, stored as a hash, bound to an address range, "
         "revocable", "Built, tested"],
        ["Job ownership", "A PC can answer only the jobs it leased", "Built, tested"],
        ["Local-only app", "Refuses other host names, form posts and cross-site requests",
         "Built, tested"],
        ["Safe display", "Model output is shown as text, never run as code", "Built, tested"],
        ["Injection guard", "Case papers reach the model marked as data", "Built"],
        ["Citation check", "Claims citing a source that was not retrieved are removed",
         "Built, tested"],
        ["Logins and access", "Each case visible only to its lawyers; audit log", "FYDP-II"],
        ["Encryption", "TLS between PCs, etcd login (plain HTTP today); encrypted case "
         "store", "FYDP-II"],
    ], size=15, row_h=0.5)


    s = d.slide("Testing preparedness",
                "Every requirement has a test case; most are automated, and what is not yet "
                "tested is listed.",
                source="docs/TEST_PLAN.md; docs/reports/",
                notes="Show the test plan's traceability matrix if asked: 49 functional and 19 "
                "non-functional requirements, 66 test cases. 264 tests run without the model; "
                "one needs a live model server. Evaluations are on 100 random judgments, 2,000 "
                "retrieval queries and 97 multi-part prompts. Hand checks: 60 structure labels, "
                "treatment 97 percent and argument side 73 percent. Failover and the walk-through "
                "were run by hand. Be explicit about the gaps: no lawyer-graded answers, no "
                "several-user load test, no automated browser test.")
    table(s, 0.8, 2.1, [3.0, 6.1, 2.6], [
        ["Level", "What it checks", "State"],
        ["Automated tests", "Data parsing, search, router, queue, hub, app security, entities, "
         "failover; lint and tests on every push", "264 pass"],
        ["Requirement tests", "49 functional and 19 non-functional requirements traced to test "
         "cases", "66 cases, 50 passing, 16 planned"],
        ["Measured on held-out data", "Search recall, answer quality, entities, multi-part "
         "questions", "100 judgments; 2,000 queries"],
        ["Hand checks", "60 structure labels; two-laptop failover; recorded walk-through",
         "Done"],
        ["Not yet", "Answers graded by lawyers; several users at once; automated browser "
         "test", "Planned"],
    ], size=14, row_h=0.72)

    s = d.slide("What is left, and what could go wrong",
                "The core is built; the rest is access control, search quality and review by "
                "lawyers.",
                source="docs/IMPLEMENTATION_PLAN.md, section 3A and 5",
                notes="Close the slides here, then go to the demo. The risks are the honest "
                "ones: an 8B model on a 6 GB card tends to cite the same handful of provisions "
                "however much it is given, so search quality matters more than reasoning; "
                "nobody practising has graded the answers; and each source's terms must be "
                "recorded and respected.")
    table(s, 0.8, 2.1, [4.4, 7.3], [
        ["Risk", "What we will do"],
        ["A small model cites the same few provisions", "Better search and reranking; test a "
         "larger model with CPU offload"],
        ["No lawyer has graded the answers", "Ask practising service-law lawyers to review a "
         "sample; report their score"],
        ["Access control and TLS are not built", "First item after the mid defence; every "
         "endpoint tested against another user"],
        ["Data sources and their terms", "Record each source's terms; use only what is "
         "permitted and say so"],
        ["Two laptops cannot prove fault tolerance", "A third node for etcd; repeat the "
         "rehearsal"],
    ], size=14, row_h=0.7)

    s = d.slide("What you can see working today", "One command starts it: scripts/demo.sh",
                source="Recorded walk-through: docs/demo/mvp_demo.mp4",
                notes="Switch to the live app (docs/DEMO.md), recorded walk-through as backup. "
                "Ask the inquiry question, open a cited judgment and show its entities and "
                "treatment, then the A. Khan sample case: generate the analysis from the bench "
                "remarks, and show jobs by worker on the Cluster page.")
    for i, step in enumerate([
            "Ask a question; every claim shows its source",
            "Open a cited judgment: arguments, points, named entities, later treatment",
            "Upload case papers as PDF or Word",
            "Turn the judge’s remarks into a cited analysis; see the reminder",
            "Watch a second laptop take jobs; stop the master and see the standby serve"]):
        y = 2.1 + i * 0.66
        block(s, 0.8, y, 7.6, 0.02, RULE)
        text(s, 0.8, y + 0.16, 7.6, 0.5, step, size=18)
    block(s, 9.0, 2.1, 3.6, 3.4, PALE)
    text(s, 9.3, 2.35, 3.1, 0.5, "Next", size=24, font=HEAD, bold=True, colour=GREEN)
    text(s, 9.3, 3.0, 3.1, 2.4, "Logins and TLS", "Lawyer review", "Better search",
         "A third node for failover", size=18, space=10)

    d.p.save(OUT)
    subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", str(OUT.parent),
                    str(OUT)], check=True, capture_output=True, timeout=300)
    print(OUT)


if __name__ == "__main__":
    build()
