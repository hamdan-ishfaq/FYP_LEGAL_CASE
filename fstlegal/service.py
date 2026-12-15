"""Everything the app needs, started once: corpus, graph, retriever, router, the job queue
with a local worker, the hub for trusted laptops (optional) and the case store.

Settings come from the environment so the same code runs on the hub and in tests:

    FSTLEGAL_LLM        chat server, default http://127.0.0.1:8080
    FSTLEGAL_RETRIEVAL  retrieval mode, default bm25+graph (hybrid+graph needs FSTLEGAL_EMBED)
    FSTLEGAL_EMBED      embeddings server, e.g. http://127.0.0.1:8081
    FSTLEGAL_ENTITIES   entity edges retrieval may use: refers,orgs (default none, D-014)
    FSTLEGAL_HUB_PORT   if set, trusted laptops can take jobs on this port (D-005)
    FSTLEGAL_ADMIN_TOKEN  token for the hub's /nodes page
    FSTLEGAL_LOCAL_WORKERS  workers on this laptop's own model server, default 1
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from .cluster.hub import DEFAULT_DIR, serve_in_thread
from .cluster.queue import JobQueue
from .cluster.registry import Registry
from .cluster.worker import Worker
from .llm.client import ChatClient
from .pipeline.router import Router
from .retrieval.graph import CorpusGraph
from .retrieval.hybrid import build_retriever
from .retrieval.store import Corpus
from .rlm.structured import StructuredRLM
from .workflow.store import DEFAULT_PATH as CASES_DB
from .workflow.store import CaseStore

# What a standby copies from the master (SRS FR-42)
STATE_FILES = {"cases.db": CASES_DB, "registry.db": DEFAULT_DIR / "registry.db"}


@dataclass
class Service:
    corpus: Corpus
    graph: CorpusGraph
    router: Router
    queue: JobQueue
    registry: Registry
    store: CaseStore
    llm_url: str
    mode: str
    hub_port: int | None = None
    workers: list[Worker] = field(default_factory=list)

    @classmethod
    def start(cls, env: dict | None = None) -> Service:
        env = os.environ if env is None else env
        llm_url = env.get("FSTLEGAL_LLM", "http://127.0.0.1:8080")
        mode = env.get("FSTLEGAL_RETRIEVAL", "bm25+graph")
        corpus = Corpus()
        signals = tuple(x for x in env.get("FSTLEGAL_ENTITIES", "").split(",") if x)
        graph = CorpusGraph(corpus, signals)
        retriever = build_retriever(corpus, graph, mode, env.get("FSTLEGAL_EMBED"))
        queue = JobQueue()
        workers = [Worker(queue, ChatClient(llm_url), f"local-{i + 1}").start()
                   for i in range(int(env.get("FSTLEGAL_LOCAL_WORKERS", "1")))]
        DEFAULT_DIR.mkdir(parents=True, exist_ok=True)
        registry = Registry(DEFAULT_DIR / "registry.db")
        port = int(env["FSTLEGAL_HUB_PORT"]) if env.get("FSTLEGAL_HUB_PORT") else None
        if port:
            serve_in_thread(queue, registry, "0.0.0.0", port, env.get("FSTLEGAL_ADMIN_TOKEN"),
                            ChatClient(llm_url).model_name(), STATE_FILES)
        rlm = StructuredRLM(corpus, retriever, ChatClient(llm_url), queue)  # D-012
        router = Router(corpus, retriever, ChatClient(llm_url), queue, rlm=rlm)
        return cls(corpus, graph, router, queue, registry, CaseStore(), llm_url, mode, port,
                   workers)

    def judgment_label(self, jid: str) -> str:
        j = self.corpus.judgment(jid)
        if not j:
            return jid
        cite = j["citations"][0] if j["citations"] else jid
        return f"{cite}: {j['title'][:90]} ({j['outcome'] or 'outcome unknown'})"

    def neighbours(self, jid: str) -> dict:
        """What the graph links to a judgment, with readable labels."""
        from .pipeline.baseline import unit_citation
        return {
            "provisions_applied": [unit_citation(self.corpus, u)
                                   for u in self.graph.provisions_applied(jid)],
            "precedents_cited": [self.judgment_label(p) if self.corpus.judgment(p) else p
                                 for p in self.graph.precedents_cited(jid)],
            "related": [self.judgment_label(j) for j, _ in
                        self.graph.related_judgments(jid)[:8]],
            "entities": self.entities_of(jid),
            **self.structure_of(jid),
        }

    def structure_of(self, jid: str) -> dict:
        """Each side's arguments, the points and principles, and how later judgments treated
        this one (D-013). Empty until `python -m fstlegal.corpus.structure` is run."""
        from .corpus.structure import load
        out = {"arguments": {}, "points": [], "principles": [], "treated_by": []}
        con = load()
        if con is None:
            return out
        for r in con.execute("SELECT side, text FROM arguments WHERE judgment_id = ? "
                             "ORDER BY ord", (jid,)):
            out["arguments"].setdefault(r["side"], []).append(r["text"])
        for r in con.execute("SELECT kind, text FROM statements WHERE judgment_id = ?", (jid,)):
            out["points" if r["kind"] == "point" else "principles"].append(r["text"])
        out["treated_by"] = [
            {"by_judgment": self.judgment_label(r["src"]), "treatment": r["treatment"],
             "context": r["context"]}
            for r in con.execute("SELECT src, treatment, context FROM treatments "
                                 "WHERE dst = ? AND treatment != 'referred'", (jid,))]
        con.close()
        return out

    def treatment_counts(self, jid: str) -> dict[str, int]:
        """How often later judgments followed, distinguished, ... this one."""
        from .corpus.structure import load
        con = load()
        if con is None:
            return {}
        counts = dict(con.execute(
            "SELECT treatment, COUNT(*) FROM treatments WHERE dst = ? AND treatment IN "
            "('followed', 'distinguished', 'not_followed') GROUP BY treatment", (jid,)).fetchall())
        con.close()
        return counts

    def entities_of(self, jid: str, limit: int = 12) -> dict[str, list[dict]]:
        """Named entities found in the judgment's text (D-014), most mentioned first.
        Empty until `python -m fstlegal.corpus.ner extract` is run."""
        from .corpus import ner
        con = ner.load()
        if con is None:
            return {}
        out: dict[str, list[dict]] = {}
        for r in con.execute("SELECT type, text, role, mentions, context FROM entities WHERE "
                             "judgment_id = ? ORDER BY type, mentions DESC", (jid,)):
            items = out.setdefault(r["type"], [])
            if len(items) < limit:
                items.append({k: r[k] for k in ("text", "role", "mentions", "context")})
        con.close()
        return out
