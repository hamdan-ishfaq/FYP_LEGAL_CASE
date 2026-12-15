"""The corpus knowledge graph (Decision D-003).

Nodes are judgments, statute units, acts, judges, courts, keywords, outcomes,
external cases, and the organisations and people found in the judgments' text.

Two kinds of edge, never mixed:
- from a source field in ``corpus.db``: APPLIES, CITES, DECIDED_BY, ... ;
- from named entities in the judgment text (``corpus.ner``, D-014): REFERS_TO (a
  provision), CITES_TEXT (a judgment), MENTIONS_ORG, HAS_RESPONDENT, HAS_COUNSEL.

``entity_signals`` says which entity edges retrieval may use: "refers" (provisions and
cases named in the text count like applied and cited ones) and "orgs" (judgments about the
same department are related). The evaluation measures each.
"""

from __future__ import annotations

from collections import Counter, defaultdict

import networkx as nx

from ..corpus import ner
from .store import Corpus

ENTITY_SIGNALS = ("refers", "orgs")


def node_type(node: str) -> str:
    if node.startswith("J-"):
        return "judgment"
    if node.startswith("EXT:"):
        return "external_case"
    if node.startswith("JUDGE:"):
        return "judge"
    if node.startswith("KW:"):
        return "keyword"
    if node.startswith("OUTCOME:"):
        return "outcome"
    if node.startswith("COURT:"):
        return "court"
    if node.startswith("ORG:"):
        return "organisation"
    if node.startswith("PERSON:"):
        return "person"
    return "statute_unit" if ":" in node else "act"


class CorpusGraph:
    def __init__(self, corpus: Corpus, entity_signals: tuple[str, ...] = (),
                 entities_path=ner.DEFAULT_PATH):
        unknown = set(entity_signals) - set(ENTITY_SIGNALS)
        if unknown:
            raise ValueError(f"unknown entity signals {sorted(unknown)}")
        self.entity_signals = set(entity_signals)
        self.g = nx.MultiDiGraph()
        for src, rel, dst in corpus.edges():
            self.g.add_edge(src, dst, key=rel, rel=rel)
        con = ner.load(entities_path)
        if con is not None:
            built = con.execute("SELECT value FROM meta WHERE key='corpus_hash'").fetchone()
            if built and built[0] == corpus.content_hash:  # stale entities are left out
                for src, rel, dst in con.execute("SELECT judgment_id, rel, target FROM links"):
                    self.g.add_edge(src, dst, key=rel, rel=rel)
            con.close()
        for node in self.g.nodes:
            self.g.nodes[node]["type"] = node_type(node)
        self.units_with_text = corpus.unit_ids()

    def _out(self, node: str, rel: str) -> list[str]:
        if node not in self.g:
            return []
        return [d for _, d, r in self.g.out_edges(node, keys=True) if r == rel]

    def _in(self, node: str, rel: str) -> list[str]:
        if node not in self.g:
            return []
        return [s for s, _, r in self.g.in_edges(node, keys=True) if r == rel]

    def provisions_applied(self, judgment_id: str) -> list[str]:
        return self._out(judgment_id, "APPLIES")

    def precedents_cited(self, judgment_id: str) -> list[str]:
        return self._out(judgment_id, "CITES")

    def judgments_applying(self, unit_id: str) -> list[str]:
        return self._in(unit_id, "APPLIES")

    def judgments_citing(self, case_id: str) -> list[str]:
        return self._in(case_id, "CITES")

    def _linked(self, node: str, rel: str, extracted: str, signal: str, out: bool) -> list[str]:
        """Neighbours by a structured edge, plus its extracted twin when the signal is on."""
        step = self._out if out else self._in
        found = step(node, rel)
        if signal in self.entity_signals:
            found = list(dict.fromkeys(found + step(node, extracted)))
        return found

    def outcome(self, judgment_id: str) -> str | None:
        found = self._out(judgment_id, "HAS_OUTCOME")
        return found[0].removeprefix("OUTCOME:") if found else None

    def related_judgments(self, judgment_id: str, exclude: set[str] | None = None
                          ) -> list[tuple[str, float]]:
        """Judgments that share provisions or precedents with this one (and, with the
        "orgs" signal, a department). A shared node counts less when many judgments have
        it, as with section 4 of the Service Tribunals Act, which almost every appeal cites."""
        exclude = (exclude or set()) | {judgment_id}
        scores: defaultdict[str, float] = defaultdict(float)
        shared = [("APPLIES", "REFERS_TO", "refers"), ("CITES", "CITES_TEXT", "refers")]
        if "orgs" in self.entity_signals:
            shared.append(("MENTIONS_ORG", "HAS_RESPONDENT", "orgs"))
        for rel, extracted, signal in shared:
            for node in self._linked(judgment_id, rel, extracted, signal, out=True):
                others = self._linked(node, rel, extracted, signal, out=False)
                for other in others:
                    if other not in exclude:
                        scores[other] += 1 / len(others)
        return sorted(scores.items(), key=lambda x: -x[1])

    def provisions_from_judgments(self, judgments: list[tuple[str, float]],
                                  exclude_judgments: set[str] | None = None
                                  ) -> list[tuple[str, float]]:
        """Score statute units by how strongly the given (judgment, weight)
        list applies them. Only units whose text is in the corpus are returned."""
        exclude_judgments = exclude_judgments or set()
        scores: defaultdict[str, float] = defaultdict(float)
        for judgment_id, weight in judgments:
            if judgment_id in exclude_judgments:
                continue
            for unit in self._linked(judgment_id, "APPLIES", "REFERS_TO", "refers", out=True):
                if unit in self.units_with_text:
                    scores[unit] += weight
        return sorted(scores.items(), key=lambda x: -x[1])

    def stats(self) -> dict[str, int]:
        types = Counter(nx.get_node_attributes(self.g, "type").values())
        rels = Counter(r for _, _, r in self.g.edges(keys=True))
        return {**{f"nodes.{t}": n for t, n in types.items()},
                **{f"edges.{r}": n for r, n in rels.items()}}
