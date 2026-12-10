"""Combining keyword, dense and graph retrieval.

``Retriever`` is the retrieval API every later stage uses. Its ``mode`` picks
which signals are used, so the evaluation can compare them on equal terms.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from .dense import HttpEmbedder, VectorIndex
from .graph import CorpusGraph
from .lexical import bm25_search
from .store import ChunkHit, Corpus

RRF_K = 60  # standard reciprocal-rank-fusion constant
# Statute search is widened with the provisions applied by judgments that match the
# query. Only service-law judgments are used for that: the tribunal's own and the
# cases it refers to. Supreme Court judgments at large mostly apply other law
# (criminal, tax, land), and taking them in lowered recall@10 on the leave-one-out
# set from 0.65 to 0.60 (docs/reports/retrieval_tuning.md).
LAW_COLLECTIONS = ("fst", "referred")
# Weight of that graph ranking against each text ranking in the fusion. Recall@10
# was flat for weights 1.5 to 3; 1.0 was clearly lower.
GRAPH_WEIGHT = 2.0
MODES = ("bm25", "dense", "hybrid", "hybrid+graph", "bm25+graph")


def rrf(rankings: list[list[str]], weights: list[float] | None = None) -> list[tuple[str, float]]:
    """Reciprocal rank fusion of several ranked ID lists."""
    weights = weights or [1.0] * len(rankings)
    scores: dict[str, float] = defaultdict(float)
    for ranking, w in zip(rankings, weights, strict=True):
        for rank, item in enumerate(ranking):
            scores[item] += w / (RRF_K + rank + 1)
    return sorted(scores.items(), key=lambda x: -x[1])


def _sources(hits: list[ChunkHit]) -> list[str]:
    """Distinct source IDs in rank order."""
    return list(dict.fromkeys(h.source_id for h in hits))


@dataclass
class Ranked:
    id: str
    score: float
    passages: list[ChunkHit]  # best matching chunks of this source, if any


class Retriever:
    def __init__(self, corpus: Corpus, graph: CorpusGraph | None = None,
                 index: VectorIndex | None = None, embedder: HttpEmbedder | None = None,
                 mode: str = "bm25+graph", depth: int = 50,
                 law_collections: tuple[str, ...] | None = LAW_COLLECTIONS,
                 graph_weight: float = GRAPH_WEIGHT):
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        if "dense" in mode or mode.startswith("hybrid"):
            if index is None or embedder is None:
                raise ValueError(f"mode {mode!r} needs a vector index and an embedder")
        self.corpus = corpus
        self.graph = graph or CorpusGraph(corpus)
        self.index = index
        self.embedder = embedder
        self.mode = mode
        self.depth = depth
        self.law_collections = law_collections
        self.graph_weight = graph_weight
        self._allowed: dict[tuple[str, ...], set[str]] = {}

    def _allowed_ids(self, collections: tuple[str, ...]) -> set[str]:
        if collections not in self._allowed:
            self._allowed[collections] = {
                j for c in collections for j in self.corpus.judgment_ids(c)}
        return self._allowed[collections]

    def _text_hits(self, query: str, kind: str, exclude: set[str],
                   collections: tuple[str, ...] | None = None) -> list[list[ChunkHit]]:
        lists = []
        if self.mode in ("bm25", "hybrid", "hybrid+graph", "bm25+graph"):
            lists.append(bm25_search(self.corpus, query, self.depth, kind, exclude,
                                     collections))
        if self.mode in ("dense", "hybrid", "hybrid+graph"):
            qv = self.embedder.embed_query(query)
            allowed = self._allowed_ids(collections) if collections else None
            lists.append(self.index.search(qv, self.depth, kind, exclude, allowed))
        return lists

    def _rank(self, lists: list[list[ChunkHit]], extra: list[list[str]] | None = None,
              k: int = 10, extra_weight: float = 1.0) -> list[Ranked]:
        extra = extra or []
        rankings = [_sources(hits) for hits in lists] + extra
        fused = rrf(rankings, [1.0] * len(lists) + [extra_weight] * len(extra))
        passages: dict[str, list[ChunkHit]] = defaultdict(list)
        for hits in lists:
            for h in hits:
                if all(p.chunk_id != h.chunk_id for p in passages[h.source_id]):
                    passages[h.source_id].append(h)
        return [Ranked(i, s, passages.get(i, [])[:3]) for i, s in fused[:k]]

    def search_cases(self, query: str, k: int = 10, exclude: set[str] | None = None,
                     collections: tuple[str, ...] | None = None) -> list[Ranked]:
        """Judgments relevant to the query, best first. ``collections`` limits
        the result to those case collections (fst, referred, sc)."""
        exclude = exclude or set()
        lists = self._text_hits(query, "judgment", exclude, collections)
        extra = None
        if self.mode.endswith("+graph"):
            # judgments linked through shared provisions/precedents to the top text hits
            seeds = _sources(lists[0])[:5] if lists else []
            allowed = self._allowed_ids(collections) if collections else None
            linked: dict[str, float] = defaultdict(float)
            for seed in seeds:
                for other, w in self.graph.related_judgments(seed, exclude):
                    if allowed is None or other in allowed:
                        linked[other] += w
            extra = [sorted(linked, key=lambda x: -linked[x])]
        return self._rank(lists, extra, k)

    def search_statutes(self, query: str, k: int = 10,
                        exclude_judgments: set[str] | None = None) -> list[Ranked]:
        """Statute units relevant to the query, best first. With graph modes,
        units applied by the most relevant judgments are fused in."""
        exclude_judgments = exclude_judgments or set()
        lists = self._text_hits(query, "statute", set())
        extra = None
        if self.mode.endswith("+graph"):
            cases = self.search_cases(query, k=10, exclude=exclude_judgments,
                                      collections=self.law_collections)
            weighted = [(c.id, 1 / (rank + 1)) for rank, c in enumerate(cases)]
            extra = [[u for u, _ in self.graph.provisions_from_judgments(weighted)]]
        return self._rank(lists, extra, k, self.graph_weight)


def build_retriever(corpus: Corpus, graph: CorpusGraph, mode: str = "bm25+graph",
                    embed_url: str | None = None) -> Retriever:
    """The retriever for ``mode``. Dense modes search statutes and the fst and referred
    judgments (the cached index); BM25 still covers every collection."""
    index = embedder = None
    if "dense" in mode or mode.startswith("hybrid"):
        from .dense import QWEN3_QUERY_PREFIX
        embedder = HttpEmbedder(embed_url or "http://127.0.0.1:8081", "embedding",
                                query_prefix=QWEN3_QUERY_PREFIX)
        index = VectorIndex.build(corpus, embedder, corpus.path.parent, ("fst", "referred"))
    return Retriever(corpus, graph, index, embedder, mode=mode)
