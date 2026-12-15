"""Build the Word and PDF copies of the SRS, SDS and test plan from their Markdown, on the
SEECS design template (cover, header, table of contents, heading numbering).

    python docs/tools/build_docs.py    # writes docs/submission/{SRS,SDS,TEST_PLAN}.docx, .pdf

The Markdown is the only source. LibreOffice refreshes the table of contents and makes
the PDF (docs/tools/refresh.py, run with the system Python, which has its `uno` bridge).
"""

from __future__ import annotations

import copy
import re
import subprocess
from pathlib import Path

import docx
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt

DOCS = Path(__file__).resolve().parents[1]
TOOLS = DOCS / "tools"
OUT = DOCS / "submission"
TEMPLATE = TOOLS / "sds_template.docx"
PROJECT = "Secure, Offline AI System for Legal Research and Workflow Support"
SHORT = "FST Case-Preparation Assistant"
STUDENTS = [("Muhammad Arshyan", "462685"), ("Abdul Moiz", "464853"),
            ("Muhammad Hamdan Ishfaq", "455881")]
SUPERVISOR, CO_SUPERVISOR = "Dr. Arham Muslim", "Dr. Adnan Rashid"
DEGREE = "Bachelor of Science in Data Science (Batch 2023)"
VERSION = "Version 1.5 · December 2026"
DOCUMENTS = {"SRS": "Software Requirements Specification",
             "SDS": "Software Design Specifications Document",
             "TEST_PLAN": "Test Plan",
             "MASTER_HANDOFF": "Master Handoff Document"}
INLINE = re.compile(r"(\*\*.+?\*\*|`[^`]+`|\*[^*\s][^*]*\*|\[[^\]]+\]\([^)]+\))")


# ------------------------------------------------------------------ markdown

def blocks(text: str):
    """(kind, value) for each block: heading, table, figure, list, code, para."""
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.strip() == "---":
            i += 1
        elif m := re.match(r"(#{1,4}) +(.*)", line):
            yield "heading", (len(m[1]), m[2].strip())
            i += 1
        elif line.startswith("```"):
            end = next((j for j in range(i + 1, len(lines)) if lines[j].startswith("```")),
                       len(lines))
            yield "code", lines[i + 1:end]
            i = end + 1
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip().replace("\\|", "|")
                         for c in re.split(r"(?<!\\)\|", lines[i].strip().strip("|"))]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            yield "table", rows
        elif m := re.match(r"!\[(.*?)\]\((.*?)\)", line):
            yield "figure", (m[1], m[2])
            i += 1
        elif re.match(r"\s*([-*]|\d+\.) ", line):
            items = []
            while i < len(lines) and re.match(r"\s*([-*]|\d+\.) ", lines[i]):
                items.append(re.match(r"\s*([-*]|\d+\.) +(.*)", lines[i]).groups())
                i += 1
            yield "list", items
        else:
            para = []
            while i < len(lines) and lines[i].strip() and not re.match(
                    r"(#|\||```|!\[|\s*([-*]|\d+\.) |---$)", lines[i]):
                para.append(lines[i].strip())
                i += 1
            yield "para", " ".join(para)


# ------------------------------------------------------------------ writing

def add_text(paragraph, text: str, size=None):
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**"):
            run = paragraph.add_run(part[2:-2].replace("`", ""))
            run.bold = True
        elif part.startswith("`"):
            run = paragraph.add_run(part[1:-1])
            run.font.name = "Liberation Mono"
            run.font.size = Pt((size or 12) - 1.5)
            continue
        elif part.startswith("*") and len(part) > 2:
            run = paragraph.add_run(part[1:-1])
            run.italic = True
        elif part.startswith("[") and "](" in part:
            run = paragraph.add_run(part[1:part.index("](")])
        else:
            run = paragraph.add_run(part)
        if size:
            run.font.size = Pt(size)


def numbered(paragraph, level: int, num: int = 5):
    """The template's own heading numbering (list 5)."""
    paragraph._p.get_or_add_pPr().get_or_add_numPr().get_or_add_ilvl().val = level
    numbering = paragraph._p.get_or_add_pPr().get_or_add_numPr()
    numbering.get_or_add_numId().val = num


def shade(cell, fill="DCE6F5"):
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), fill)
    cell._tc.get_or_add_tcPr().append(shd)


def table(doc, rows):
    cols = len(rows[0])
    t = doc.add_table(rows=len(rows), cols=cols)
    t.style = "Table Grid"
    # column widths by the longest text in each, so short ID columns stay narrow
    longest = [max(min(len(r[c]) if c < len(r) else 0, 90) for r in rows) for c in range(cols)]
    # short columns (ID, priority, status) get a floor they can be read in
    floor, total = 0.68, 6.3
    inches = [total * max(w, 1) / sum(longest) for w in longest]
    spare = total - floor * cols
    over = sum(max(0, w - floor) for w in inches)
    widths = [Inches(floor + max(0, w - floor) * spare / over) if over else Inches(total / cols)
              for w in inches]
    for gridcol, width in zip(t._tbl.tblGrid.findall(qn("w:gridCol")), widths, strict=True):
        gridcol.w = width
    for r, row in enumerate(rows):
        for c in range(cols):
            cell = t.cell(r, c)
            cell.width = widths[c]
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            add_text(p, row[c] if c < len(row) else "", size=9.5)
            if r == 0:
                shade(cell)
                for run in p.runs:
                    run.bold = True
    head = t.rows[0]._tr.get_or_add_trPr()
    repeat = OxmlElement("w:tblHeader")
    head.append(repeat)
    doc.add_paragraph()


def figure(doc, caption, path, number):
    p = doc.add_paragraph()
    p.alignment = 1
    p.paragraph_format.keep_with_next = True
    run = p.add_run()
    from PIL import Image
    w, h = Image.open(path).size
    width = min(6.3, 8.0 * w / h)  # never taller than 8 inches
    run.add_picture(str(path), width=Inches(width))
    cap = doc.add_paragraph()
    cap.alignment = 1
    r = cap.add_run(f"Figure {number}: {caption.removeprefix('Figure: ')}")
    r.italic, r.font.size = True, Pt(10)


def body(doc, items, level_offset=0):
    figures = tables = 0
    captions = []
    heading = ""
    for kind, value in items:
        if kind == "heading":
            level, text = value
            level -= 1 + level_offset
            appendix = text.startswith(("Appendix", "§"))  # no number: it keeps its own
            text = text.removeprefix("§ ")
            if not appendix:
                text = re.sub(r"^\d+(\.\d+)*[a-z]?\.? +", "", text)
            heading = text
            p = doc.add_paragraph(style=f"Heading {max(1, min(level, 3))}")
            p.add_run(text)
            if appendix:  # no number, and none of the style's bullet
                numbered(p, 0, num=0)
            else:
                numbered(p, max(0, min(level, 3) - 1))
        elif kind == "para":
            add_text(doc.add_paragraph(), value)
        elif kind == "list":
            for n, (mark, text) in enumerate(value, 1):
                p = doc.add_paragraph()
                p.paragraph_format.left_indent = Inches(0.45)
                p.paragraph_format.first_line_indent = Inches(-0.25)
                p.paragraph_format.space_after = Pt(2)
                add_text(p, (f"{n}.\t" if mark[0].isdigit() else "•\t") + text)
        elif kind == "code":
            p = doc.add_paragraph()
            run = p.add_run("\n".join(value))
            run.font.name, run.font.size = "Liberation Mono", Pt(9)
        elif kind == "table":
            tables += 1
            title = f"Table {tables}: {heading}"
            cap = doc.add_paragraph()
            cap.paragraph_format.keep_with_next = True
            r = cap.add_run(title)
            r.italic, r.font.size = True, Pt(10)
            captions.append(("table", title))
            table(doc, value)
        elif kind == "figure":
            figures += 1
            caption, src = value
            figure(doc, caption, DOCS / src, figures)
            captions.append(("figure", f"Figure {figures}: {caption.removeprefix('Figure: ')}"))
    return captions


# ------------------------------------------------------------------ the template

def set_text(paragraph, text: str):
    """Replace a template paragraph's text, keeping its first run's look."""
    runs = paragraph.runs
    if not runs:
        paragraph.add_run(text)
        return
    runs[0].text = text
    for r in runs[1:]:
        r._r.getparent().remove(r._r)


def fill(table_, rows):
    """Put data rows into a template table that has a header row."""
    model = copy.deepcopy(table_.rows[1]._tr)
    for row in list(table_.rows)[1:]:
        table_._tbl.remove(row._tr)
    for data in rows:
        table_._tbl.append(copy.deepcopy(model))
        for cell, value in zip(table_.rows[-1].cells, data, strict=False):
            cell.text = ""
            add_text(cell.paragraphs[0], value, size=10)


def split_front(items):
    """Take the revision and evaluation tables out of the Markdown body."""
    front, rest, current = {}, [], None
    for kind, value in items:
        if kind == "heading":
            current = value[1] if value[1] in ("Revision History",
                                               "Application Evaluation History") else None
            if value[0] == 1 or current:
                continue
        if current and kind == "table":
            front[current] = value[1:]
        elif not current:
            rest.append((kind, value))
    return front, rest


def build(name: str, title: str) -> Path:
    doc = docx.Document(str(TEMPLATE))
    sds = name == "SDS"
    el = list(doc.element.body.iterchildren())
    at = {i: docx.text.paragraph.Paragraph(x, doc) for i, x in enumerate(el)
          if x.tag == qn("w:p")}
    revision, evaluation = doc.tables[0], doc.tables[1]

    set_text(at[2], title)
    set_text(at[3], f"{SHORT}: {PROJECT}")
    at[3].style = doc.styles["Title"]  # so the cover stays out of the contents
    at[3].runs[0].font.size = Pt(15)
    set_text(at[5], "   ".join(STUDENTS[0]))
    set_text(at[6], "   ".join(STUDENTS[1]))
    third = copy.deepcopy(at[6]._p)
    at[6]._p.addnext(third)
    set_text(docx.text.paragraph.Paragraph(third, at[6]._parent), "   ".join(STUDENTS[2]))
    el[7].getparent().remove(el[7])  # the two blank lines the extra names push onto page 2
    set_text(at[9], SUPERVISOR)
    set_text(at[11], CO_SUPERVISOR)
    set_text(at[12], VERSION)
    set_text(at[13], DEGREE)
    set_text(at[56], SUPERVISOR)

    front, content = split_front(blocks((DOCS / f"{name}.md").read_text(encoding="utf-8")))
    fill(revision, front.get("Revision History", [["", "", "", "1.4"]]))
    if "Application Evaluation History" in front:
        fill(evaluation, front["Application Evaluation History"])

    # cut the template's guidance text: everything from its "Introduction" heading
    el[0].getparent().remove(el[0])  # keeps the cover on one page
    el[30].getparent().remove(el[30])  # the template's note to authors, with its footnote
    for x in el[44:52]:  # blank lines that push the signature onto its own page
        x.getparent().remove(x)
    for x in el[58:-1]:
        x.getparent().remove(x)
    if not sds:  # only the design document has the lists and the committee table
        for x in el[23:30] + el[31:32] + el[38:58]:
            if x.getparent() is not None:
                carrier = x.find(f".//{qn('w:sectPr')}")
                if carrier is not None:  # keep the section break the front matter ends with
                    for child in x.findall(qn("w:r")):
                        x.remove(child)
                else:
                    x.getparent().remove(x)
    captions = body(doc, content)

    if sds:  # the three lists the template asks for, after their headings
        def listing(anchor, names):
            for text in reversed(names or ["None."]):
                new = doc.add_paragraph()
                add_text(new, text, size=10.5)
                new.paragraph_format.space_after = Pt(0)
                anchor._p.addnext(new._p)

        listing(at[23], [c for kind, c in captions if kind == "table"])
        for anchor, word in ((at[25], "Sequence"), (at[27], "Activity")):
            names = [c.replace(f"{word} diagram: ", "") for _, c in captions if word in c]
            listing(anchor, names)
        at[23].paragraph_format.page_break_before = True

    for section in doc.sections:
        for part in (section.header, section.first_page_header, section.even_page_header):
            for t in part._element.iter(qn("w:t")):
                t.text = (t.text or "").replace("Software Design Description", title.removesuffix(
                    " Document")).replace("Project", SHORT).replace("<", "").replace(">", "")
    OUT.mkdir(exist_ok=True)
    out = OUT / f"{name}.docx"
    doc.save(str(out))
    return out


if __name__ == "__main__":
    built = [build(name, title) for name, title in DOCUMENTS.items()]
    subprocess.run(["/usr/bin/python3", str(TOOLS / "refresh.py"), *map(str, built)], check=True,
                   timeout=600)
    for f in built:
        print(f, f.with_suffix(".pdf"))
