# Long case files: LLM alone, vanilla RAG, graph RAG and graph RAG + structured RLM

**Date:** 2026-12-11 · **Model:** Qwen3-8B Q4_K_M on an RTX 4050 (6 GB) · **Runs:** 100 each

## Set-up

- **Questions:** 100 random FST judgments (seed 1) whose own text before the order is at
  least 15,000 characters and whose provisions applied are known (141 qualify). The question
  is the judgment's first headnote question; the case papers are the judgment's text before
  the order (facts, arguments, record), never the order itself.
- **Gold:** the provisions the tribunal applied. A run scores when its kept claims cite them.
- **Leakage guard:** the judgment itself is hidden from retrieval.
- **Pipelines** (same model, same checker that removes claims citing sources the model was
  not given):
  - *LLM alone*: case papers and question, no retrieval.
  - *Vanilla RAG*: BM25 + dense vectors (RRF), no graph.
  - *Graph RAG*: the same plus the citation/provision graph (D-007). The case papers are cut
    to 9,000 characters.
  - *Graph RAG + structured RLM* (D-012): the whole case file is read in 7,000-character
    parts by queued sub-calls; the issues they raise are searched with graph RAG; one final
    call writes the brief from the digest.

```
python -m fstlegal.eval.baseline_check --long --sample 100 --seed 1 \
  --pipeline {closed|baseline|srlm} --retrieval {hybrid|hybrid+graph} \
  --embed-url http://127.0.0.1:8081 --out docs/reports/long_<name>.json
# exact steps: scripts/mideval_runs.sh
```

## Results

| Pipeline | Correct provisions found | Claims removed | Unsupported citations / answer | Empty answers | Seconds | Tokens |
|---|---|---|---|---|---|---|
| LLM alone | 0.395 | 73.9% | 13.2 | 19 | 50 | 4,016 |
| Vanilla RAG | 0.547 | 16.2% | 0.05 | 2 | 53 | 7,484 |
| **Graph RAG** | **0.642** | **13.9%** | 0.13 | 0 | 50 | 7,416 |
| Graph RAG + structured RLM | 0.631 | 16.3% | 1.75 | 0 | 95 | 14,780 |

Per-judgment comparison (better / worse / equal recall on the same judgment):

| Comparison | Better | Worse | Equal |
|---|---|---|---|
| Graph RAG vs LLM alone | 53 | 6 | 41 |
| Graph RAG vs vanilla RAG | 25 | 6 | 69 |
| Graph RAG + RLM vs LLM alone | 50 | 6 | 44 |
| Graph RAG + RLM vs vanilla RAG | 26 | 10 | 64 |
| Graph RAG + RLM vs graph RAG | 14 | 17 | 69 |

By length (the RLM's number of parts; 5+ parts is about 35,000 characters or more):

| Pipeline | 5+ parts (30 judgments) | Under 5 parts (70) |
|---|---|---|
| LLM alone | 0.296 | 0.460 |
| Vanilla RAG | 0.487 | 0.592 |
| Graph RAG | 0.602 | 0.671 |
| Graph RAG + structured RLM | 0.619 | 0.639 |

## What this shows

1. **Graph RAG beats the LLM alone and vanilla RAG.** On long case files graph RAG finds
   0.642 of the provisions applied against 0.395 for the model alone and 0.547 for vanilla
   RAG; it is better on 25 judgments and worse on 6 against vanilla RAG. On short questions
   without papers the gap is wider: 0.421 against 0.167 (`graphrag_vs_vanilla.md`).
2. **The model alone makes up law.** Three in four of its claims cite something it was
   never given, and 19 of 100 answers have nothing left once those are removed.
3. **The structured RLM fixes the old RLM but does not beat graph RAG.** The free-form RLM
   scored 0.106 on long inputs; the structured one scores 0.631, level with graph RAG
   (14 better, 17 worse, sign test p ≈ 0.5) at twice the time and tokens. On the longest
   files (5+ parts) it is slightly ahead (0.619 against 0.602; 8 better, 7 worse), which is
   no evidence either way at 30 judgments.
4. **Why:** the answer key is the provisions applied, and the graph finds those from the
   question alone; reading the whole file adds facts the key does not reward. The RLM's
   reading is what a brief needs (facts, issues, each side's case), which this metric does
   not measure.

## Decision

The router keeps graph RAG as the default for every question. The structured RLM is the
route for case files longer than about 35,000 characters when the user wants the whole file
read (a digest of facts and issues), not for finding provisions. Its sub-calls are the work
that spreads across laptops. A test that scores the facts and issues found, against the
headnote summary, is the next measure for it.

## Caveats

- One model, one seed, 100 judgments; differences under about 0.05 are within noise.
- The gold is the provisions applied, not the full quality of a brief.
- Claims removed counts only citations to sources the model was not given; whether a passage
  supports its claim is not yet checked (FR-13, FYDP-II).
