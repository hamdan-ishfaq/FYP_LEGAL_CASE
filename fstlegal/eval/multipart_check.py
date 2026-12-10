"""Multi-part questions: one call against the split route (router, D-010).

Each test prompt joins the first two legal questions of an FST judgment's headnote
("1. ... 2. ..."), with that judgment hidden. Gold provisions are those it applied.
Both pipelines use the same retriever and model; the split route runs each part as a
job on the queue (here one local worker) and then relates the answers in one call.

Run (with ``python scripts/serve.py chat`` running):
``python -m fstlegal.eval.multipart_check --sample 30 --out docs/reports/multipart.json``
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from statistics import mean

from ..cluster.queue import JobQueue
from ..cluster.worker import Worker
from ..llm.client import ChatClient
from ..pipeline.baseline import SECTIONS
from ..pipeline.router import Router
from ..retrieval.graph import CorpusGraph
from ..retrieval.store import Corpus
from .baseline_check import make_retriever


def score(brief, gold: set[str]) -> dict:
    if brief is None:
        return {"claims_kept": 0, "claims_removed": 0, "gold_cited": 0}
    kept = [c for s in SECTIONS for c in brief.sections[s]]
    cited = {brief.sources[lbl].ref_id for c in kept for lbl in c["sources"]}
    return {"claims_kept": len(kept), "claims_removed": len(brief.dropped_claims),
            "gold_cited": len(gold & cited)}


def run(sample: int, seed: int, server: str, mode: str, embed_url: str | None,
        partial: Path | None = None) -> dict:
    corpus = Corpus()
    graph = CorpusGraph(corpus)
    retriever = make_retriever(corpus, graph, mode, embed_url)
    llm = ChatClient(server)
    queue = JobQueue()
    worker = Worker(queue, ChatClient(server), "local-1").start()
    r = Router(corpus, retriever, llm, queue)
    def gold_of(jid: str) -> set[str]:
        return {u for u in graph.provisions_applied(jid) if u in graph.units_with_text}

    # only judgments with two questions and at least one provision to score against
    ids = [j for j in corpus.judgment_ids_with_questions("fst")
           if len(corpus.judgment(j)["questions"]) >= 2 and gold_of(j)]
    ids = sorted(random.Random(seed).sample(ids, min(sample, len(ids))))
    rows = []
    try:
        for jid in ids:
            qs = corpus.judgment(jid)["questions"][:2]
            prompt = f"1. {qs[0]}\n2. {qs[1]}"
            gold = gold_of(jid)
            row = {"judgment": jid, "prompt": prompt, "gold": len(gold)}
            for route in ("single", "split"):
                try:
                    out = r.run(prompt, exclude={jid}, route=route)
                    row[route] = {**score(out.brief, gold), "seconds": round(out.seconds, 1),
                                  "tokens": out.tokens, "workers": out.workers}
                except (json.JSONDecodeError, TimeoutError) as e:
                    row[route] = {**score(None, gold), "error": type(e).__name__}
            rows.append(row)
            if partial:  # so a run stopped early still leaves its results
                partial.write_text(json.dumps(rows), encoding="utf-8")
            print(f"{jid}: single {row['single'].get('gold_cited')}/{len(gold)}, "
                  f"split {row['split'].get('gold_cited')}/{len(gold)}", flush=True)
    finally:
        worker.stop()
    with_gold = [x for x in rows if x["gold"]]
    summary = {}
    for route in ("single", "split"):
        rs = [x[route] for x in rows]
        summary[route] = {
            "gold_provision_recall": sum(x[route]["gold_cited"] for x in with_gold)
            / max(1, sum(x["gold"] for x in with_gold)),
            "mean_claims_kept": mean(x["claims_kept"] for x in rs),
            "share_of_claims_removed": sum(x["claims_removed"] for x in rs)
            / max(1, sum(x["claims_kept"] + x["claims_removed"] for x in rs)),
            "mean_seconds": mean(x.get("seconds", 0) for x in rs),
            "mean_tokens": mean(x.get("tokens", 0) for x in rs),
            "errors": sum("error" in x for x in rs),
        }
    return {"retrieval": mode, "corpus_hash": corpus.content_hash, "seed": seed,
            "summary": summary, "runs": rows}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", type=int, default=30)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--server", default="http://127.0.0.1:8080")
    parser.add_argument("--retrieval", default="bm25+graph")
    parser.add_argument("--embed-url")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    partial = args.out.with_suffix(".partial.json") if args.out else None
    result = run(args.sample, args.seed, args.server, args.retrieval, args.embed_url, partial)
    print(json.dumps(result["summary"], indent=2))
    if args.out:
        args.out.write_text(json.dumps(result, indent=2), encoding="utf-8")
        partial.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
