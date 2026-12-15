"""The browser app: research, the case workflow, the cluster and the measured results.

    python -m fstlegal.webapp            # http://127.0.0.1:8501

It serves one page (app/web/static) and a JSON API over `Service`. It listens on this
laptop only. Model calls run one at a time in the background (one GPU slot); the page polls
for the result.

Safety measures in this layer:
- bound to 127.0.0.1, and requests whose Host is not this laptop are refused (stops DNS
  rebinding from a web page);
- state-changing requests must be JSON from this origin (stops cross-site form posts);
- a strict Content-Security-Policy: no outside scripts, styles, fonts or frames;
- model output and case text are inserted as text, never as HTML (app.js).
"""

from __future__ import annotations

import base64
import binascii
import json
import os
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .pipeline.baseline import SECTIONS, render
from .pipeline.router import choose_route
from .rlm.deep import DeepRLM
from .service import Service
from .workflow.analysis import generate
from .workflow.extract import paper_text

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "web" / "static"
REPORTS = ROOT / "docs" / "reports"
PORT = int(os.environ.get("FSTLEGAL_WEB_PORT", "8501"))
ALLOWED_HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; font-src 'self'; "
       "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
       "form-action 'self'")


# ---------------------------------------------------------------- background tasks

class Tasks:
    """Model work runs on one thread, in order; the page polls by id."""

    def __init__(self) -> None:
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.items: dict[str, dict] = {}
        self.lock = threading.Lock()

    def submit(self, kind: str, fn, *args) -> str:
        tid = uuid.uuid4().hex[:12]
        with self.lock:
            self.items[tid] = {"id": tid, "kind": kind, "state": "queued",
                               "submitted": time.time(), "result": None, "error": None}

        def run() -> None:
            self._set(tid, state="running", started=time.time())
            try:
                self._set(tid, state="done", result=fn(*args), finished=time.time())
            except Exception as e:  # shown to the user; the server keeps running
                self._set(tid, state="failed", error=str(e), finished=time.time())

        self.pool.submit(run)
        return tid

    def _set(self, tid: str, **kw) -> None:
        with self.lock:
            self.items[tid].update(kw)

    def get(self, tid: str) -> dict | None:
        with self.lock:
            t = self.items.get(tid)
            if t is None:
                return None
            ahead = sum(1 for o in self.items.values()
                        if o["state"] == "queued" and o["submitted"] < t["submitted"])
            return {**t, "ahead": ahead}


# ---------------------------------------------------------------- serialising

def brief_json(svc: Service, brief) -> dict | None:
    if brief is None:
        return None
    return {
        "question": brief.question,
        "sections": {name: brief.sections.get(name, []) for name in SECTIONS},
        "sources": [{"label": s.label, "citation": s.citation, "text": s.text,
                     "ref_id": s.ref_id, "law_since": s.law_since,
                     "is_case": svc.corpus.judgment(s.ref_id) is not None,
                     "treatment": svc.treatment_counts(s.ref_id)}
                    for s in sorted(brief.sources.values(), key=_label_key)],
        "dropped": len(brief.dropped_claims),
        "markdown": render(brief),
    }


def _label_key(s) -> tuple:
    return (s.label[0], int(s.label[1:]) if s.label[1:].isdigit() else 0)


def routed_json(svc: Service, routed) -> dict:
    return {
        "route": routed.route, "seconds": round(routed.seconds, 1), "tokens": routed.tokens,
        "workers": routed.workers, "note": routed.note,
        "brief": brief_json(svc, routed.brief),
        "parts": [{"question": q, "brief": brief_json(svc, b)}
                  for q, b in zip(routed.parts, routed.part_briefs, strict=False)],
    }


def summary(name: str) -> dict | None:
    p = REPORTS / name
    if not p.exists():
        return None
    d = json.loads(p.read_text())
    return d["summary"] if isinstance(d, dict) else None


def results() -> dict:
    def row(label, name):
        s = summary(name)
        return s and {"setup": label, "runs": s["runs"],
                      "found": round(s["gold_provision_recall"], 3),
                      "removed": round(s["share_of_claims_removed"], 3),
                      "seconds": round(s["mean_seconds"]), "tokens": round(s["mean_tokens"])}

    short = [row("LLM alone", "closed_book_verification.json"),
             row("Vanilla RAG", "vanilla_rag_headnotes.json"),
             row("Graph RAG", "baseline_headnotes.json")]
    long = [row("LLM alone", "long_closed.json"), row("Vanilla RAG", "long_vanilla.json"),
            row("Graph RAG", "long_graph.json"),
            row("Graph RAG + structured RLM", "long_srlm.json")]
    multipart = None
    mp = REPORTS / "multipart.json"
    if mp.exists():
        rows = json.loads(mp.read_text())
        gold = sum(r["gold"] for r in rows) or 1
        multipart = {k: {"found": round(sum(r[k]["gold_cited"] for r in rows) / gold, 3),
                         "seconds": round(sum(r[k]["seconds"] for r in rows) / len(rows))}
                     for k in ("single", "split")}
        multipart["runs"] = len(rows)
    ner = REPORTS / "ner_eval.json"
    return {"short": [r for r in short if r], "long": [r for r in long if r],
            "multipart": multipart,
            "ner": json.loads(ner.read_text())["test"] if ner.exists() else None,
            "retrieval": [{"setup": "BM25", "recall10": 0.240},
                          {"setup": "Dense", "recall10": 0.209},
                          {"setup": "Hybrid (vanilla)", "recall10": 0.239},
                          {"setup": "BM25 + graph", "recall10": 0.677},
                          {"setup": "Hybrid + graph", "recall10": 0.685}]}


# ---------------------------------------------------------------- the app

class ResearchIn(BaseModel):
    question: str = Field(min_length=3, max_length=4000)
    papers: str = Field(default="", max_length=400_000)
    route: str = "auto"  # auto | single | split | rlm
    check: bool = False  # check every claim against its sources (FR-13); one call a claim


class CaseIn(BaseModel):
    title: str = Field(min_length=2, max_length=300)
    number: str = Field(default="", max_length=100)
    client: str = Field(default="", max_length=200)
    papers: str = Field(default="", max_length=400_000)
    next_hearing: str | None = None


class HearingIn(BaseModel):
    date: str
    remarks: str = Field(default="", max_length=20_000)


class RemarksIn(BaseModel):
    remarks: str = Field(max_length=20_000)


class PapersIn(BaseModel):
    papers: str = Field(max_length=400_000)


class FileIn(BaseModel):
    name: str = Field(max_length=300)
    data: str = Field(max_length=14_000_000)  # base64


class RemindIn(BaseModel):
    days: int = Field(ge=0, le=60)


def create_app(svc: Service | None = None) -> FastAPI:
    app = FastAPI(title="FST research", docs_url=None, redoc_url=None, openapi_url=None)
    state = {"svc": svc}
    tasks = Tasks()

    def S() -> Service:
        if state["svc"] is None:
            state["svc"] = Service.start()
        return state["svc"]

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if request.headers.get("host") not in ALLOWED_HOSTS and not app.state.testing:
            return PlainTextResponse("This app only answers on this laptop.", 403)
        if request.method not in ("GET", "HEAD"):
            ctype = request.headers.get("content-type", "")
            origin = request.headers.get("origin")
            if not ctype.startswith("application/json") or (
                    origin and origin.split("://", 1)[-1] not in ALLOWED_HOSTS
                    and not app.state.testing):
                return PlainTextResponse("Refused: not a request from this app.", 403)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cache-Control"] = "no-store"
        return response

    app.state.testing = False

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/favicon.ico")
    def favicon():
        return PlainTextResponse("", 204)

    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    # status
    @app.get("/api/status")
    def status():
        s = S()
        try:
            online = httpx.get(f"{s.llm_url}/health", timeout=2).status_code == 200
        except httpx.HTTPError:
            online = False
        return {"model_online": online, "model_url": s.llm_url, "retrieval": s.mode,
                "counts": {k: len(s.corpus.judgment_ids(k)) for k in ("fst", "referred", "sc")},
                "hub_port": s.hub_port, "today": date.today().isoformat()}

    # research
    @app.post("/api/research")
    def research(body: ResearchIn):
        s = S()
        route = body.route if body.route in ("single", "split", "rlm") else None
        if route is None:
            route = choose_route(body.question, body.papers, use_rlm=False)
        if route == "rlm" and not body.papers.strip():
            raise HTTPException(400, "Reading the whole file needs case papers.")
        def run():
            routed = s.router.run(body.question.strip(), body.papers, route=route)
            checked = None
            if body.check and routed.brief:
                verifier = DeepRLM(s.corpus, s.router.retriever, s.queue, {"verify"})
                unsupported, partly = verifier.verify(routed.brief)
                checked = {"unsupported": unsupported, "partly": partly}
            return {**routed_json(s, routed), "checked": checked}
        return {"task": tasks.submit("research", run), "route": route}

    @app.post("/api/extract")
    def extract(body: FileIn):
        try:
            data = base64.b64decode(body.data, validate=True)
        except binascii.Error as e:
            raise HTTPException(400, "the file did not arrive intact") from e
        return {"text": paper_text(body.name, data)}

    @app.get("/api/tasks/{tid}")
    def task(tid: str):
        t = tasks.get(tid)
        if t is None:
            raise HTTPException(404, "no such task")
        return t

    @app.get("/api/judgments/{jid}")
    def judgment(jid: str):
        s = S()
        j = s.corpus.judgment(jid)
        if j is None:
            raise HTTPException(404, "no such judgment")
        return {"id": jid, "label": s.judgment_label(jid), "title": j["title"],
                "year": j["year"], "outcome": j["outcome"], "summary": j["summary"],
                "citations": j["citations"], "court": j["court"], **s.neighbours(jid)}

    # cases (Layer 2)
    @app.get("/api/cases")
    def cases():
        s = S()
        return {"cases": s.store.cases(), "upcoming": s.store.upcoming(7), "due": s.store.due()}

    @app.post("/api/cases")
    def add_case(body: CaseIn):
        s = S()
        cid = s.store.add_case(body.title, body.number, client=body.client, papers=body.papers)
        if body.next_hearing:
            try:
                s.store.add_hearing(cid, body.next_hearing)
            except ValueError as e:
                raise HTTPException(400, str(e)) from e
        return {"id": cid}

    @app.get("/api/cases/{cid}")
    def case(cid: int):
        s = S()
        c = s.store.case(cid)
        if c is None:
            raise HTTPException(404, "no such case")
        return {"case": c, "hearings": s.store.hearings(cid),
                "documents": s.store.documents(cid)}

    @app.put("/api/cases/{cid}/papers")
    def save_papers(cid: int, body: PapersIn):
        s = S()
        if s.store.case(cid) is None:
            raise HTTPException(404, "no such case")
        s.store.update_case(cid, papers=body.papers)
        return {"ok": True}

    @app.put("/api/cases/{cid}/reminder")
    def set_reminder(cid: int, body: RemindIn):
        s = S()
        if s.store.case(cid) is None:
            raise HTTPException(404, "no such case")
        s.store.update_case(cid, remind_days=body.days)
        return {"ok": True}

    @app.post("/api/cases/{cid}/hearings")
    def add_hearing(cid: int, body: HearingIn):
        try:
            return {"id": S().store.add_hearing(cid, body.date, body.remarks)}
        except ValueError as e:
            raise HTTPException(400, str(e)) from e

    @app.put("/api/hearings/{hid}/remarks")
    def set_remarks(hid: int, body: RemarksIn):
        s = S()
        if s.store.hearing(hid) is None:
            raise HTTPException(404, "no such hearing")
        s.store.set_remarks(hid, body.remarks)
        return {"ok": True}

    @app.post("/api/cases/{cid}/hearings/{hid}/analysis")
    def analysis(cid: int, hid: int):
        s = S()
        h = s.store.hearing(hid)
        if h is None or h["case_id"] != cid:
            raise HTTPException(404, "no such hearing for this case")
        if not h["remarks"].strip():
            raise HTTPException(400, "Enter the bench's remarks for this hearing first.")

        def run():
            doc_id, md = generate(s.store, s.router, cid, hid)
            return {"document": doc_id, "markdown": md}
        return {"task": tasks.submit("analysis", run)}

    # cluster and results
    @app.get("/api/cluster")
    def cluster():
        s = S()
        devices = [{k: d[k] for k in ("name", "revoked", "online", "address", "allowed_cidr",
                                      "last_seen")} for d in s.registry.devices()]
        return {"devices": devices, "queue": s.queue.stats(), "hub_port": s.hub_port,
                "local_workers": [w.name for w in s.workers],
                "rehearsal": json.loads((REPORTS / "cluster_rehearsal.json").read_text())
                if (REPORTS / "cluster_rehearsal.json").exists() else None}

    @app.get("/api/results")
    def get_results():
        return results()

    @app.exception_handler(ValueError)
    def value_error(_, e: ValueError):
        return JSONResponse({"detail": str(e)}, 400)

    return app


def main() -> None:
    import uvicorn
    if os.environ.get("FSTLEGAL_DIE_WITH_SUPERVISOR"):
        from .cluster.coord import die_with_supervisor
        die_with_supervisor()
    svc = Service.start()
    print(f"FST research: http://127.0.0.1:{PORT}  (this laptop only)")
    uvicorn.run(create_app(svc), host="127.0.0.1", port=PORT, log_level="warning")


if __name__ == "__main__":
    main()

