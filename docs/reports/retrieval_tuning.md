# Statute retrieval: tuning and dense/hybrid results

Task: given a legal question from a hidden judgment, find the provisions the tribunal applied.
Metrics: recall@k, nDCG@10, MRR.

## Two changes that helped (76-query set)

1. Take provisions only from the `fst` and `referred` judgments (`LAW_COLLECTIONS`).
2. Weight the graph signal twice in the fusion (`GRAPH_WEIGHT = 2.0`).

Recall@10 went from 0.521 to 0.652 on all provisions, and from 0.393 to 0.483 on specific
provisions (see `retrieval_tuned*.json`).

## After adding headnotes (2,000 queries from 606 judgments)

| mode | R@1 | R@5 | R@10 | nDCG@10 | MRR |
|---|---|---|---|---|---|
| popularity (control) | 0.392 | 0.481 | 0.550 | 0.516 | 0.654 |
| bm25 | 0.067 | 0.162 | 0.240 | 0.163 | 0.183 |
| dense | 0.066 | 0.148 | 0.209 | 0.151 | 0.176 |
| hybrid | 0.086 | 0.177 | 0.239 | 0.178 | 0.207 |
| bm25+graph | 0.210 | 0.549 | 0.677 | 0.492 | 0.498 |
| hybrid+graph | 0.202 | 0.537 | 0.685 | 0.486 | 0.487 |

## Specific provisions only (1,458 queries from 440 judgments, STA s.4 excluded)

| mode | R@1 | R@5 | R@10 | nDCG@10 | MRR |
|---|---|---|---|---|---|
| popularity (control) | 0.000 | 0.135 | 0.242 | 0.124 | 0.142 |
| bm25 | 0.068 | 0.152 | 0.212 | 0.152 | 0.173 |
| dense | 0.055 | 0.151 | 0.209 | 0.144 | 0.160 |
| hybrid | 0.078 | 0.171 | 0.224 | 0.166 | 0.189 |
| bm25+graph | 0.119 | 0.383 | 0.528 | 0.347 | 0.338 |
| hybrid+graph | 0.141 | 0.374 | 0.540 | 0.359 | 0.356 |

## Reading

- The graph signal does most of the work (R@10 0.24 to 0.68). Dense search alone is no better than
  BM25 here (Qwen3-Embedding-0.6B, query instruction prefix).
- Dense adds a little on top of BM25+graph: on specific provisions R@1 0.119 to 0.141 and
  R@10 0.528 to 0.540; on all provisions R@10 0.677 to 0.685 but R@1, R@5 and MRR are slightly lower.
  The gain is small and mixed, so BM25+graph stays the default.
- On the all-provisions set the popularity control (always return the common provisions)
  is a strong R@1 and MRR; the specific-provisions set removes it and is the fairer test.

Results: `retrieval_dense_headnotes.json`, `retrieval_dense_headnotes_specific.json`.
