# Handoff: where the project stands and how to continue

**Last updated:** 2026-12-11 (mid-term work). Read this first in a new session, then
`docs/reports/mideval_status.md` (results) and `docs/DECISIONS.md` (D-001 to D-013).

## Ground rules for whoever continues

- Commits and PRs are authored by Muhammad Hamdan Ishfaq only. No AI co-author lines or
  "generated with" text anywhere.
- Python env: `~/envs/main` (`source ~/envs/main/bin/activate`). Lint: `ruff check .`
  (line length 100). Tests: `pytest -m "not model"` (about 230, ~3 min); `pytest -m model`
  needs the chat server.
- Work goes on `testing/*` branches, pushed when a piece is finished, then combined into
  `merge-design-docs`. Nothing is merged into `main` without the owner's say-so.

## Branches

| Branch | Holds |
|---|---|
| `merge-design-docs` | Base: merged datasets, Linux runtime, retrieval tuning, headnotes, hub and trusted devices |
| `testing/baseline-headnotes` | Baseline check on 100 random judgments (`baseline_headnotes.json`) |
| `testing/rlm-community-headnotes` | Fine-tuned RLM run log (70 of 76 no answer) |
| `testing/retrieval-dense-headnotes` | Dense/hybrid retrieval results, `retrieval_tuning.md` |
| `testing/mideval-features` | Router + split route, Layer 2, Streamlit app, structured RLM, Objective 2 structure, updated SRS/SDS/test plan, this file; mid-term results |

To do: merge the three result branches and `testing/mideval-features` into `merge-design-docs`.

## Running it

```
source ~/envs/main/bin/activate
# chat model on the GPU (RTX 4050 6 GB)
runtime/llama.cpp/b12588/llama-server -m runtime/models/Qwen__Qwen3-8B-GGUF/Qwen3-8B-Q4_K_M.gguf \
  --port 8080 -c 12288 -ngl 99 -np 1 --flash-attn on --cache-type-k q8_0 --cache-type-v q8_0 --jinja
# embeddings on the CPU (hide the GPU or it runs out of memory next to the chat model)
CUDA_VISIBLE_DEVICES="" runtime/llama.cpp/b12588/llama-server \
  -m runtime/models/Qwen__Qwen3-Embedding-0.6B-GGUF/Qwen3-Embedding-0.6B-Q8_0.gguf \
  --port 8081 -c 8192 -ngl 0 --embedding --pooling last
python -m fstlegal.corpus.structure        # once: data/build/structure.db (1 min, CPU)
python scripts/demo_cases.py               # optional: three SAMPLE cases
streamlit run app/streamlit_app.py --server.address 127.0.0.1
```

`data/build/corpus.db` is built with `python -m fstlegal.corpus.build` (about 40 s).

## What exists (mid-term)

- Corpus: 24,113 judgments (FST 2,176, referred 1,907, SC 20,030), 473 statute units,
  graph of APPLIES/CITES/... edges. 1,020 FST judgments have headnotes.
- Retrieval: BM25, dense, RRF, graph (`fstlegal/retrieval/`).
- Pipelines: baseline (graph RAG + one call), router with split route (D-010), free-form RLM
  (behind a flag), structured RLM for long papers (D-012).
- Objective 2 (D-013): sections, arguments by side, treatment of cited cases, rule-based.
- Layer 2 (D-011): cases, hearings, remarks, analysis documents.
- Cluster (D-005): in-memory job queue, hub HTTP API, trusted devices with tokens,
  remote worker, reassignment when a device leaves.
- App: Research, My cases, Cluster, Results tabs.

## Results

See `docs/reports/mideval_status.md`. Raw files: `docs/reports/*.json` (a `.partial.json`
means the run was stopped at its deadline and holds the rows it finished).

## Next steps, in order

1. **Two-laptop setup (RTX 3050 4 GB, 16 GB RAM).** On the worker: clone, `pip install -e .`,
   `python scripts/fetch_runtime.py llama_cpp qwen3_8b`, serve Qwen3-8B with about 20 GPU
   layers (`-ngl 20`; lower if it runs out of memory). On the hub:
   `python -m fstlegal.cluster.hub add-device laptop-3050 --cidr <LAN>/24`, then
   `python scripts/cluster_check.py --port 8000 --wait-devices 1 --local-workers 1 --rounds 2
   --out docs/reports/cluster_two_laptops.json`. On the worker:
   `python -m fstlegal.cluster.remote_worker --hub http://<hub-ip>:8000 --token <token>`.
   Unplug the worker mid-run to show its jobs returning. Open port 8000 on the hub's firewall
   for the LAN only.
2. Merge the testing branches into `merge-design-docs`.
3. Slides and a demo script from `mideval_status.md`.
4. Use the Objective 2 labels in the brief (e.g. "followed in N later judgments,
   distinguished in M") — only after the comparison runs, so results stay comparable.
5. Headnote gap (1,156 FST judgments, mostly pre-2000): see the decision in
   `mideval_status.md`; model-written summaries must be marked as such and never used as
   the answer key.
6. FYDP-II: verifier (FR-13/14), authentication and matters (FR-25/26), PDF/OCR (FR-27),
   reminders (FR-31 to 33), RLM fine-tune or scaffold match.

## Open decision for the owner

The proposal states that sources whose terms prohibit scraping are not used. 45 FST pages
were fetched through rotating proxies (`dataset/fetch_fst_pages.py`). Before the defence,
either exclude them from reported results or disclose how they were obtained.

## Gotchas

- `pkill -f <pattern>` run from a shell whose own command line contains the pattern kills
  that shell; use `pgrep -f "[x]yz"` style patterns or PIDs.
- One chat server with one slot: evaluation runs and live tests share it, so timings
  overlap if both run at once.
- The embedding server must run on the CPU next to the chat model on a 6 GB card.
- `data/workflow/` and `data/cluster/` (case records, device token hashes) are git-ignored.
