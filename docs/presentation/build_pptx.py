"""Builds the FYDP mid-defense deck as a native .pptx (python-pptx)."""
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION

OUT = "/tmp/claude-1000/s/002888450227/scratchpad/pptx/FYDP_Mid_Defense.pptx"
SHOT = "/tmp/claude-1000/s/002888450227/scratchpad/shots/cite.png"

def rgb(h): return RGBColor.from_string(h)
INK, BODY, MUTED = "1F2328", "2E3338", "5F6670"
ACCENT, ACCENT_TINT = "9B2C22", "F7ECEA"
TINT, RULE, BAR = "F3F4F5", "D9DCE0", "B9BFC6"
DARK, DARK_CARD, ON_DARK, ON_DARK_MUTED, ACCENT_DARK = "1F2328", "2C3138", "E9EBEE", "AEB4BC", "E9A193"
OK_FILL, OK_TEXT, PART_FILL, PART_TEXT, NEXT_FILL, NEXT_TEXT = "E3F0E6", "1F6B3A", "FBF0DA", "7A5200", "ECEEF1", "4A525C"
HEAD, BODYF = "Cambria", "Calibri"

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]
W = 13.333


def text(slide, x, y, w, h, paras, anchor="top", name=None):
    """paras: list of dicts {t|runs, size, bold, color, font, align, after, italic}"""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name: tb.name = name
    tf = tb.text_frame; tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE, "bottom": MSO_ANCHOR.BOTTOM}[anchor]
    for i, p in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}[p.get("align", "l")]
        if p.get("after") is not None: para.space_after = Pt(p["after"])
        if p.get("line"): para.line_spacing = p["line"]
        runs = p.get("runs") or [{"t": p["t"]}]
        for r in runs:
            run = para.add_run(); run.text = r["t"]
            f = run.font
            f.size = Pt(r.get("size", p.get("size", 16)))
            f.bold = r.get("bold", p.get("bold", False))
            f.italic = r.get("italic", p.get("italic", False))
            f.name = r.get("font", p.get("font", BODYF))
            f.color.rgb = rgb(r.get("color", p.get("color", BODY)))
    return tb


def box(slide, x, y, w, h, fill, line=None, shape=MSO_SHAPE.RECTANGLE, name=None):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if name: s.name = name
    s.fill.solid(); s.fill.fore_color.rgb = rgb(fill)
    if line: s.line.color.rgb = rgb(line); s.line.width = Pt(1)
    else: s.line.fill.background()
    s.shadow.inherit = False
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE: s.adjustments[0] = 0.06
    return s


def circle(slide, x, y, n, d=0.46, fill=ACCENT, color="FFFFFF"):
    s = box(slide, x, y, d, d, fill, shape=MSO_SHAPE.OVAL, name=f"Marker {n}")
    tf = s.text_frame; tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); r.text = str(n); r.font.size = Pt(16); r.font.bold = True; r.font.name = BODYF; r.font.color.rgb = rgb(color)
    return s


def frame(slide, kicker, title, num, source="", dark=False):
    bg = slide.background.fill; bg.solid(); bg.fore_color.rgb = rgb(DARK if dark else "FFFFFF")
    text(slide, 0.6, 0.42, 12.1, 0.3, [{"t": kicker, "size": 13, "bold": True, "color": ACCENT_DARK if dark else ACCENT}], name="Kicker")
    text(slide, 0.6, 0.72, 12.1, 0.75, [{"t": title, "size": 32, "bold": True, "font": HEAD, "color": "FFFFFF" if dark else INK}], name="Title")
    fc = ON_DARK_MUTED if dark else MUTED
    if source: text(slide, 0.6, 6.95, 11.0, 0.3, [{"t": source, "size": 10, "color": fc}], name="Source")
    text(slide, 12.13, 6.95, 0.6, 0.3, [{"t": str(num), "size": 10, "color": fc, "align": "r"}], name="Slide number")


def notes(slide, t): slide.notes_slide.notes_text_frame.text = t


def table(slide, x, y, w, rows, widths, size=14, status_col=None, row_h=0.42, dark=False):
    nr, nc = len(rows), len(rows[0])
    gt = slide.shapes.add_table(nr, nc, Inches(x), Inches(y), Inches(w), Inches(row_h * nr))
    t = gt.table
    for i, cw in enumerate(widths): t.columns[i].width = Inches(cw)
    for r in range(nr):
        t.rows[r].height = Inches(row_h)
        for c in range(nc):
            cell = t.cell(r, c); val = rows[r][c]
            cell.margin_left = cell.margin_right = Inches(0.12); cell.margin_top = cell.margin_bottom = Inches(0.05)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            fill, color, bold = ("FFFFFF" if r % 2 else TINT), BODY, False
            if dark: fill, color = (DARK_CARD if r % 2 else "262B31"), ON_DARK
            if r == 0: fill, color, bold = (INK if not dark else "3A4048"), "FFFFFF", True
            if status_col is not None and c == status_col and r > 0:
                if val.startswith(("Done", "Built")): fill, color, bold = OK_FILL, OK_TEXT, True
                elif val.startswith(("Partly", "MVP")): fill, color, bold = PART_FILL, PART_TEXT, True
                else: fill, color, bold = NEXT_FILL, NEXT_TEXT, True
            cell.fill.solid(); cell.fill.fore_color.rgb = rgb(fill)
            tf = cell.text_frame; tf.word_wrap = True
            p = tf.paragraphs[0]; p.text = ""
            run = p.add_run(); run.text = val
            run.font.size = Pt(size); run.font.bold = bold or (c == 0 and r > 0); run.font.name = BODYF
            run.font.color.rgb = rgb(color if not (c == 0 and r > 0 and not dark and fill not in (OK_FILL, PART_FILL, NEXT_FILL)) else (INK if not dark else "FFFFFF"))
    return gt


def bar_chart(slide, x, y, w, h, cats, vals, title, highlight, kind=XL_CHART_TYPE.BAR_CLUSTERED, fmt='0.000', maxv=None):
    cd = CategoryChartData(); cd.categories = cats; cd.add_series("Score", vals)
    gf = slide.shapes.add_chart(kind, Inches(x), Inches(y), Inches(w), Inches(h), cd)
    ch = gf.chart
    ch.has_title = True; ch.chart_title.text_frame.text = title
    tp = ch.chart_title.text_frame.paragraphs[0]; tp.runs[0].font.size = Pt(15); tp.runs[0].font.bold = True
    tp.runs[0].font.name = BODYF; tp.runs[0].font.color.rgb = rgb(INK)
    ch.has_legend = False
    plot = ch.plots[0]; plot.gap_width = 60
    plot.has_data_labels = True; dl = plot.data_labels
    dl.number_format = fmt; dl.number_format_is_linked = False; dl.position = XL_LABEL_POSITION.OUTSIDE_END
    dl.font.size = Pt(14); dl.font.name = BODYF; dl.font.color.rgb = rgb(INK); dl.font.bold = True
    ser = plot.series[0]
    for i in range(len(vals)):
        pt = ser.points[i]; pt.format.fill.solid(); pt.format.fill.fore_color.rgb = rgb(ACCENT if i == highlight else BAR)
    va = ch.value_axis; va.visible = False; va.has_major_gridlines = False
    va.minimum_scale = 0
    if maxv: va.maximum_scale = maxv
    ca = ch.category_axis; ca.tick_labels.font.size = Pt(14); ca.tick_labels.font.name = BODYF
    ca.tick_labels.font.color.rgb = rgb(BODY); ca.format.line.color.rgb = rgb(RULE); ca.has_major_gridlines = False
    return ch


# 1 · Cover ---------------------------------------------------------------
s = prs.slides.add_slide(BLANK)
s.background.fill.solid(); s.background.fill.fore_color.rgb = rgb(DARK)
text(s, 0.8, 0.9, 8.0, 0.35, [{"t": "FYDP Mid Defense  ·  18 December 2026", "size": 14, "bold": True, "color": ACCENT_DARK}])
text(s, 0.8, 1.4, 7.6, 2.2, [{"t": "Secure, offline AI for legal research and case workflow", "size": 40, "bold": True, "font": HEAD, "color": "FFFFFF", "line": 1.0}])
text(s, 0.8, 3.65, 7.2, 0.9, [{"t": "Research and hearing preparation for Federal Service Tribunal appeals, run entirely on the firm’s own computers.", "size": 18, "color": ON_DARK}])
for i, (big, small) in enumerate([("24,113", "judgments searchable offline"), ("0", "documents sent outside the office"), ("238", "automated tests passing")]):
    y = 1.35 + i * 1.45
    box(s, 9.2, y, 3.35, 1.2, DARK_CARD, shape=MSO_SHAPE.ROUNDED_RECTANGLE, name=f"Stat {i+1}")
    text(s, 9.45, y + 0.12, 3.0, 0.6, [{"t": big, "size": 32, "bold": True, "font": HEAD, "color": ACCENT_DARK}])
    text(s, 9.45, y + 0.74, 3.0, 0.35, [{"t": small, "size": 13, "color": ON_DARK}])
for i, (lab, lines) in enumerate([
        ("Team", ["Muhammad Arshyan (462685)", "Abdul Moiz (464853)", "Muhammad Hamdan Ishfaq (455881)"]),
        ("Advisors", ["Dr. Arham Muslim (Advisor)", "Dr. Adnan Rashid (Co-Advisor)"]),
        ("Programme", ["BS Data Science, Batch 2023", "SEECS, NUST, Islamabad"])]):
    x = 0.8 + i * 2.85
    text(s, x, 5.35, 2.75, 1.4, [{"t": lab, "size": 12, "bold": True, "color": ON_DARK_MUTED, "after": 4}] +
         [{"t": l, "size": 13, "color": "FFFFFF", "after": 2} for l in lines])
notes(s, "Introduce the team and the idea: legal research that never leaves the firm’s machines. Timing for 15 minutes: problem and committee questions 1–3 (4 min), objectives and architecture (3), results and RLM (3), cluster and security (3), demo and close (2).")

# 2 · Who it is for -------------------------------------------------------
s = prs.slides.add_slide(BLANK)
frame(s, "Committee question 1  ·  Who is this for?", "Small law firms that take service appeals to the FST", 2)
cards = [("Users", "Firms of two to ten lawyers. No research staff and no budget for paid databases, but the same hearing dates as large firms."),
         ("Field partner", "The legal wing of National Savings. Its Director Legal tells us what a lawyer needs before a hearing and reviews what we build."),
         ("The work it supports", "Find the rules and similar judgments, see how each side argued, and prepare for what the bench asked at the last hearing.")]
for i, (h, b) in enumerate(cards):
    x = 0.6 + i * 4.1
    box(s, x, 1.85, 3.8, 3.3, TINT, shape=MSO_SHAPE.ROUNDED_RECTANGLE, name=f"Card {i+1}")
    circle(s, x + 0.35, 2.2, i + 1)
    text(s, x + 0.35, 2.9, 3.1, 0.45, [{"t": h, "size": 20, "bold": True, "color": INK}])
    text(s, x + 0.35, 3.45, 3.1, 1.6, [{"t": b, "size": 15, "line": 1.1}])
box(s, 0.6, 5.5, 12.1, 1.0, ACCENT_TINT, shape=MSO_SHAPE.ROUNDED_RECTANGLE, name="Why service law")
text(s, 0.95, 5.5, 11.4, 1.0, [{"runs": [{"t": "Why service law first:  ", "bold": True, "color": ACCENT},
                                          {"t": "one forum, a defined body of law, and a measurable answer key (the provisions the tribunal applied)."}], "size": 16}], anchor="middle")
notes(s, "Committee question 1. Small firms handling service law. Development is guided by the National Savings legal wing. Service law first because one forum gives a defined body of law and a measurable answer key.")

# 3 · Are cases public? ---------------------------------------------------
s = prs.slides.add_slide(BLANK)
frame(s, "Committee question 2  ·  Aren’t these cases public anyway?", "The tribunal’s judgment is published; the appeal file is not", 3,
      "Sources: Service Tribunals Act 1973; Service Tribunals (Procedure) Rules 1974, S.R.O. 1199(I)/74 (ESTACODE 2021); LJCP judicial statistics, Jan–Jun 2024")
table(s, 0.6, 1.85, 7.7, [
    ["Source", "What it says"],
    ["Service Tribunals Act 1973, s.5(2)", "The Tribunal is a civil court, with CPC powers, for deciding appeals"],
    ["Procedure Rules 1974, r.27", "Copies of the record and inspection of it are for the parties to the case"],
    ["Procedure Rules 1974, r.21", "The signed order goes to the parties, the Establishment Division and the Law Division"],
    ["The Act and Rules in full", "No provision gives the public the appeal, the reply or the inquiry record"]],
    [2.9, 4.8], size=14, row_h=0.78)
box(s, 8.75, 1.85, 3.95, 2.15, TINT, shape=MSO_SHAPE.ROUNDED_RECTANGLE, name="Pending stat")
text(s, 9.05, 2.05, 3.4, 0.7, [{"t": "2,221,512", "size": 36, "bold": True, "font": HEAD, "color": ACCENT}])
text(s, 9.05, 2.8, 3.4, 1.1, [{"t": "cases pending in Pakistan on 30 June 2024. No body publishes how many hearings the public attends, for the FST or overall.", "size": 13}])
box(s, 8.75, 4.2, 3.95, 1.95, DARK, shape=MSO_SHAPE.ROUNDED_RECTANGLE, name="What we read")
text(s, 9.05, 4.4, 3.4, 1.6, [{"t": "What our system reads", "size": 16, "bold": True, "color": "FFFFFF", "after": 6},
                               {"t": "The memorandum of appeal, the department’s reply, the inquiry record and the lawyer’s notes. None of these is public.", "size": 13, "color": ON_DARK}])
notes(s, "Committee question 2. Facts from the official texts in our own corpus. STA 1973 s.5(2): the Tribunal is deemed a civil court for deciding appeals. Rule 27: instructions on supply of copies to, and inspection of record by, parties to the proceedings. Rule 21: certified copies of the order to the parties, Secretary Establishment Division and Solicitor Law Division. Nothing in the Act or Rules opens the appeal file to the public. No body publishes the share of hearings attended by the public; LJCP publishes pendency only: 2,221,512 on 30 June 2024 (347,173 superior courts, 1,815,783 district judiciary). Criminal courts: CrPC s.352 open court, with in-camera trials for sexual offences. Since July 2026 FST also hears by video link (E-Appeal Management System).")

# 4 · Why not online AI ---------------------------------------------------
s = prs.slides.add_slide(BLANK)
frame(s, "Committee question 3  ·  Why not upload the files to an online AI model?", "Privilege and data rules keep the file on the firm’s machines", 4,
      "Sources: Qanun-e-Shahadat Order 1984, Art. 9; MoITT Cloud First Policy 2022; NJPMC guidelines on AI in judicial institutions, 29 April 2026")
rules = [("Client privilege", "Qanun-e-Shahadat Order 1984, Art. 9: an advocate may not disclose client communications without express consent."),
         ("Government data", "Cloud First Policy 2022: only open and public data may be processed outside Pakistan. A department’s legal file is neither."),
         ("Judiciary’s AI guidelines", "National guidelines, 29 April 2026: protect confidential court records; prefer locally developed systems."),
         ("No data protection law", "The Personal Data Protection Bill is not enacted, so a client has no remedy if a provider misuses the data.")]
for i, (h, b) in enumerate(rules):
    y = 1.85 + i * 1.18
    circle(s, 0.6, y + 0.05, i + 1)
    text(s, 1.3, y, 7.0, 1.05, [{"t": h, "size": 17, "bold": True, "color": INK, "after": 2}, {"t": b, "size": 14}])
box(s, 8.95, 1.85, 3.75, 4.55, ACCENT, shape=MSO_SHAPE.ROUNDED_RECTANGLE, name="Invented law stat")
text(s, 9.3, 2.2, 3.1, 0.4, [{"t": "Online models also invent law", "size": 15, "bold": True, "color": "FFFFFF"}])
text(s, 9.3, 2.75, 3.1, 1.1, [{"t": "74%", "size": 60, "bold": True, "font": HEAD, "color": "FFFFFF"}])
text(s, 9.3, 4.05, 3.1, 2.1, [{"t": "of the plain model’s claims cited a source it was never given, on 100 long tribunal case files.", "size": 15, "color": "F6DEDA"}])
notes(s, "Committee question 3. Privilege (QSO Art. 9). For a government client such as National Savings, the Cloud First Policy classes data as open, public, restricted, sensitive, secret; only open and public may be processed abroad. NJPMC guidelines of 29 April 2026 make privacy and data security a core principle. The Supreme Court in Ishfaq Ahmed v. Mushtaq Ahmed (PLD 2025 SC 582) said AI may assist but not decide. The PDP Bill is still not law.")

# 5 · Objectives ----------------------------------------------------------
s = prs.slides.add_slide(BLANK)
frame(s, "Objectives", "Where each proposal objective stands", 5, "Objectives from the FYDP proposal, section 5.1")
table(s, 0.6, 1.85, 8.9, [
    ["Objective", "Status", "Evidence"],
    ["1  Data pipeline", "Done", "24,113 judgments, 473 provisions, 453 amendments"],
    ["2  Structuring judgments", "Partly done", "Arguments by side, treatment of cited cases (rules)"],
    ["3  Graph RAG retriever", "Done", "76,582 graph links; top-10 recall 0.239 → 0.685"],
    ["4  Reasoning on a cluster", "MVP built", "Router, structured RLM, hub; 2nd laptop pending"],
    ["5  Case workflow", "MVP built", "Hearings, bench remarks, analysis document"],
    ["6  Evaluation", "Done (automatic)", "100-judgment tests; lawyer review pending"]],
    [2.75, 1.75, 4.4], size=14, status_col=1, row_h=0.6)
box(s, 9.9, 1.85, 2.8, 4.2, TINT, shape=MSO_SHAPE.ROUNDED_RECTANGLE, name="Summary stat")
text(s, 10.2, 2.15, 2.3, 0.9, [{"t": "5 of 6", "size": 40, "bold": True, "font": HEAD, "color": ACCENT}])
text(s, 10.2, 3.1, 2.3, 2.8, [{"t": "objectives have working code behind them.", "size": 15, "after": 10},
                              {"t": "Objective 2 is rule-based. A hand check of 60 labels found treatment 29/30 and argument side 22/30 correct.", "size": 13, "color": MUTED}])
notes(s, "Be candid about the partial ones. Objective 2 is rule-based; hand check of 60 labels: treatment of cited cases 29 of 30 right, argument side 22 of 30. Objective 4 runs on one laptop plus a trusted worker over HTTP; the RTX 3050 laptop joins this week. Objective 5 has no reminders or logins yet.")

# 6 · Architecture --------------------------------------------------------
s = prs.slides.add_slide(BLANK)
frame(s, "System architecture", "Search a legal graph, route by question, check every citation", 6, "Design: SDS v1.2, sections 1–3")
steps = [("Knowledge base", "FST, cited and Supreme Court judgments; statutes and amendments; a graph of “applies” and “cites” links"),
         ("Retrieval", "Keyword and vector search find judgments; the graph adds the provisions they applied and the precedents they cite"),
         ("Reasoning", "A router picks one call, a split into parts, or the structured RLM; parts become jobs any trusted PC can take"),
         ("Checked output", "Claims citing an unretrieved source are removed; the brief or hearing analysis is saved with the case")]
for i, (h, b) in enumerate(steps):
    x = 0.6 + i * 3.17
    box(s, x, 1.85, 2.75, 3.15, ACCENT_TINT if i == 2 else TINT, shape=MSO_SHAPE.ROUNDED_RECTANGLE, name=f"Stage {i+1}")
    circle(s, x + 0.3, 2.15, i + 1)
    text(s, x + 0.3, 2.82, 2.2, 0.4, [{"t": h, "size": 18, "bold": True, "color": INK}])
    text(s, x + 0.3, 3.32, 2.2, 1.65, [{"t": b, "size": 14, "line": 1.05}])
    if i < 3:
        a = box(s, x + 2.82, 3.25, 0.28, 0.32, ACCENT, shape=MSO_SHAPE.RIGHT_ARROW, name=f"Arrow {i+1}")
text(s, 0.6, 5.35, 12.1, 0.35, [{"t": "Runs offline on one laptop", "size": 15, "bold": True, "color": INK}])
for i, t in enumerate(["Qwen3-8B via llama.cpp", "Qwen3-Embedding-0.6B", "SQLite stores", "Browser app on 127.0.0.1"]):
    x = 0.6 + i * 3.17
    box(s, x, 5.8, 2.75, 0.62, "FFFFFF", line=RULE, shape=MSO_SHAPE.ROUNDED_RECTANGLE, name=f"Runtime {i+1}")
    text(s, x, 5.8, 2.75, 0.62, [{"t": t, "size": 14, "align": "c", "color": INK}], anchor="middle")
notes(s, "Left to right. The graph is built from structured fields of the judgments (provision applied, precedent cited, later treatment), not from model-written summaries, so it is exact and cheap to build on one laptop. The router is rule-based. Every answer goes through the citation check.")

# 7 · Results -------------------------------------------------------------
s = prs.slides.add_slide(BLANK)
frame(s, "Results  ·  Objective 6", "Our pipeline finds more of the law the tribunal applied", 7,
      "Score: share of the provisions the tribunal applied that the answer cites. Each judgment is hidden from search. 100 random FST judgments, Qwen3-8B, one RTX 4050.")
bar_chart(s, 0.6, 1.75, 6.0, 3.6, ["Graph RAG + RLM", "Vanilla RAG + LLM", "LLM alone"], [0.631, 0.547, 0.395], "Long case files (judgment’s own papers)", 0, maxv=0.8)
bar_chart(s, 6.9, 1.75, 5.8, 3.6, ["Graph RAG + LLM", "Vanilla RAG + LLM", "LLM alone"], [0.421, 0.167, 0.075], "Short questions (headnote question only)", 0, maxv=0.8)
for x, w, t in [(0.6, 6.0, "Better than vanilla RAG on 26 files, worse on 10. On files over 35,000 characters: 0.296, 0.487 and 0.619."),
                (6.9, 5.8, "2.5 times vanilla RAG. In search alone, the graph lifts provisions found in the top 10 from 0.239 to 0.685.")]:
    box(s, x, 5.55, w, 1.05, TINT, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(s, x + 0.3, 5.55, w - 0.6, 1.05, [{"t": t, "size": 14}], anchor="middle")
notes(s, "How we measured: each test takes a real FST judgment, asks its own question, hides that judgment from search, and scores the answer by the provisions the tribunal actually applied. Same model, prompt, source budget and checker for every pipeline. Claims removed for citing unseen sources on long files: LLM alone 73.9%, vanilla 16.2%, graph RAG + RLM 16.3%. Time per answer: 50 s, 53 s, 95 s. If asked: graph RAG with a single call scores 0.642 on long files; the RLM ties it overall (14 better, 17 worse) and is slightly ahead on the longest files (0.619 against 0.602). LLM alone on short questions answered on 28 judgments.")

# 8 · RLM -----------------------------------------------------------------
s = prs.slides.add_slide(BLANK)
frame(s, "Committee question 5  ·  Why use an RLM, and where does it help?", "The RLM reads a long case file one part at a time", 8,
      "Long-file test, 100 FST judgments (docs/reports/long_inputs.md). Free-form RLM with an 8B model: 0.106; structured RLM: 0.631.")
text(s, 0.6, 1.8, 6.4, 1.2, [{"t": "Our model holds about 12,000 tokens; a tribunal case file can run past 100,000 characters, so a single call sees only its start. A recursive language model reads the file in parts through sub-calls (Zhang and Khattab, 2025).", "size": 15, "line": 1.1}])
flow = ["Split the file into parts", "Read each part as its own job", "Search each issue in the graph", "Write the cited brief"]
for i, t in enumerate(flow):
    y = 3.2 + i * 0.82
    circle(s, 0.6, y, i + 1, d=0.5)
    text(s, 1.3, y, 5.6, 0.5, [{"t": t, "size": 16, "bold": i in (1,), "color": INK}], anchor="middle")
bar_chart(s, 7.3, 1.75, 5.4, 3.55, ["LLM alone", "Vanilla RAG + LLM", "Graph RAG + RLM"], [0.296, 0.487, 0.619], "Files over 35,000 characters (30 judgments)", 2, kind=XL_CHART_TYPE.COLUMN_CLUSTERED, maxv=0.8)
box(s, 7.3, 5.5, 5.4, 1.1, TINT, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
text(s, 7.6, 5.5, 4.8, 1.1, [{"runs": [{"t": "Cost: ", "bold": True, "color": INK}, {"t": "about twice the time of one call (95 s against 53 s), so the router uses it only for long files."}], "size": 14}], anchor="middle")
notes(s, "Committee question 5. The structured RLM clearly beats the LLM alone (50 better, 6 worse) and vanilla RAG (26 better, 10 worse). It pays off on long files and gives the brief the facts and issues of the whole file, which our provision metric does not yet score. It costs about twice the time. If asked about graph RAG with one call: 0.642 overall; the RLM ties it (0.631) and is slightly ahead on the longest files (0.619 against 0.602, not significant).")

# 9 · Cluster (dark) ------------------------------------------------------
s = prs.slides.add_slide(BLANK)
frame(s, "Committee question 4  ·  Would this work on three PCs?", "Three PCs prove the design; a firm adds machines, not code", 9,
      "Hub, registry and leases: tests/test_hub.py, tests/test_queue.py", dark=True)
steps = [("Join", "The hub admits a PC only with its own token, from its allowed network range"),
         ("Work", "Independent model calls wait on a queue; any trusted PC takes the next one"),
         ("Leave", "A PC that goes silent or is revoked loses its jobs back to the queue"),
         ("Grow", "A firm’s GPU server joins the same way, as one more worker")]
for i, (h, b) in enumerate(steps):
    x = 0.6 + i * 3.1
    box(s, x, 1.85, 2.85, 2.85, DARK_CARD, shape=MSO_SHAPE.ROUNDED_RECTANGLE, name=f"Step {i+1}")
    circle(s, x + 0.3, 2.15, i + 1)
    text(s, x + 0.3, 2.82, 2.3, 0.45, [{"t": h, "size": 20, "bold": True, "color": "FFFFFF"}])
    text(s, x + 0.3, 3.35, 2.3, 1.3, [{"t": b, "size": 14, "color": ON_DARK, "line": 1.05}])
for i, (big, small) in enumerate([("6 / 6", "rehearsal jobs taken over HTTP by a trusted device token"),
                                  ("2 + 2", "jobs of one question split between this laptop and a trusted worker"),
                                  ("18 Dec", "the RTX 3050 laptop joins as the second machine")]):
    x = 0.6 + i * 4.13
    text(s, x, 5.05, 3.8, 0.7, [{"t": big, "size": 32, "bold": True, "font": HEAD, "color": ACCENT_DARK}])
    text(s, x, 5.8, 3.6, 0.8, [{"t": small, "size": 14, "color": ON_DARK}])
notes(s, "Committee question 4. The goal is an MVP showing such a system can work; production would use bigger machines, but the network design stays. Honest status: in the recorded demo the trusted worker runs on the same laptop and talks to the hub over HTTP. The two-laptop run with an unplug test is the next step.")

# 10 · Scaling ------------------------------------------------------------
s = prs.slides.add_slide(BLANK)
frame(s, "Would more PCs help the RLM?", "More PCs make the RLM faster, not more accurate", 10,
      "Estimate, not yet measured: 49 s fixed + 11 s per part, fitted on 100 one-laptop runs (docs/reports/long_srlm.json); assumes equal laptops.")
cd = CategoryChartData(); cd.categories = ["3 parts (typical)", "6 parts", "12 parts (longest)"]
cd.add_series("1 laptop", (82, 115, 182)); cd.add_series("3 laptops", (60, 71, 93))
ch = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.6), Inches(1.75), Inches(6.6), Inches(4.85), cd).chart
ch.has_title = True; ch.chart_title.text_frame.text = "Seconds per answer, by file length"
r = ch.chart_title.text_frame.paragraphs[0].runs[0]; r.font.size = Pt(15); r.font.bold = True; r.font.name = BODYF; r.font.color.rgb = rgb(INK)
ch.has_legend = True; ch.legend.include_in_layout = False; ch.legend.font.size = Pt(13); ch.legend.font.name = BODYF
from pptx.enum.chart import XL_LEGEND_POSITION
ch.legend.position = XL_LEGEND_POSITION.TOP
pl = ch.plots[0]; pl.gap_width = 70; pl.overlap = -10
pl.has_data_labels = True; pl.data_labels.number_format = '0" s"'; pl.data_labels.number_format_is_linked = False
pl.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END; pl.data_labels.font.size = Pt(13); pl.data_labels.font.bold = True; pl.data_labels.font.name = BODYF
for ser, c in zip(pl.series, (BAR, ACCENT)):
    ser.format.fill.solid(); ser.format.fill.fore_color.rgb = rgb(c)
ch.value_axis.visible = False; ch.value_axis.has_major_gridlines = False; ch.value_axis.minimum_scale = 0; ch.value_axis.maximum_scale = 210
ch.category_axis.tick_labels.font.size = Pt(13); ch.category_axis.tick_labels.font.name = BODYF; ch.category_axis.format.line.color.rgb = rgb(RULE)
for i, (h, b) in enumerate([("What speeds up", "All parts of a file go on the queue together, so several PCs read them at once. A faster PC simply takes more parts."),
                            ("What does not", "The issue search and the final brief are one call each: about 49 s on any number of PCs."),
                            ("Accuracy", "Unchanged: same model, same steps. More PCs also let several lawyers work at once.")]):
    y = 1.85 + i * 1.6
    circle(s, 7.6, y, i + 1)
    text(s, 8.3, y, 4.4, 1.45, [{"t": h, "size": 17, "bold": True, "color": INK, "after": 3}, {"t": b, "size": 14}])
notes(s, "Be honest: this is an estimate from the one-laptop runs (time = 48.8 s + 11.1 s per part, mean 4.2 parts). With three equal laptops the reading step shrinks to about a third; the fixed part does not. The RTX 3050 laptop is slower (partial GPU offload), but workers pull jobs, so it simply takes fewer parts; the last part can still wait on it. The 1-to-2 laptop speed-up (NFR-4) will be measured in the two-laptop run. Quality does not change with more PCs; a larger model on a GPU server is what would change quality.")

# 11 · Security -----------------------------------------------------------
s = prs.slides.add_slide(BLANK)
frame(s, "Committee question 6  ·  What security features does it have?", "Security is built in, not assumed from being offline", 11,
      "Tests: tests/test_hub.py, tests/test_queue.py, tests/test_webapp.py")
table(s, 0.6, 1.8, 12.1, [
    ["Control", "What it does", "Status"],
    ["Device tokens", "One token per PC, stored only as a SHA-256 hash, bound to an address range, revocable at once", "Built, tested"],
    ["Job ownership", "A PC can return results only for jobs it leased; expired jobs go back to the queue", "Built, tested"],
    ["Local-only app", "Listens on 127.0.0.1; refuses other host names, form posts and cross-site requests", "Built, tested"],
    ["Safe display", "Strict content security policy; model output shown as text, never run as code", "Built, tested"],
    ["Injection guard", "Case papers reach the model marked as data, not as instructions", "Built"],
    ["Citation check", "Claims citing a source that was not retrieved are removed before display", "Built, tested"],
    ["Logins and access", "User roles; each matter visible only to its lawyers; audit log", "FYDP-II"],
    ["Encryption", "TLS between PCs (plain HTTP on the office network today); encrypted case store", "FYDP-II"]],
    [2.4, 7.9, 1.8], size=14, status_col=2, row_h=0.54)
notes(s, "Committee question 6. Do not rest on ‘it is offline’. Built: hashed device tokens with CIDR binding and instant revocation; lease ownership; the app binds to 127.0.0.1, rejects foreign Host headers (DNS rebinding) and cross-origin or form posts, sends a strict CSP, nosniff, frame denial and no-store; all model output is inserted as text; case papers are marked as data; unsupported claims are dropped; case data is kept out of git. Open gap, said plainly: the hub speaks HTTP on the LAN, so TLS is the first FYDP-II item, with logins, per-matter access, encryption at rest and an audit log.")

# 12 · MVS, tests, next (dark) -------------------------------------------
s = prs.slides.add_slide(BLANK)
frame(s, "Minimum viable system and testing", "Working end to end on one laptop, with 238 tests passing", 12,
      "SRS, SDS and test plan v1.3 submitted  ·  recorded walk-through: docs/demo/mvp_demo.mp4", dark=True)
pic = s.shapes.add_picture(SHOT, Inches(0.6), Inches(1.8), Inches(7.0), Inches(4.375)); pic.name = "App screenshot"
pic.line.color.rgb = rgb("3A4048"); pic.line.width = Pt(1)
items = [("Verified", "238 automated tests and lint pass; 100-judgment evaluations; 60 structure labels checked by hand"),
         ("Walk-through", "Research with all three routes, judgment graph, cases and hearings, analysis from bench remarks, cluster, results"),
         ("Next", "Second laptop, logins, mobile app, deep research mode with reranked search and checked claims")]
for i, (h, b) in enumerate(items):
    y = 1.8 + i * 1.5
    circle(s, 8.05, y, i + 1)
    text(s, 8.75, y, 3.95, 1.4, [{"t": h, "size": 17, "bold": True, "color": "FFFFFF", "after": 3}, {"t": b, "size": 14, "color": ON_DARK}])
notes(s, "Close with the walk-through video (3 minutes) if time allows, or point to it. Objective 2 hand check: treatment 29 of 30, argument side 22 of 30. Remaining for FYDP-II: deep research mode (whole file, wide screening, reasoning, claim checking; every call a queued job) and better search (local reranker, co-citation, adapted embeddings), since retrieval caps what any reasoning can reach at about 0.79 of the correct provisions. Measured on 30 long files: reading the whole file, wider screening and a reasoning step did not raise recall on the 8B model (0.63 to 0.54 at most 148 s per file), so search comes first; second laptop with unplug test, logins and per-matter access, PDF/OCR upload, reminders, passage-support checking, lawyer review.")

prs.core_properties.title = "FYDP Mid Defense: Secure, offline AI for legal research"
prs.core_properties.author = "Muhammad Arshyan, Abdul Moiz, Muhammad Hamdan Ishfaq"
prs.save(OUT)
print(OUT)
