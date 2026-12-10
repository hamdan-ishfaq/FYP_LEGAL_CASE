# Graph RAG against vanilla RAG (Objective 6)

**Date:** 2026-12-11 · **Model:** Qwen3-8B Q4_K_M · **Questions:** real FST headnote questions,
the source judgment hidden from retrieval · **Gold:** the provisions the tribunal applied

Vanilla RAG is BM25 + dense vectors fused with RRF. Graph RAG adds the graph built from the
corpus: provisions applied by the retrieved judgments and the precedents they cite (D-007).
Everything else is the same: model, prompt, source budget and citation checker.

## Retrieval alone (2,000 queries from 606 judgments)

| Retriever | Provisions applied found in top 10 |
|---|---|
| BM25 | 0.240 |
| Dense | 0.209 |
| Hybrid (vanilla) | 0.239 |
| BM25 + graph | 0.677 |
| Hybrid + graph | **0.685** |

Source: `retrieval_tuning.md`.

## Answers, short questions (100 random judgments, seed 1)

| Pipeline | Correct provisions cited | Claims removed | Seconds | Tokens |
|---|---|---|---|---|
| LLM alone (28 judgments) | 0.075 | 94.6% | 36 | 1,438 |
| Vanilla RAG (hybrid) | 0.167 | 12.7% | 60* | 5,240 |
| Graph RAG (BM25 + graph) | **0.421** | 14.1% | 44 | 4,904 |

\* About 10 vanilla rows overlapped live tests on the same GPU, inflating its time.

Files: `vanilla_rag_headnotes.json`, `baseline_headnotes.json` (branch
`testing/baseline-headnotes`), `closed_book_verification.json`.

## Answers, long case files (100 judgments, case papers given)

| Pipeline | Correct provisions cited | Claims removed |
|---|---|---|
| LLM alone | 0.395 | 73.9% |
| Vanilla RAG | 0.547 | 16.2% |
| Graph RAG | **0.642** | 13.9% |

Details and the RLM row: `long_inputs.md`.

## Conclusion

Graph RAG cites 2.5 times as many of the correct provisions as vanilla RAG on short
questions and about 17% more on long case files, at the same or lower cost. Both keep
citations to real sources (100%); the LLM alone does not.
