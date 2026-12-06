# FST Case-Preparation Assistant

An on-premise legal research tool for Federal Service Tribunal (Pakistan) practice. It links FST judgments, the Constitution and the service statutes into a knowledge graph, and answers a lawyer's questions with a brief in which every statement cites a judgment or statute section. Complex questions run on a recursive language model whose sub-calls can be spread across laptops on the office network. Everything runs offline.

## Documents

| Document | Contents |
|---|---|
| [docs/SRS.md](docs/SRS.md) | Requirements (FR/NFR) and use cases |
| [docs/LITERATURE_REVIEW.md](docs/LITERATURE_REVIEW.md) | Related work and the gap this project addresses |
| [docs/SDS.md](docs/SDS.md) | Architecture, data design, components, interfaces |
| [docs/TEST_PLAN.md](docs/TEST_PLAN.md) | Test cases, evaluation and traceability matrix |
| [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) | Phase-by-phase build plan |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Architecture decisions and the options compared |
| [docs/reports/](docs/reports/) | Corpus quality and evaluation results |
| [DATASET.md](DATASET.md) | Full dataset documentation: FST, Referred Precedents and Supreme Court collections |

## Setup

```
pip install -e ".[dev]"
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

## Adding a worker laptop

The hub laptop runs the questions; other laptops on the same network take sub-calls.
Only devices you add are trusted, and each has its own secret token.

```
# on the hub: trust a laptop (token shown once); --cidr limits it to your network
python -m fstlegal.cluster.hub add-device laptop-3050 --cidr 192.168.1.0/24
python -m fstlegal.cluster.hub list
python -m fstlegal.cluster.hub revoke laptop-3050      # stop trusting it

# on the hub: answer a question and let trusted laptops take sub-calls
python -m fstlegal.rlm.engine --serve-hub 8000 "your question"

# on the worker: fetch the same model files, start its own llama-server, then connect out
python scripts/fetch_runtime.py llama_cpp rlm_community
python scripts/serve.py chat rlm_community      # lower gpu_layers in config for a 4 GB card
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
| `fstlegal/pipeline/` | Baseline pipeline (RLM pipeline to follow) |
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
