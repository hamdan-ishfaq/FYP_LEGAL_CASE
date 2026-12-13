# Deep research mode: does more model time per answer help? (2026-12-13)

Same 30 long case files (`--long --sample 100 --seed 1 --limit 30`), Qwen3-8B Q4_K_M, hybrid+graph retrieval, one laptop (RTX 4050). Each step adds one option to the one before. Recall: share of the provisions the tribunal applied that the brief cites (70 in all; one provision is 1.4 points). Precision: share of cited provisions that are among them (a lower bound: the gold list holds only what the judgment records). Command per step: `python -m fstlegal.eval.baseline_check --pipeline deep --deep <options> --long --sample 100 --seed 1 --limit 30 --retrieval hybrid+graph --embed-url http://127.0.0.1:8081`.

| Step | Options | Recall | Precision | Provisions cited | Calls | Seconds |
|---|---|---|---|---|---|---|
| S0 | structured RLM as built | 0.629 | 0.317 | 4.6 | 4.8 | 88 |
| S1 | + whole file, 6 issues | 0.614 | 0.289 | 5.0 | 4.8 | 89 |
| S2a | + wide, screening *replaces* sources | 0.386 | 0.184 | 4.9 | 11.2 | 117 |
| S2 | + wide, screening only *adds* | 0.586 | 0.279 | 4.9 | 8.8 | 115 |
| S3 | + reasoning step before writing | 0.543 | 0.264 | 4.8 | 9.8 | 148 |
| S4 | + claim check | pending | | | | |
| S5 | + screening vote (3 runs) | pending | | | | |

S0 reproduces the earlier run on the same files exactly (0.629), so differences are not run-to-run noise in the pipeline; with 70 gold provisions, a change under about 3 points is still within chance.

## Findings
- No step raised recall; the trend is slightly down while time grows. More model time on the 8B model does not help.
- S1 changed little because none of these files exceeds 12 parts (mean 3.8); only the issue count changed.
- Letting the 8B model rank sources (S2a) is harmful: it demotes the graph's best candidates. Screening that only adds (S2) is close to neutral.
- The brief cites about five provisions whatever it is given. The limit is which candidates reach it: retrieval puts 0.70 of the gold provisions in the 8 sources the brief sees, and 0.79 in the top 48 (measured with `statute_ids` from `pipeline/baseline.py` at n = 8 to 48 on these 30 files).

## Next (FYDP-II)
Better search first (SDS 3.5b): co-citation signal from the graph, a local reranker, an embedding model adapted to FST judgments; then a larger model for the writing step only.
