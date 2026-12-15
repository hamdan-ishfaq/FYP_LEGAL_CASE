# FST Case-Preparation Assistant

An on-premise legal research tool for Federal Service Tribunal (Pakistan) practice. It links FST judgments, the Constitution and the service statutes into a knowledge graph, and answers a lawyer's questions with a brief in which every statement cites a judgment or statute section. Complex questions run on a recursive language model whose sub-calls can be spread across laptops on the office network. Everything runs offline.

## Documents

| Document | Contents |
|---|---|
| [docs/MASTER_HANDOFF.md](docs/MASTER_HANDOFF.md) | The whole project in one document: design, method, results, how to rebuild and run it, plan |
| [docs/SRS.md](docs/SRS.md) | Requirements (FR/NFR) and use cases |
| [docs/LITERATURE_REVIEW.md](docs/LITERATURE_REVIEW.md) | Related work and the gap this project addresses |
| [docs/SDS.md](docs/SDS.md) | Architecture, data design, components, interfaces |
| [docs/TEST_PLAN.md](docs/TEST_PLAN.md) | Test cases, evaluation and traceability matrix |
| [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) | Phase-by-phase build plan |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Architecture decisions and the options compared |
| [docs/HA.md](docs/HA.md) | Master and standby failover with etcd on two laptops |
| [docs/reports/](docs/reports/) | Corpus quality and evaluation results |
| [DATASET.md](DATASET.md) | Full dataset documentation: FST, Referred Precedents and Supreme Court collections |

**To restart everything for a demo:** `scripts/demo.sh --hub`, see [docs/DEMO.md](docs/DEMO.md).

## Setup

```
pip install -e ".[dev,app]"
```

## Pipeline

```
# 1. (optional) check the case databases without building: what is kept, dropped and repaired
python -m fstlegal.corpus.cases

# 2. build the corpus: judgments from all three collections, Constitution, statutes,
#    chunks, graph links, FTS index (about 40 s and 1 GB of memory)
python -m fstlegal.corpus.build          # writes data/build/corpus.db and quality_report.md
python -m fstlegal.corpus.build --sources fst,referred   # a subset

# 3. evaluate retrieval (leave-one-out over the enriched FST judgments)
python -m fstlegal.eval.retrieval_eval --modes bm25 bm25+graph

# 4. answer a question with the baseline pipeline (needs llama-server on :8080)
python -m fstlegal.pipeline.baseline "Can a civil servant be dismissed without a regular inquiry?"
```

The build reads the three case databases directly (`dataset/fst.db`,
`dataset/referred_cases.db`, `dataset/supreme_court.db`). The Supreme Court
database is kept in git as split parts and is restored, with its checksums
checked, the first time it is needed. Every record goes through the same checks
in `fstlegal/corpus/cases.py`; anything dropped or repaired is counted by reason
at the end of `quality_report.md`. Fields filled in from the judgment text
(author, law references, outcome) are marked as such in the `judgments` table
(`law_source`, `outcome_source`) and on graph edges (`source_field`).

Model runtime: `python scripts/fetch_runtime.py` downloads the pinned llama.cpp build and model files listed in `config/runtime.toml` into `runtime/`.

## The app

Research, the lawyer's cases (Layer 2) and the cluster, in a browser on this laptop:

```
python scripts/serve.py chat                         # Qwen3-8B on :8080
python scripts/demo_cases.py                         # optional: three SAMPLE cases
FSTLEGAL_HUB_PORT=8000 python -m fstlegal.webapp     # http://127.0.0.1:8501
```

For hybrid retrieval, also start the embedding server on :8081 and add
`FSTLEGAL_RETRIEVAL=hybrid+graph FSTLEGAL_EMBED=http://127.0.0.1:8081`. The page and its fonts
are served locally (`app/web/static`); it answers only on 127.0.0.1, refuses other hosts and
cross-site posts, and shows model output as text only. A recorded walk-through is in
`docs/demo/mvp_demo.mp4`. The earlier Streamlit page (`app/streamlit_app.py`) still works.

- **Research:** a question (number the parts of a multi-part one) and optional case papers
  give a cited brief. Multi-part questions are split: each part is retrieved and answered as
  its own job on the queue, then one call joins them (`fstlegal/pipeline/router.py`, D-010).
  The sources panel shows each cited judgment's links in the knowledge graph.
- **My cases:** next and previous hearing for every case, hearings in the next 7 days, the
  judge's remarks per hearing, and an analysis document generated from those remarks
  (`fstlegal/workflow/`). Records are kept in `data/workflow/cases.db` (D-011).
- **Cluster:** trusted devices and which worker ran each job.

Settings (environment): `FSTLEGAL_RETRIEVAL` (default `bm25+graph`; `hybrid+graph` with
`FSTLEGAL_EMBED=http://127.0.0.1:8081`), `FSTLEGAL_HUB_PORT=8000` to let trusted laptops take
jobs, `FSTLEGAL_LOCAL_WORKERS` (default 1).

## Adding a worker laptop

For two laptops that fail over to each other (etcd), see [docs/HA.md](docs/HA.md).

The hub laptop runs the questions; other laptops on the same network take sub-calls.
Only devices you add are trusted, and each has its own secret token.

```
# on the hub: trust a laptop (token shown once); --cidr limits it to your network
python -m fstlegal.cluster.hub add-device laptop-3050 --cidr 192.168.1.0/24
python -m fstlegal.cluster.hub list
python -m fstlegal.cluster.hub revoke laptop-3050      # stop trusting it

# on the hub: run the app with the hub open, so trusted laptops take the split parts
FSTLEGAL_HUB_PORT=8000 streamlit run app/streamlit_app.py --server.address 127.0.0.1
# (or, for the experimental RLM: python -m fstlegal.rlm.engine --serve-hub 8000 "question")

# on the worker: fetch the same model files, start its own llama-server, then connect out
python scripts/fetch_runtime.py llama_cpp qwen3_8b
python scripts/serve.py chat                    # lower gpu_layers in config for a 4 GB card
python -m fstlegal.cluster.remote_worker --hub http://HUB_ADDRESS:8000 --token <token>
```

A laptop that leaves the network or goes silent loses its jobs within about 45 seconds
and they go to another device; a revoked device is refused at once. Traffic is plain HTTP
on your own network; do not expose the hub port to the internet.

## Tests

```
ruff check .
pytest -m "not model"      # unit and data tests, as run in CI
pytest -m model            # integration tests against a running llama-server
```

## Layout

| Path | Purpose |
|---|---|
| `dataset/` | Scraping and enrichment scripts and the three case databases |
| `data/sources/` | Official statute and Constitution texts, with editions in its README |
| `fstlegal/corpus/` | Case ingestion (`cases.py`), statute parsing, normalization, chunking, corpus build |
| `fstlegal/retrieval/` | BM25, embeddings, knowledge graph, rank fusion |
| `fstlegal/llm/` | Client for the local model server |
| `fstlegal/pipeline/` | Baseline pipeline, router and split route |
| `fstlegal/rlm/` | Experimental RLM pipeline (off by default, D-010) |
| `fstlegal/cluster/` | Job queue, hub, trusted devices, local and remote workers |
| `fstlegal/workflow/` | Layer 2: cases, hearings, analysis documents |
| `app/` | Streamlit app |
| `fstlegal/eval/` | Evaluation sets and metrics |
| `tests/` | Unit and data tests |

## Dataset

The repository holds three case collections (24,231 cases in all). [DATASET.md](DATASET.md) gives counts, schemas and validation reports for each:

- **Federal Service Tribunal**: `dataset/fst.db`, `dataset/fst_cases.csv` (2,278 cases)
- **Referred external precedents**: `dataset/referred_cases.db`, `dataset/referred_cases.csv` (1,909 cases)
- **Supreme Court of Pakistan**: 20,044 cases, stored as split gzip parts in `dataset/parts/`. Rebuild `dataset/supreme_court.db` and the CSV with `python reassemble_dataset.py`.

Raw HTML snapshots are in `dataset/snapshots/`, `dataset/referred_snapshots/` and `dataset/sc_snapshots/`.

## Adding judgments

1. Copy the HTML of case pages from pakistancaselaw.com into a text file.
2. `python dataset/parse_case_html.py <file>` to parse it into `dataset/fst.db`.
3. Run the pipeline above; the build reads `dataset/fst.db` directly.

`fst.db` is binary and git can't merge it. Keep scraped pages in your own text files, commit those, and rebuild the database from them.

## FST coverage

```
python scripts/fst_coverage.py
```

Lists, in `output/coverage/`, the FST judgments that are not in the corpus and
the cases FST judgments cite that are not in it, with site IDs and links where
known and a hint on where to look for the rest (`summary.md` has the counts).
