# Retrieval on the full corpus (all three case collections)

**Corpus:** 24,113 judgments (FST 2,176, referred cases 1,907, Supreme Court 20,030) and the same nine statutes as [retrieval_baseline.md](retrieval_baseline.md). Corpus hash `25f3f4388859`.
**Queries:** unchanged. The same leave-one-out questions from the enriched FST judgments (76 queries, 23 judgments), so the numbers compare directly with the 28-judgment run. Dense modes need an embedding server and were not re-run.

## Results

All gold units:

| Mode | R@1 | R@3 | R@5 | R@10 | nDCG@10 | MRR |
|---|---|---|---|---|---|---|
| popularity (control) | 0.342 | 0.415 | 0.495 | 0.620 | 0.560 | 0.748 |
| bm25 | 0.070 | 0.117 | 0.153 | 0.209 | 0.155 | 0.203 |
| bm25+graph | 0.143 | 0.278 | 0.341 | 0.521 | 0.368 | 0.409 |

Without units applied by more than 30% of FST judgments (61 queries, 18 judgments, ignoring STA-1973:s-4):

| Mode | R@1 | R@3 | R@5 | R@10 | nDCG@10 | MRR |
|---|---|---|---|---|---|---|
| popularity (control) | 0.000 | 0.094 | 0.217 | 0.422 | 0.218 | 0.192 |
| bm25 | 0.073 | 0.128 | 0.148 | 0.206 | 0.154 | 0.187 |
| bm25+graph | 0.122 | 0.188 | 0.223 | 0.393 | 0.282 | 0.320 |

Raw numbers: `retrieval_all_sources.json`, `retrieval_all_sources_specific.json`.

## Compared with 28 judgments

- **Specific provisions improve.** Without STA s.4, BM25 + graph goes from recall@10 0.290 to 0.393, nDCG@10 0.210 to 0.282 and MRR 0.231 to 0.320. The graph now has many more judgments applying the less common provisions, so the judgments found for a question point to the right ones more often.
- **On all gold units BM25 + graph is about level** (recall@10 0.533 to 0.521, MRR 0.429 to 0.409).
- **The popularity control is stronger** (recall@10 0.504 to 0.620; without s.4, 0.252 to 0.422). With thousands of judgments linked to provisions instead of 28, "the provisions judgments apply most" is a better guess. BM25 + graph is ahead of it on recall@1–3, nDCG and MRR for specific provisions, but behind on recall@10. Retrieval has to beat this stronger control.
- 1,492 of the 2,148 FST judgments without enrichment get their law links from provisions named in the text (`source_field = full_text`). Those links mean "mentioned", which is looser than "applied". Enriching those judgments would make the graph more precise.
