"""Do the entity edges help retrieval (D-014)? The leave-one-out evaluation with the graph
using none, each, and all of the entity signals.

    python -m fstlegal.eval.entity_effect      # writes docs/reports/retrieval_entities.json

Needs data/build/entities.db (python -m fstlegal.corpus.ner extract). CPU only.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..retrieval.graph import CorpusGraph
from ..retrieval.hybrid import Retriever
from ..retrieval.store import Corpus
from .retrieval_eval import build_queries, evaluate

OUT = Path(__file__).resolve().parents[2] / "docs" / "reports" / "retrieval_entities.json"
SETUPS = {"record links only": (), "+ references in text": ("refers",),
          "+ departments": ("orgs",), "+ both": ("refers", "orgs")}
WORTH_IT = 0.005  # a smaller change in recall@10 is not worth a second kind of edge


def main() -> None:
    corpus = Corpus()
    # the answer key comes from the record fields only, whatever retrieval may use
    queries = build_queries(corpus, CorpusGraph(corpus))
    rows = []
    for name, signals in SETUPS.items():
        metrics = evaluate(Retriever(corpus, CorpusGraph(corpus, signals), mode="bm25+graph"),
                           queries)
        rows.append({"setup": name, "signals": list(signals),
                     "recall10": next(v for k, v in metrics.items() if k == "recall@10"),
                     "metrics": metrics})
        print(name, metrics, flush=True)
    base, best = rows[0], max(rows[1:], key=lambda r: r["recall10"])
    gain = best["recall10"] - base["recall10"]
    if gain >= WORTH_IT:
        verdict = f"Best with entity links: {best['setup']} (+{gain:.3f})."
    else:
        verdict = ("Entity links did not improve search here, so ranking uses the record "
                   "links. The entities are used for reading and browsing judgments.")
    note = (f"{len(queries):,} leave-one-out queries, BM25 plus graph; the answer key is the "
            "provisions in the record fields. " + verdict)
    OUT.write_text(json.dumps({"corpus_hash": corpus.content_hash, "queries": len(queries),
                               "rows": rows, "verdict": verdict, "note": note,
                               "adopted": best["signals"] if gain >= WORTH_IT else []},
                              indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
