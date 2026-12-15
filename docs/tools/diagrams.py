"""The figures of the SRS and SDS, drawn as SVG and rendered to PNG with headless Chrome.

    python docs/tools/diagrams.py            # writes docs/figures/*.png

Boxes sit on a grid of pixels; arrows run from box edge to box edge. Edit a figure by
editing its function and running this again.
"""

from __future__ import annotations

import html
import subprocess
import tempfile
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "figures"

INK, MUTED, LINE = "#14233b", "#56637a", "#8b97ad"
FILLS = {"ui": "#e8f0fe", "app": "#eef6ee", "ai": "#fdf1e3", "data": "#f1ecf8",
         "ext": "#f3f4f6", "new": "#fff4c2", "plain": "#ffffff"}
FONT = "'Carlito','Liberation Sans',Arial,sans-serif"


class Figure:
    def __init__(self, width: int, height: int):
        self.w, self.h, self.body, self.boxes = width, height, [], {}

    def text(self, x, y, s, size=17, colour=INK, bold=False, anchor="middle"):
        weight = "700" if bold else "400"
        self.body.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{colour}" '
                         f'font-weight="{weight}" text-anchor="{anchor}">{html.escape(s)}</text>')

    def box(self, key, x, y, w, h, title, *lines, kind="plain", shape="rect"):
        self.boxes[key] = (x, y, w, h)
        fill = FILLS[kind]
        if shape == "store":  # a DFD data store: open-sided
            self.body.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"/>'
                             f'<path d="M{x} {y}H{x + w}M{x} {y + h}H{x + w}M{x} {y}V{y + h}" '
                             f'stroke="{LINE}" stroke-width="1.6" fill="none"/>')
        elif shape == "diamond":
            pts = f"{x + w / 2},{y} {x + w},{y + h / 2} {x + w / 2},{y + h} {x},{y + h / 2}"
            self.body.append(f'<polygon points="{pts}" fill="{fill}" stroke="{LINE}" '
                             'stroke-width="1.6"/>')
        else:
            rx = {"rect": 8, "round": h / 2, "process": 22}[shape]
            self.body.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" '
                             f'fill="{fill}" stroke="{LINE}" stroke-width="1.6"/>')
        top = y + h / 2 - (len(lines) * 19) / 2 + 6
        self.text(x + w / 2, top, title, 18, bold=True)
        for i, line in enumerate(lines, 1):
            self.text(x + w / 2, top + i * 19, line, 15, MUTED)

    def cls(self, key, x, y, w, name, attrs, ops=()):
        """A UML class: name, attributes, operations."""
        h = 34 + 19 * len(attrs) + 19 * len(ops) + (20 if ops else 10)
        self.boxes[key] = (x, y, w, h)
        self.body.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#fff" '
                         f'stroke="{LINE}" stroke-width="1.6"/>'
                         f'<rect x="{x}" y="{y}" width="{w}" height="30" fill="{FILLS["ui"]}" '
                         f'stroke="{LINE}" stroke-width="1.6"/>')
        self.text(x + w / 2, y + 21, name, 17, bold=True)
        row = y + 49
        for a in attrs:
            self.text(x + 9, row, a, 14, anchor="start")
            row += 19
        if ops:
            self.body.append(f'<path d="M{x} {row - 9}H{x + w}" stroke="{LINE}"/>')
            row += 10
            for o in ops:
                self.text(x + 9, row, o, 14, MUTED, anchor="start")
                row += 19

    def _edge(self, key, toward):
        x, y, w, h = self.boxes[key]
        cx, cy = x + w / 2, y + h / 2
        dx, dy = toward[0] - cx, toward[1] - cy
        if not dx and not dy:
            return cx, cy
        t = min((w / 2) / abs(dx) if dx else 1e9, (h / 2) / abs(dy) if dy else 1e9)
        return cx + dx * t, cy + dy * t

    def _centre(self, key):
        x, y, w, h = self.boxes[key]
        return x + w / 2, y + h / 2

    def line(self, points, label="", dashed=False, head=True, at=0.5, dy=-7):
        d = "M" + " L".join(f"{x:.0f} {y:.0f}" for x, y in points)
        dash = ' stroke-dasharray="7 5"' if dashed else ""
        mark = ' marker-end="url(#a)"' if head else ""
        self.body.append(f'<path d="{d}" stroke="{INK}" stroke-width="1.5" fill="none"'
                         f'{dash}{mark}/>')
        if label:
            i = max(0, min(len(points) - 2, int((len(points) - 1) * at)))
            (x1, y1), (x2, y2) = points[i], points[i + 1]
            x, y = (x1 + x2) / 2, (y1 + y2) / 2 + dy
            width = 7.2 * len(label) + 8
            self.body.append(f'<rect x="{x - width / 2}" y="{y - 13}" width="{width}" '
                             'height="17" fill="#fff" opacity="0.92"/>')
            self.text(x, y, label, 14, MUTED)

    def arrow(self, a, b, label="", **kw):
        start, end = self._edge(a, self._centre(b)), self._edge(b, self._centre(a))
        self.line([start, end], label, **kw)

    def save(self, name: str) -> None:
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
               f'font-family="{FONT}"><defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" '
               'markerWidth="8" markerHeight="8" orient="auto-start-reverse">'
               f'<path d="M0 0L10 5L0 10z" fill="{INK}"/></marker></defs>'
               f'<rect width="100%" height="100%" fill="#fff"/>{"".join(self.body)}</svg>')
        OUT.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as f:
            f.write(f'<!doctype html><meta charset="utf-8"><body style="margin:0">{svg}')
        subprocess.run(["google-chrome", "--headless=new", "--hide-scrollbars", "--disable-gpu",
                        f"--window-size={self.w},{self.h}", "--force-device-scale-factor=2",
                        f"--screenshot={OUT / name}.png", f"file://{f.name}"],
                       check=True, capture_output=True, timeout=60)
        Path(f.name).unlink()


def sequence(name, actors, messages, width=1100):
    """A UML sequence diagram. messages: (from, to, text) by actor index; a fourth item
    "return" draws it dashed; a plain string is a frame note."""
    step = 46
    f = Figure(width, 120 + step * len(messages))
    xs = [width * (i + 0.5) / len(actors) for i in range(len(actors))]
    for x, actor in zip(xs, actors, strict=True):
        f.box(actor, x - width / len(actors) / 2 + 8, 14, width / len(actors) - 16, 46, actor,
              kind="ui")
        f.line([(x, 60), (x, f.h - 12)], dashed=True, head=False)
    y = 100
    for m in messages:
        if isinstance(m, str):
            f.body.append(f'<rect x="20" y="{y - 22}" width="{width - 40}" height="28" '
                          f'fill="{FILLS["new"]}" stroke="{LINE}"/>')
            f.text(width / 2, y - 3, m, 15, bold=True)
        else:
            a, b, label, *kind = m
            if a == b:
                f.line([(xs[a], y - 12), (xs[a] + 36, y - 12), (xs[a] + 36, y + 6),
                        (xs[a] + 2, y + 6)])
                anchor = "start" if xs[a] < width * 0.7 else "end"
                f.text(xs[a] + (44 if anchor == "start" else -10), y - 2, label, 14, MUTED,
                       anchor=anchor)
            else:
                f.line([(xs[a], y), (xs[b], y)], label, dashed=bool(kind))
        y += step
    f.save(name)


# --------------------------------------------------------------------------- figures

def context_diagram():
    f = Figure(1100, 440)
    f.box("sys", 400, 150, 300, 130, "0  FST Case-Preparation", "Assistant", kind="app",
          shape="process")
    f.box("law", 40, 40, 220, 70, "Lawyer", kind="ext")
    f.box("adm", 40, 320, 220, 70, "Administrator", "(hub owner)", kind="ext")
    f.box("src", 840, 40, 220, 70, "Data sources", "case pages, statute PDFs", kind="ext")
    f.box("wrk", 840, 320, 220, 70, "Trusted worker", "laptop", kind="ext")
    f.arrow("law", "sys", "question, papers, remarks")
    f.line([(400, 240), (150, 110)], "cited brief, reminders", dy=20)
    f.arrow("adm", "sys", "devices, corpus build")
    f.arrow("src", "sys", "judgments, statutes")
    f.line([(690, 255), (840, 340)], "job (prompt)")
    f.line([(850, 320), (700, 225)], "result", dy=-4)
    f.save("context")


def dfd_level1():
    f = Figure(1200, 760)
    f.box("src", 20, 40, 170, 60, "Data sources", kind="ext")
    f.box("law", 20, 470, 170, 60, "Lawyer", kind="ext")
    f.box("wrk", 1010, 470, 170, 60, "Worker laptop", kind="ext")
    f.box("p1", 270, 30, 190, 80, "1 Ingest and", "clean", shape="process", kind="app")
    f.box("p2", 560, 30, 190, 80, "2 Structure and", "extract entities", shape="process",
          kind="new")
    f.box("p3", 850, 30, 190, 80, "3 Index and", "build graph", shape="process", kind="app")
    f.box("d1", 270, 200, 190, 52, "D1 corpus.db", shape="store", kind="data")
    f.box("d2", 560, 200, 190, 52, "D2 entities, structure", shape="store", kind="data")
    f.box("d3", 850, 200, 190, 52, "D3 vectors, graph", shape="store", kind="data")
    f.box("p4", 560, 340, 190, 80, "4 Retrieve", "(hybrid + graph)", shape="process",
          kind="app")
    f.box("p5", 560, 470, 190, 80, "5 Route, reason,", "check citations", shape="process",
          kind="ai")
    f.box("p6", 270, 640, 190, 80, "6 Cases, hearings,", "reminders", shape="process",
          kind="app")
    f.box("d4", 850, 660, 190, 52, "D4 cases.db", shape="store", kind="data")
    f.box("d5", 850, 560, 190, 52, "D5 job queue", shape="store", kind="data")
    f.arrow("src", "p1", "pages, PDFs")
    f.arrow("p1", "d1")
    f.arrow("d1", "p2")
    f.arrow("p2", "d2")
    f.arrow("d2", "p3")
    f.arrow("p3", "d3")
    f.arrow("d1", "p4", "passages")
    f.arrow("d3", "p4", "neighbours")
    f.arrow("p4", "p5", "sources")
    f.arrow("law", "p5", "question")
    f.line([(560, 535), (190, 520)], "cited brief", dy=18)
    f.arrow("p5", "d5", "jobs")
    f.arrow("d5", "wrk", "claim / result")
    f.arrow("law", "p6", "dates, remarks")
    f.arrow("p6", "p5", "research the remarks")
    f.arrow("p6", "d4")
    f.save("dfd1")


def architecture():
    f = Figure(1200, 720)
    bands = [("Presentation", 20, "ui"), ("Application", 160, "app"), ("Reasoning", 300, "ai"),
             ("Retrieval", 440, "app"), ("Data", 580, "data")]
    for title, y, kind in bands:
        f.body.append(f'<rect x="10" y="{y}" width="1180" height="120" rx="10" '
                      f'fill="{FILLS[kind]}" opacity="0.6"/>')
        f.text(24, y + 66, title, 19, bold=True, anchor="start")
    rows = [
        (20, [("Browser app", "app/web/static"), ("Streamlit app", "app/streamlit_app.py")]),
        (160, [("Web API", "webapp.py"), ("Services", "service.py"),
               ("Case workflow", "workflow/"), ("Cluster hub", "cluster/")]),
        (300, [("Router", "pipeline/router.py"), ("Baseline", "pipeline/baseline.py"),
               ("Structured RLM", "rlm/structured.py"), ("Job queue, workers", "cluster/")]),
        (440, [("BM25", "retrieval/lexical.py"), ("Dense", "retrieval/dense.py"),
               ("Knowledge graph", "retrieval/graph.py"), ("NER, structure", "corpus/")]),
        (580, [("corpus.db", "judgments, statutes"), ("entities.db", "named entities"),
               ("structure.db", "arguments, treatment"), ("cases.db, registry.db",
                                                          "hearings, devices")]),
    ]
    for y, items in rows:
        w = 960 / len(items) - 16
        for i, (title, path) in enumerate(items):
            f.box(f"{y}-{i}", 210 + i * (w + 16), y + 24, w, 72, title, path)
    for y in (140, 280, 420, 560):
        f.line([(690, y), (690, y + 20)])
    f.save("architecture")


def deployment():
    f = Figure(1100, 500)
    f.box("b", 130, 20, 300, 60, "Lawyer's browser", "127.0.0.1 on the master", kind="ui")
    f.box("h", 40, 150, 430, 130, "Laptop 1: node hub (master)",
          "web app, retrieval, router, job queue,",
          "case store; llama-server :8080, :8081", kind="app")
    f.box("w", 650, 150, 410, 130, "Laptop 2: node win (standby)",
          "copy of case store and device list",
          "worker agent; llama-server :8080, :8081", kind="ai")
    f.box("e1", 100, 370, 300, 70, "etcd member hub", "master lease", kind="data")
    f.box("e2", 600, 370, 200, 70, "etcd member win1", kind="data")
    f.box("e3", 840, 370, 200, 70, "etcd member win2", kind="data")
    f.arrow("b", "h", "HTTP, this laptop only")
    f.arrow("h", "w", "copy, jobs")
    f.arrow("e1", "h", dashed=True)
    f.arrow("e2", "w", dashed=True)
    f.arrow("e3", "w", dashed=True)
    f.save("deployment")


def target_deployment():
    f = Figure(1100, 500)
    f.box("p", 380, 20, 340, 62, "Lawyers: mobile app, browser", "office Wi-Fi or VPN, TLS",
          kind="ui")
    f.box("m", 130, 160, 330, 120, "MASTER", "app API, login, access checks,",
          "graph RAG, job queue,", "encrypted case store", kind="app")
    f.box("s", 660, 160, 320, 120, "STANDBY MASTER", "encrypted copy of the case",
          "store; also a worker", kind="app")
    f.box("e", 380, 340, 340, 62, "etcd on three nodes", "master lease (leader election)",
          kind="data")
    f.box("w1", 80, 420, 250, 62, "Worker", "public corpus + model", kind="ai")
    f.box("w2", 770, 420, 250, 62, "Worker", "public corpus + model", kind="ai")
    f.arrow("p", "m")
    f.arrow("m", "s", "replication (TLS)")
    f.arrow("e", "m", dashed=True)
    f.arrow("e", "s", dashed=True)
    f.arrow("w1", "m", "jobs")
    f.line([(930, 482), (930, 494), (20, 494), (20, 220), (130, 220)], "jobs", at=0.9, dy=-8)
    f.save("target_deployment")


def ner_pipeline():
    f = Figure(1200, 330)
    steps = [("Annotated data", "214 SC judgments", "14 entity types"),
             ("Train", "RoBERTa token", "classifier"),
             ("Measure", "held-out test split", "exact-span F1"),
             ("Extract", "every judgment", "in the corpus"),
             ("Link", "provisions, cases,", "departments, people")]
    for i, (t, a, b) in enumerate(steps):
        f.box(str(i), 20 + i * 238, 40, 200, 100, t, a, b, kind="new" if i > 2 else "ai")
        if i:
            f.arrow(str(i - 1), str(i))
    f.box("db", 734, 220, 200, 62, "entities.db", "entity + its context", kind="data")
    f.box("g", 972, 220, 200, 62, "Knowledge graph", "new nodes and edges", kind="data")
    f.arrow("3", "db")
    f.arrow("4", "g")
    f.arrow("db", "g")
    f.save("ner_pipeline")


def graph_schema():
    f = Figure(1100, 520)
    f.box("j", 450, 210, 200, 90, "Judgment", "24,113", kind="app", shape="round")
    nodes = [("s", 60, 40, "Statute unit", "APPLIES", "data"),
             ("c", 450, 30, "Cited judgment", "CITES", "data"),
             ("o", 850, 40, "Outcome, court", "HAS_OUTCOME, IN_COURT", "data"),
             ("g", 880, 220, "Judge", "DECIDED_BY", "data"),
             ("r", 850, 420, "Organisation", "MENTIONS_ORG, HAS_RESPONDENT", "new"),
             ("p", 450, 430, "Person (counsel)", "HAS_COUNSEL", "new"),
             ("u", 60, 420, "Statute unit (in text)", "REFERS_TO", "new"),
             ("t", 30, 220, "Judgment (in text)", "CITES_TEXT", "new")]
    for key, x, y, title, rel, kind in nodes:
        f.box(key, x, y, 210, 60, title, kind=kind, shape="round")
        f.arrow("j", key, rel, dy=-4)
    f.text(30, 505, "Yellow: from named entities in the judgment text. Others: from structured "
                    "record fields.", 15, MUTED, anchor="start")
    f.save("graph_schema")


def use_cases():
    f = Figure(1100, 640)
    f.body.append(f'<rect x="270" y="14" width="560" height="612" fill="none" stroke="{LINE}" '
                  'stroke-width="1.6"/>')
    f.text(550, 40, "FST Case-Preparation Assistant", 18, bold=True)
    cases = ["Ask a research question", "Upload case papers", "Inspect a cited judgment",
             "Record a hearing and remarks", "Generate the case analysis",
             "See hearing reminders", "Add or revoke a worker laptop", "Rebuild the corpus"]
    for i, c in enumerate(cases):
        f.box(f"u{i}", 380, 60 + i * 70, 340, 50, c, shape="round", kind="ui")
    f.box("l", 40, 200, 150, 60, "Lawyer", kind="ext")
    f.box("a", 910, 460, 150, 60, "Administrator", kind="ext")
    for i in range(6):
        f.line([(190, 230), (380, 85 + i * 70)], head=False)
    for i in (6, 7):
        f.line([(910, 490), (720, 85 + i * 70)], head=False)
    f.save("use_cases")


def classes():
    f = Figure(1240, 940)
    f.cls("svc", 500, 20, 240, "Service", ["corpus, graph", "router, queue", "registry, store"],
          ["start()", "neighbours(id)", "entities_of(id)"])
    f.cls("cor", 20, 260, 240, "Corpus", ["path, content_hash"],
          ["judgment(id)", "unit(id)", "edges()"])
    f.cls("ret", 320, 260, 250, "Retriever", ["mode, depth", "graph_weight"],
          ["search_cases(q)", "search_statutes(q)"])
    f.cls("rou", 640, 260, 250, "Router", ["part_timeout"],
          ["run(question, papers)", "_split(...)"])
    f.cls("sto", 960, 260, 260, "CaseStore", ["cases, hearings, documents"],
          ["add_hearing()", "upcoming()", "due()"])
    f.cls("gra", 20, 520, 250, "CorpusGraph", ["g: MultiDiGraph", "entity_signals"],
          ["related_judgments(id)", "provisions_from_judgments()"])
    f.cls("srl", 320, 520, 250, "StructuredRLM", ["part_timeout"],
          ["run(question, papers)", "sources(issues)"])
    f.cls("que", 640, 520, 250, "JobQueue", ["lease_seconds", "max_attempts"],
          ["submit(), claim()", "complete(), fail()", "wait(ids)"])
    f.cls("wor", 960, 520, 260, "Worker", ["name, done"], ["run_once()", "start(), stop()"])
    f.cls("reg", 640, 760, 250, "Registry", ["online_after"],
          ["add_device(), revoke()", "authenticate(token)"])
    f.cls("rem", 960, 760, 260, "RemoteWorker", ["rejected, refused"],
          ["run_once()", "heartbeat"])
    f.cls("bri", 320, 760, 250, "Brief / Source", ["sections: claims", "sources: label -> ref",
                                                   "dropped_claims"])
    for a, b in (("svc", "cor"), ("svc", "ret"), ("svc", "rou"), ("svc", "sto"), ("ret", "cor"),
                 ("rou", "ret"), ("rou", "que"), ("rou", "srl"), ("ret", "gra"), ("srl", "que"),
                 ("wor", "que"), ("rem", "reg"), ("srl", "bri")):
        f.arrow(a, b)
    f.arrow("rem", "wor", "same job code", dashed=True)
    f.save("classes")


def activity_route():
    f = Figure(1100, 760)
    f.box("start", 520, 14, 60, 40, "", shape="round", kind="data")
    f.box("in", 420, 80, 260, 50, "Question and case papers")
    f.box("d1", 420, 160, 260, 100, "Papers over", "27,000 characters?", shape="diamond",
          kind="new")
    f.box("d2", 420, 300, 260, 100, "Several", "questions?", shape="diamond", kind="new")
    f.box("rlm", 760, 180, 300, 62, "Read the file in parts,", "search each issue found",
          kind="ai")
    f.box("spl", 760, 320, 300, 62, "One queued job per part,", "then join the parts",
          kind="ai")
    f.box("one", 400, 440, 300, 62, "Retrieve, one model call", kind="ai")
    f.box("chk", 400, 550, 300, 62, "Drop claims citing a source", "that was not retrieved")
    f.box("out", 400, 650, 300, 62, "Show the brief with sources", kind="ui")
    f.arrow("start", "in")
    f.arrow("in", "d1")
    f.arrow("d1", "d2", "no", dy=4)
    f.arrow("d1", "rlm", "yes")
    f.arrow("d2", "spl", "yes")
    f.arrow("d2", "one", "no", dy=4)
    f.arrow("one", "chk")
    f.line([(1060, 211), (1080, 211), (1080, 581), (700, 581)])
    f.line([(1060, 351), (1080, 351)], head=False)
    f.arrow("chk", "out")
    f.save("activity_route")


def activity_hearing():
    f = Figure(1100, 300)
    steps = [("Add case and", "next hearing date"), ("Reminder appears", "N days before"),
             ("Hearing held:", "enter bench remarks"), ("Generate analysis", "(research remarks)"),
             ("Document saved", "with citations")]
    for i, (a, b) in enumerate(steps):
        f.box(str(i), 20 + i * 218, 60, 190, 80, a, b, kind="app")
        if i:
            f.arrow(str(i - 1), str(i))
    f.line([(995, 140), (995, 230), (115, 230), (115, 140)], "next date fixed: track it again")
    f.save("activity_hearing")


def states():
    f = Figure(1100, 360)
    f.box("s", 20, 135, 44, 44, "", shape="round", kind="data")
    f.box("q", 160, 130, 180, 56, "queued", shape="round", kind="ui")
    f.box("l", 490, 130, 180, 56, "leased", shape="round", kind="ai")
    f.box("d", 850, 50, 180, 56, "done", shape="round", kind="app")
    f.box("x", 850, 220, 180, 56, "failed", shape="round", kind="new")
    f.arrow("s", "q", "submit")
    f.line([(340, 145), (490, 145)], "claim")
    f.line([(580, 186), (580, 270), (250, 270), (250, 186)],
           "lease expired, device left, or error (attempts left)")
    f.arrow("l", "d", "result accepted")
    f.arrow("l", "x", "3rd failed attempt")
    f.save("states")


def erd():
    f = Figure(1240, 900)
    f.cls("j", 440, 20, 300, "judgments",
          ["PK id", "title, petitioner, respondent", "year, decision_date, bench",
           "outcome, court, source", "operative_order, full_text"])
    f.cls("c", 20, 20, 260, "citations", ["PK key, judgment_id", "citation"])
    f.cls("ch", 940, 20, 280, "chunks (+ chunks_fts)", ["PK id", "kind, source_id",
                                                          "para_from, para_to, text"])
    f.cls("e", 20, 200, 260, "edges", ["PK src, rel, dst", "source_field, detail"])
    f.cls("u", 440, 220, 300, "statute_units", ["PK id", "FK act_id", "number, title, text"])
    f.cls("a", 20, 380, 260, "acts", ["PK id", "title, edition", "replaced_by, replaced_on"])
    f.cls("am", 440, 390, 300, "amendments", ["FK act_id, unit_id", "kind, instrument, date"])
    f.cls("en", 940, 200, 280, "entities", ["PK judgment_id, type, norm",
                                            "text, mentions, role, context"])
    f.cls("li", 940, 330, 280, "links", ["PK judgment_id, rel, target"])
    f.cls("st", 940, 460, 280, "treatments / arguments", ["src, dst, citation, treatment",
                                                          "judgment_id, side, text"])
    f.cls("ca", 20, 640, 260, "cases", ["PK id", "title, number, court, client",
                                        "papers, closed, remind_days"])
    f.cls("he", 340, 640, 260, "hearings", ["PK id", "FK case_id", "date, remarks"])
    f.cls("do", 660, 640, 260, "documents", ["PK id", "FK case_id, hearing_id",
                                             "route, markdown"])
    f.cls("dv", 960, 640, 260, "devices", ["PK name", "token_hash, allowed_cidr",
                                           "revoked, last_seen, info"])
    for a, b, label in (("c", "j", "n..1"), ("ch", "j", "n..1"), ("u", "a", "n..1"),
                        ("am", "u", "n..1"), ("en", "j", "n..1"), ("li", "j", "n..1"),
                        ("st", "j", "n..1"), ("he", "ca", "n..1"), ("do", "he", "n..1")):
        f.arrow(a, b, label)
    f.arrow("e", "j", "src")
    f.text(20, 610, "cases.db and registry.db (private, hub only)", 16, MUTED, anchor="start")
    f.text(20, 880, "corpus.db (public), entities.db and structure.db (derived from it) are "
                    "rebuilt by commands.", 15, MUTED, anchor="start")
    f.save("erd")


def sequences():
    sequence("seq_research", ["Lawyer", "Web app", "Router", "Retriever", "Job queue", "Worker"], [
        (0, 1, "question"), (1, 2, "run()"), (2, 2, "split into parts"),
        (2, 3, "gather sources per part"), (3, 2, "provisions and cases", "return"),
        (2, 4, "submit one job per part"), (5, 4, "claim"), (5, 5, "model call"),
        (5, 4, "result", "return"), (4, 2, "all results", "return"),
        (2, 2, "join parts, check citations"), (2, 1, "cited brief", "return"),
        (1, 0, "brief and sources", "return")], width=1200)
    sequence("seq_analysis", ["Lawyer", "Web app", "CaseStore", "Router", "Model server"], [
        (0, 1, "save remarks"), (1, 2, "set_remarks()"), (0, 1, "Generate analysis"),
        (1, 2, "case, hearing, next date"), (2, 1, "records", "return"),
        (1, 3, "run(remarks, papers)"), (3, 4, "chat completion"),
        (4, 3, "brief (JSON)", "return"), (3, 1, "checked brief", "return"),
        (1, 2, "save_document()"), (1, 0, "analysis document", "return")])
    sequence("seq_worker", ["Administrator", "Hub", "Worker laptop", "Model server"], [
        (0, 1, "add-device NAME --cidr"), (1, 0, "token, shown once", "return"),
        (0, 2, "start worker with token"), (2, 3, "which model?"),
        (2, 1, "claim job (token, model)"), (1, 1, "check token, address, model"),
        (1, 2, "job", "return"), (2, 3, "chat completion"), (2, 1, "heartbeat"),
        (2, 1, "complete(result)"), "A device silent for 45 s loses its jobs back to the queue"])


if __name__ == "__main__":
    for draw in (context_diagram, dfd_level1, architecture, deployment, target_deployment,
                 ner_pipeline, graph_schema, use_cases, classes, activity_route,
                 activity_hearing, states, erd, sequences):
        draw()
        print(draw.__name__)
