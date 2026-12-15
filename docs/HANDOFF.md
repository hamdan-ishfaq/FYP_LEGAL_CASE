# Handoff: where the project stands and how to continue

**Last updated:** 2026-12-16 (mid-defence preparation). The full explanation of the project is `docs/MASTER_HANDOFF.md` (Word and PDF in `docs/submission/`); this file is the short version. To restart for a demo: `docs/DEMO.md`. Read this first in a new session, then
`docs/reports/mideval_status.md` (results) and `docs/DECISIONS.md` (D-001 to D-014).

## Ground rules for whoever continues

- Commits and PRs are authored by Muhammad Hamdan Ishfaq only. No AI co-author lines or
  "generated with" text anywhere.
- Python env: `~/envs/main` (`source ~/envs/main/bin/activate`). Lint: `ruff check .`
  (line length 100). Tests: `pytest -m "not model"` (264, about a minute); `pytest -m model`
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
| `merge-design-docs` (after 2026-12-11) | All the branches below merged; 233 tests pass |
| `testing/mideval-features` | Router + split route, Layer 2, Streamlit app, structured RLM, Objective 2 structure, updated SRS/SDS/test plan, this file; mid-term results; Objective 2 hand check |
| `testing/mideval-ui` (2026-12-13) | Browser app (`fstlegal/webapp.py`, `app/web/static/`), structured RLM wired into the router, demo video `docs/demo/mvp_demo.mp4`, SRS/SDS/test plan 1.2; 238 tests pass |

All four were merged into `merge-design-docs` on 2026-12-11; repeat the merge after new work.

Work of 2026-12-14/15 (on `testing/mideval-ui`, **not committed**): named entities (D-014,
`corpus/ner.py`, own venv `.venv-ner`), entity edges in the graph (off in ranking: no gain),
points and principles, PDF/DOCX upload, hearing reminders, optional claim check, model check
for workers (FR-22), `scripts/demo.sh`, SRS/SDS 1.4 on the SEECS templates
(`python docs/tools/build_docs.py`), new slides (`python docs/presentation/build_pptx.py`).

Work of 2026-12-15 (also **not committed**): master and standby failover with etcd
(`fstlegal/cluster/coord.py`, `replica.py`, `scripts/ha_node.py`, `ha.sh`, `etcd_member.py`,
`ha_status.py`, `docs/HA.md`, `tests/test_ha.py`), rehearsed on two real laptops; the
documents rebuilt as SRS/SDS 1.5 and the 20-slide deck; `docs/MASTER_HANDOFF.md`
(`python docs/tools/build_master.py`, then `python docs/tools/build_docs.py`).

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
FSTLEGAL_RETRIEVAL=hybrid+graph FSTLEGAL_EMBED=http://127.0.0.1:8081 FSTLEGAL_HUB_PORT=8000 \
  python -m fstlegal.webapp                 # the app: http://127.0.0.1:8501
# (the older Streamlit app still runs: streamlit run app/streamlit_app.py --server.address 127.0.0.1)
```

To show a trusted worker in the Cluster page: `python -m fstlegal.cluster.hub add-device worker-b
--cidr <range>` (prints the token once), then on that machine
`FSTLEGAL_TOKEN=<token> python -m fstlegal.cluster.remote_worker --hub http://<hub-ip>:8000 --name worker-b`.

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
- App: browser app (FastAPI and one page, fonts bundled, works offline) with Research, Cases,
  Cluster and Results pages; local-only with Host/Origin checks and a strict CSP (NFR-16).
  Recorded walk-through: `docs/demo/mvp_demo.mp4` (re-recorded 2026-12-15 with `docs/tools/record_demo.py`, 2:43, with entities, upload and claim checks; the trusted worker in it runs on the
  same laptop over HTTP).
- Objective 2 hand check (60 labels, one reviewer): treatment 29/30, argument side 22/30
  (`docs/reports/objective2_check.md`).

## Results

Full table: `docs/reports/mideval_status.md`; details in `long_inputs.md`,
`graphrag_vs_vanilla.md`, `multipart.md`. In short (Qwen3-8B, correct provisions cited):

- Short questions (100): LLM alone 0.075, vanilla RAG 0.167, graph RAG 0.421.
- Long case files (100): LLM alone 0.395, vanilla 0.547, graph RAG 0.642, graph RAG +
  structured RLM 0.631 (ties graph RAG at 2x cost; beats the LLM alone on 50, loses on 6).
- Two-part questions (97): one call 0.486, split route 0.561 (better 26, worse 14).
- Cluster rehearsal through the hub on one laptop: 6/6 jobs done by the device.

The overnight chain is `scripts/mideval_runs.sh` (logs were in `/tmp/mideval/`).

## Next steps, in order

1. **Two-laptop setup: done 2026-12-15** (hub 192.168.137.10, Windows laptop 192.168.137.1 as
   the hotspot router; commands in `docs/HA.md`). The steps below are the older single-worker
   version, kept for a new machine. On the worker: clone, `pip install -e .`,
   `python scripts/fetch_runtime.py llama_cpp qwen3_8b`, serve Qwen3-8B with about 20 GPU
   layers (`-ngl 20`; lower if it runs out of memory). On the hub:
   `python -m fstlegal.cluster.hub add-device laptop-3050 --cidr <LAN>/24`, then
   `python scripts/cluster_check.py --port 8000 --wait-devices 1 --local-workers 1 --rounds 2
   --out docs/reports/cluster_two_laptops.json`. On the worker:
   `FSTLEGAL_TOKEN=<token> python -m fstlegal.cluster.remote_worker --hub http://<hub-ip>:8000 --name laptop-3050`.
   Unplug the worker mid-run to show its jobs returning. Open port 8000 on the hub's firewall
   for the LAN only.
2. Mid defence (18 Dec 2026): slides are `docs/presentation/FYDP_Mid_Defense.pptx` (speaker
   notes hold the committee answers). The recorded video predates the failover; show failover live
   or re-record it. Before the demo: sync the Windows clock, rotate the admin secret and tokens.
3. A second team member re-marks the 60 Objective 2 labels in `objective2_sample.txt`.
4. Use the Objective 2 labels in the brief (e.g. "followed in N later judgments,
   distinguished in M") — only after the comparison runs, so results stay comparable.
5. Headnote gap (1,156 FST judgments): deferred (decision in `mideval_status.md`). Next:
   an "agent summary" trial on about 5 judgments that do have a headnote; generate a
   summary with the model and compare it with the real one before deciding to fill the gap.
7. FYDP-II: measure the claim check (FR-13), authentication and matters (FR-25/26), OCR
   (FR-27), background research for reminders (FR-32), RLM fine-tune or scaffold match.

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
