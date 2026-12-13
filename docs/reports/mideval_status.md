# Mid-evaluation status: proposal objectives against what is built

**Date:** 2026-12-11 · **Hardware:** RTX 4050 Laptop (6 GB), 16 GB RAM · **Model:** Qwen3-8B Q4_K_M (llama.cpp), Qwen3-Embedding-0.6B

Every result below is reproducible from the commands in each report. Each evaluation
question comes from a real FST judgment, and that judgment is hidden from retrieval when
the question is answered.

## Objectives

| # | Proposal objective | Status | Evidence |
|---|---|---|---|
| 1 | Data pipeline | Done | 24,113 judgments (FST 2,176; referred 1,907; Supreme Court 20,030), 473 statute provisions from 9 acts and rules, 453 recorded amendments; `data/build/quality_report.md` |
| 2 | Structuring: sections, entities, arguments, treatment of cited cases | Partly done (rule-based) | Headnotes for 1,020 FST judgments; outcome, bench, laws applied, citations. D-013: arguments by side in 1,665 of 2,176 FST judgments, reasons section in 841, each cited case labelled followed (575), distinguished (28), not followed, or cited by a side's counsel (98% of citations located). Legal principle per case and a measured accuracy figure remain |
| 3 | GraphRAG + vector + metadata hybrid retriever | Done | BM25, dense (Qwen3-Embedding), RRF fusion, graph of 46,284 judgment→provision and 30,298 judgment→judgment links; `retrieval_tuning.md` |
| 4 | Reasoning layer on a distributed cluster | Built; RLM experimental | Router (D-010) with a split route whose parts run as queued jobs on any trusted laptop; hub, trusted-device list, leases and reassignment tested (238 tests pass); one-laptop rehearsal through the hub. Structured RLM (D-012) reads whole case files through queued sub-calls: level with graph RAG on long files, well above the LLM alone. Second laptop: pending |
| 5 | Layer 2: hearing notifier and analysis document | MVP done | Cases, next/previous hearings, 7-day view, judge's remarks, analysis document generated from the remarks with citations (`fstlegal/workflow/`, app page "Cases"); browser app `fstlegal/webapp.py`, walk-through `docs/demo/mvp_demo.mp4` |
| 6 | Evaluation: GraphRAG against vanilla RAG | Done (automatic metrics) | `graphrag_vs_vanilla.md`, `long_inputs.md`; lawyer evaluation and passage-support checking remain |

## Headline results

All on Qwen3-8B Q4_K_M, one RTX 4050, the source judgment hidden. "Found" = share of the
provisions the tribunal applied that the answer cites, after claims citing unseen sources
are removed.

| Test | LLM alone | Vanilla RAG | Graph RAG | Graph RAG + structured RLM |
|---|---|---|---|---|
| Retrieval, provisions in top 10 (2,000 queries) | — | 0.239 | **0.685** | — |
| Short questions, found (100 judgments) | 0.075 (28) | 0.167 | **0.421** | — |
| Long case files, found (100 judgments) | 0.395 | 0.547 | **0.642** | 0.631 |
| Long case files, claims removed | 73.9% | 16.2% | 13.9% | 16.3% |
| Long case files, seconds per answer | 50 | 53 | 50 | 95 |
| Two-part questions, found (97): one call / split route | — | — | 0.486 / **0.561** | — |

- **Graph RAG beats vanilla RAG** by 2.5 times on short questions and by 0.10 on long files
  (better on 25 judgments, worse on 6). Every answer's citations point to real sources.
- **The model alone invents law:** 74% of its claims on long files cite something it was not
  given.
- **The structured RLM** lifts the RLM from 0.106 to 0.631 on long files and beats the LLM
  alone on 50 judgments (worse on 6), but only ties graph RAG at twice the cost. Graph RAG
  stays the default route (`long_inputs.md`).
- **Cluster:** the split route's sub-questions ran as jobs taken by a device through the hub
  over HTTP (6 of 6 jobs, `cluster_rehearsal.json`). The second-laptop run is pending.
- **Multi-part questions** (97 two-part prompts): the split route cites 0.561 of the correct
  provisions against 0.486 for one call, with 0.2% of claims removed against 10.7%, at three
  times the cost; better on 26 prompts, worse on 14 (`multipart.md`).

## Deviations from the proposal, and why

| Proposal | Built | Reason |
|---|---|---|
| Supreme Court and High Court judgments broadly | Federal Service Tribunal (service law) with the judgments it cites and the Supreme Court collection | One forum with a defined body of law makes the answer key (provisions the tribunal applied) measurable; the field input (Director Legal, National Savings) is service law |
| Ollama | llama.cpp server | Pinned builds, exact GPU-layer control on 4–6 GB cards, an OpenAI-compatible API (D-002) |
| PostgreSQL | SQLite files | Single-office offline deployment; nothing to install (D-011) |
| GraphRAG with LLM entity extraction and community summaries (Edge et al.) | A typed legal graph from structured fields: judgment→provision applied, judgment→precedent cited, court, outcome, bench | Legal links are explicit in the judgments and headnotes; extracting them directly is exact and cheap, while LLM extraction over 24k judgments on one laptop is not feasible |
| RLM as the root reasoning agent | Router: graph RAG for single questions, split route for multi-part ones, structured RLM for very long case files | The free-form RLM with an 8B model scored 0.106 on long inputs (`rlm_vs_baseline.md`); a structured RLM (fixed reading steps) reaches 0.631 but ties graph RAG at twice the cost (`long_inputs.md`, D-010, D-012) |
| Three lab PCs | Hub plus trusted laptops (two available) | Same design; any number of devices can join |

## Open items before the final defence

1. Two-laptop run with the RTX 3050 laptop, including an unplug test.
2. Objective 2: legal principle per case, model labelling where the rules miss, and a second reviewer for the 60-label hand check (first check: treatment 29/30, argument side 22/30, `objective2_check.md`).
3. A brief-quality measure for the RLM (facts and issues found, against the headnote summary).
4. Passage-support checking (FR-13/14), logins and matters (FR-25/26), PDF/OCR upload (FR-27), reminders (FR-31 to 33).
5. Model-generated summaries for the 1,156 FST judgments without a headnote, marked as such.
6. A UI review with the field contact (Director Legal, National Savings), and a lawyer-scored sample.
7. Provenance: the 45 proxy-fetched FST pages must be excluded or disclosed (see `docs/HANDOFF.md`).

## Headnotes: decision

1,156 FST judgments (mostly before 2000) have no headnote. Headnotes are used for the
evaluation questions and as extra searchable text; retrieval finds those judgments through
their full text and the graph already. The 1,020 with headnotes give enough evaluation
questions (results above use 100 to 2,000). So generating the missing ones is not needed for
the mid-term; it is deferred. If done, model-written summaries are marked as such and never
used as evaluation gold. A trial of model-written summaries ("agent summary") on a few
judgments, compared with the real headnote, is the next step.
