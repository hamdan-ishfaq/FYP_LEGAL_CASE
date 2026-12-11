# Multi-part questions: one call against the split route (D-010)

**Date:** 2026-12-11 · **Model:** Qwen3-8B Q4_K_M, RTX 4050 · **Retrieval:** BM25 + graph

## Set-up

Each prompt joins the first two headnote questions of a random FST judgment with known
provisions applied, as "1. … 2. …" (seed 1). The judgment is hidden from retrieval. The
single route answers in one call; the split route answers each part as a queued job and
joins them in one synthesis call. Gold: the provisions the tribunal applied.

```
python -m fstlegal.eval.multipart_check --sample 100 --seed 1 --retrieval bm25+graph --out docs/reports/multipart.json
```

The run stopped at its 08:45 deadline after 97 of 100 prompts; `multipart.json` holds those 97.

## Results (97 prompts)

| Route | Correct provisions cited | Claims kept per answer | Claims removed | Seconds | Tokens |
|---|---|---|---|---|---|
| Single call | 0.486 | 17.7 | 10.7% | 44 | 4,972 |
| **Split** | **0.561** | 24.8 | **0.2%** | 142 | 14,827 |

Per prompt: split better on 26, worse on 14, equal on 57 (sign test p ≈ 0.08).

## What this shows

- Splitting answers each part with its own sources, so more of the right provisions are
  cited (+0.075) and almost no claims cite unseen sources (0.2% against 10.7%).
- It costs three times the time and tokens, because each part is a full retrieval and
  answer. These are the calls a second laptop takes in parallel through the hub, so with
  two devices the wall time drops towards one part plus the synthesis.
- The gain is suggestive, not yet significant at 97 prompts.
