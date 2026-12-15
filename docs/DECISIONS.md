# Architecture Decisions

Decisions that are expensive to change later. New entries go at the bottom. Past entries are not rewritten; a reversed decision is marked `Superseded by D-NNN`.

---

## D-001: Deployment topology — one hub laptop, pull-based worker laptops
**Date:** 2026-11-20 · **Status:** Accepted

**Context:** Several lawyers must use one web app with private case data, fully offline. The project also commits to running recursive LLM calls across a cluster of edge laptops. Today there is one laptop; more must be able to join in one or two steps without network configuration.

| Option | Good | Bad | Effort |
|---|---|---|---|
| Each lawyer runs everything on their own laptop | No shared server; data isolation is physical | No cluster; every laptop needs a GPU; corpus updates go to every machine | Low |
| Hub + workers (hub hosts app, DB, queue; workers pull LLM jobs) | One place for users, data and scheduling; workers stay simple; only the hub needs an open port | Hub is a single point of failure | Medium |
| Peer-to-peer cluster (exo-style, model split across devices) | Can run models larger than one device | Layer-split inference is latency-bound on Wi-Fi; no natural home for users and data | High |
| Central server, no workers | Simplest multi-user setup | Drops the distributed-inference contribution | Low |

**Decision:** Hub + workers. The hub laptop runs the web app, authentication, SQLite database, job queue, scheduler and its own model instance. Worker laptops run a worker agent and a model instance; they connect out to the hub and pull jobs.
**Why:** It is the only option that gives multi-user isolation and task-level distribution together, with networking limited to one inbound port on the hub.
**Why not the others:** Standalone laptops lose the cluster. Peer-to-peer splits one model across machines, which an 8B model that fits on each laptop does not need. Central-only drops the distribution goal.
**Consequences:** Workers never accept inbound connections. User data never leaves the hub except as the text of a single job. Hub backup becomes important.
**Revisit if:** A single model no longer fits on one laptop, or the hub's uptime becomes a real problem for users.

---

## D-002: Model and serving runtime — RLM-Qwen3-8B as GGUF on llama.cpp
**Date:** 2026-11-20 · **Status:** Accepted

**Context:** Hardware is an i5-13th gen, 16 GB RAM and an RTX 4050 with 6 GB VRAM, on Windows. The design follows the Recursive Language Models paper (Zhang, Kraska, Khattab, arXiv:2512.24601), whose post-trained model RLM-Qwen3-8B is published as `mit-oasys/rlm-qwen3-8b-v0.1` (bf16 safetensors, about 16 GB). Correctness matters more than speed.

| Option | Good | Bad | Effort |
|---|---|---|---|
| llama.cpp `llama-server` with a 4-bit GGUF of RLM-Qwen3-8B | Native Windows + CUDA; GPU/CPU layer split fits 6 GB VRAM; OpenAI-compatible API; single binary for workers | We must convert and quantize the model ourselves | Medium |
| Ollama | Easiest install; same llama.cpp engine | Less control over slots, context and offload; adds a background service | Low |
| vLLM | High throughput | No native Windows support; needs the full model in VRAM | High |
| Base Qwen3-8B, not the RLM fine-tune | Ready-made GGUF builds exist | Not trained for the recursive REPL loop | Low |

**Decision:** Serve a 4-bit quantized GGUF of RLM-Qwen3-8B with llama.cpp `llama-server` on every node. Keep base Qwen3-8B as the fallback model. Pin the quantization and model hash so every node runs identical weights.
**Why:** It is the paper's own model, it fits the hardware with partial GPU offload, and the same binary can ship inside the worker installer.
**Why not the others:** Ollama hides the settings the RLM loop needs. vLLM does not run on this hardware or OS. Base Qwen3-8B is not trained for the recursion pattern.
**Consequences:** Phase 3 must verify the model license, conversion and quality after quantization. Token speed with partial offload is unmeasured; expect it to be slow.
**Revisit if:** The model's license forbids this use, quality after 4-bit quantization drops noticeably on our evaluation set, or a better RLM-trained small model is released.

---

## D-003: Graph construction — deterministic graph from structured fields, not LLM entity extraction
**Date:** 2026-11-20 · **Status:** Accepted

**Context:** Each enriched case already carries structured laws, precedents, bench members, keywords and questions. Microsoft GraphRAG builds its graph by running an LLM over every chunk to extract entities and community summaries. On a single 8B model, that indexing would be slow and would add extraction errors to the graph.

| Option | Good | Bad | Effort |
|---|---|---|---|
| Deterministic graph: nodes and edges built from structured fields and statute text | Every edge is traceable to a source field; fast to rebuild; no LLM extraction errors | Misses relations not present in the structured fields | Low |
| Microsoft GraphRAG pipeline | Community summaries for broad questions | LLM-heavy indexing; extracted entities can be wrong; harder to cite | High |
| Hybrid: deterministic core + optional LLM-derived edges marked as such | Core stays reliable; can add relations later | Two edge provenances to manage | Medium |

**Decision:** Build the core graph deterministically. Leave room for LLM-derived edges later, stored with a `derived_by` provenance field and never used as a citation source.
**Why:** The tool's main promise is correct citations. Every edge must point back to a judgment or statute that a lawyer can check.
**Why not the others:** Full GraphRAG makes the graph itself a possible source of hallucination. The hybrid is kept as a later extension, not a starting point.
**Consequences:** Statute names must be normalized to canonical acts and sections before the graph is built. Data quality of `laws_json` and `precedents_json` directly limits graph quality.
**Revisit if:** Evaluation shows that retrieval misses relevant cases that share no laws or precedents with the query case.

---

## D-004: Storage — SQLite for records, graph edges, full-text and vectors
**Date:** 2026-11-20 · **Status:** Accepted

**Context:** The dataset is already in SQLite (`dataset/fst.db`). At full scale the corpus is about 2,000 judgments plus the Constitution and service statutes. Every node keeps a full copy of the public corpus. No extra services should be needed on worker laptops.

| Option | Good | Bad | Effort |
|---|---|---|---|
| SQLite (tables + FTS5 for BM25) + exact vector search over embeddings stored in SQLite + NetworkX for traversal | One file per node; nothing to install; easy to ship to workers | Exact vector search gets slow at large scale | Low |
| Neo4j + a vector database | Rich graph queries | Java service on every node; heavier install; two stores to keep in sync | High |
| SQLite + FAISS/LanceDB index files | Fast approximate vector search | Second artifact to version and ship | Medium |

**Decision:** SQLite holds cases, statutes, chunks, edges, FTS5 indexes and embeddings. Vector search is exact (brute force) over embeddings loaded into memory. The graph is loaded into NetworkX for traversal. The public corpus is shipped to workers as a versioned, hashed SQLite file.
**Why:** It matches the existing code, keeps the worker install to a single file and binary, and the corpus is small enough for exact search (estimate, to be measured in Phase 2).
**Why not the others:** Neo4j is heavy to install and run on every laptop. A separate vector index adds sync work without a measured need.
**Consequences:** Private user data lives in a separate hub-only database, so the public corpus file can be copied to workers safely.
**Revisit if:** Measured vector search latency becomes a bottleneck, or the corpus grows beyond about 10× its current planned size.

---

## D-005: Job queue and worker protocol — SQLite-backed queue on the hub, HTTP pull with leases
**Date:** 2026-11-20 · **Status:** Accepted

**Context:** The master (root) model creates sub-calls that must be queued, picked up by any available node, retried if a node disappears, and collected for the final answer. Windows laptops, no internet, and setup must be simple.

| Option | Good | Bad | Effort |
|---|---|---|---|
| Jobs table in hub SQLite; workers long-poll an HTTP API; each claimed job has a lease that expires and requeues | No extra service; failure handling is explicit; the hub's local executor uses the same path | We write the lease logic ourselves | Low |
| Redis + Celery/RQ | Mature task queue | Redis has no native Windows build; an extra service to run | Medium |
| RabbitMQ | Robust messaging | Heavy install; more than this needs | High |
| ZeroMQ | Fast, no broker | No persistence; we would build retries and state on top | Medium |

**Decision:** Jobs live in a hub SQLite table with states `queued → leased → done | failed`. Workers authenticate with a token issued at pairing, long-poll `POST /jobs/claim`, send heartbeats to extend the lease, and post results. An expired lease puts the job back in the queue. The hub runs a local worker that uses the same API, so one laptop and many laptops behave the same way.
**Why:** It needs nothing beyond the hub's web server, survives worker loss, and keeps all job state where the web app can show progress.
**Why not the others:** Redis and RabbitMQ add services that are awkward on Windows. ZeroMQ would need the same state tracking built on top.
**Consequences:** Job payloads carry the prompt and retrieved context, so workers do not need access to private user data. Writes go through one hub process to avoid SQLite write contention.
**Revisit if:** Job volume causes measurable SQLite write contention, or workers must run on a different network than the hub.

---

## D-006: Query routing — single call for simple questions, RLM for complex ones
**Date:** 2026-11-20 · **Status:** Accepted

**Context:** The RLM paper reports that RLM performance is "slightly worse on smaller input lengths", which suggests a trade-off between a base model call and an RLM (Zhang et al., Observation 3). The reproduction by Wang (arXiv:2603.02615) found depth-1 RLMs worse than a plain model on simple retrieval. The paper itself has no router: the RLM decides through its own code whether to make sub-calls.

| Option | Good | Bad | Effort |
|---|---|---|---|
| Always RLM | One path; matches the paper | Slower and worse on simple look-ups | Low |
| Always single call (RAG) | Fast | Fails once case papers and retrieved judgments exceed what the model handles well | Low |
| Router: simple → single call, complex → RLM | Uses each where it is stronger; the threshold can be measured | One more component to test | Medium |

**Decision:** A router in front of the pipeline. A question goes to the single-call path when it is a look-up (a named provision, a named case) or when the question, case papers and retrieved passages fit under a token threshold. Everything else goes to the RLM. The threshold is a configuration value set from measurements on our evaluation set, not assumed.
**Why:** It follows the trade-off the paper itself reports, and makes it measurable on legal data.
**Why not the others:** Always-RLM pays the short-input penalty on every simple question. Always-single-call cannot handle long case files.
**Consequences:** Every run records its route and the reason. The evaluation compares always-single, always-RLM and routed.
**Revisit if:** Measurements show one path is at least as good on both simple and complex questions.

---

## D-007: RLM scaffold — upstream RLM code and system prompt, extended with legal tools
**Date:** 2026-11-20 · **Status:** Accepted

**Context:** The model card for `mit-oasys/rlm-qwen3-8b-v0.1` says it "was trained on trajectories produced using a fixed system prompt" and "assumes the environment/scaffold from our RLM repo" (github.com/alexzhang13/rlm). The paper's negative results note that prompts did not transfer well across models. License check: the model is tagged MIT and its base, Qwen3-8B, is Apache-2.0; both permit academic and commercial use. In the paper's implementation all model calls are blocking and sequential; the authors note asynchronous calls could cut runtime substantially but did not implement them.

| Option | Good | Bad | Effort |
|---|---|---|---|
| Use the upstream scaffold and system prompt; add legal tools as extra REPL functions; replace the sub-call function with a queue-backed one | Keeps the model in the setting it was trained for | Must track upstream changes | Medium |
| Write our own scaffold and prompts | Full control | The fine-tuned model sees an unfamiliar setting; likely quality loss | Medium |

**Decision:** Build on the upstream RLM code. Keep its system prompt and conventions, add retrieval tools as REPL functions with a short description appended to the prompt, and replace the blocking sub-call with one that submits to the job queue. Batched sub-calls are submitted together so they can run in parallel across nodes.
**Why:** The fine-tuned model is only an advantage if it runs in the scaffold it was trained on. Parallel, distributed sub-calls are exactly the part the paper leaves unimplemented.
**Why not the others:** A custom scaffold throws away the fine-tuning.
**Consequences:** Prompt additions must be tested against the unmodified prompt (ablation). The upstream repo recommends vLLM; we run it against llama.cpp's OpenAI-compatible server, which must be verified in Phase 3.
**Revisit if:** The upstream scaffold cannot run against llama.cpp, or the legal-tool additions measurably hurt the fine-tuned model.

## D-008: Law versions from amendment footnotes
**Date:** 2026-11-21 · **Status:** Accepted

**Context:** A judgment applies the law as it stood when it was decided. Lawyers need to know when a cited case was decided under wording that has since changed, and whether any later case applied the new wording. Official texts (ESTACODE 2021, Pakistan Code) print only the current wording, with a footnote for each change giving the instrument and usually the date.

| Option | Good | Bad | Effort |
|---|---|---|---|
| Full text of every past version | Exact old wording can be quoted | Needs every past Gazette notification, which we cannot source | High |
| Change events from footnotes, current text only | Uses the sources we have; dates and instruments are official | Old wording is not shown, only that it changed and when | Medium |
| Do nothing | No work | Briefs can rely on cases decided under repealed wording without saying so | None |

**Decision:** Record each footnote as a change event (kind, instrument, date made, date effective) on its unit, plus the rule sets replaced by others with the date (E&D 1973 to E&D 2020, 11 Dec 2020). For each judgment in a brief, compare its decision date with these events and list later changes and the later judgments that applied the new wording. The model may add a view on whether the change matters; the brief labels it as opinion.
**Why:** It gives the lawyer the dates and the precedent position from official sources without pretending to reconstruct text we do not have.
**Why not the others:** Full versions cannot be sourced. Doing nothing leaves a correctness gap the tool exists to close.
**Consequences:** Judgments need a decision date (21 of the current 28 lack one; the full scrape must capture it). A change dated only by year counts as possibly after a decision in that year. Proceedings begun under old rules continue under them (E&D 2020, rule 21(2)), so a repeal before the decision is reported as such, not as an error.
**Revisit if:** Past Gazette notifications become available, so old wording can be stored as versions.

## D-009: What the RLM holds in `context`, and the root model's settings
**Date:** 2026-11-21 · **Status:** Accepted

**Context:** First live runs with base Qwen3-8B as the root (the RLM fine-tune is not converted yet). With only the question and case papers in `context` (often empty), the model spent its turns inspecting an empty dict. With thinking off, it paged through the list without a plan and never answered. It also wrote bare expressions, whose values upstream discards.

| Option | Good | Bad | Effort |
|---|---|---|---|
| Keep `context` to the question and case papers; model must search | Closest to the design text | Model wastes its turns when there are no papers | None |
| Preload `context` with retrieved provisions and full judgments, ids at the head of each | Gives the RLM long material to split across sub-calls, which is what it is for; same retrieval as the baseline, but full texts | More tokens per run | Low |
| Switch to the RLM fine-tune now | Trained for this scaffold | 16 GB download and conversion; not yet possible on this laptop's RAM without care | High |

**Decision:** Preload `context` (case papers, 8 provisions, 6 full judgments up to 30k characters each, with law-change notes). Let the root model think before each turn (2,500 tokens per turn); sub-calls do not think. Show the value of a bare last expression. Tell the model to read judgments with `llm_query_batched`.
**Why:** In the live test the run went from no answer in 12 turns to a cited six-section brief in 5 to 6 turns, with sub-calls.
**Why not the others:** An empty `context` makes the RLM a worse baseline. The fine-tune is still the target, and each of these changes is kept small so the fine-tune can be run with and without them.
**Consequences:** About 4 times the baseline's time per brief on one laptop; the sub-calls are what more laptops share (H2). These are deviations from the upstream scaffold and are listed in `fstlegal/rlm/prompts.py`.
**Revisit if:** The RLM fine-tune is running; then compare it with and without these changes.

---

## D-010: Router revised: split multi-part questions; RLM off by default
**Date:** 2026-12-10 · **Status:** Accepted (revises D-006)

**Context:** D-006 sent complex questions to the RLM. Measured since then (`docs/reports/rlm_vs_baseline.md`): the RLM with base Qwen3-8B cites 0.10 of the gold provisions against the baseline's 0.27–0.42, takes about 4 times as long, and makes 0–0.8 sub-calls per question, so it does not split work across laptops. The community RLM fine-tune gave no answer on 70 of 76 runs. The RLM paper reports gains only on inputs far longer than ours, with a model trained on the exact scaffold; Adaptive-RAG (Jeong et al., NAACL 2024) routes by query complexity to fixed multi-step strategies instead.

| Option | Good | Bad | Effort |
|---|---|---|---|
| Keep D-006 (complex → RLM) | Matches the proposal text | Sends the hardest questions to the weakest path | None |
| Split route: each part retrieved and answered as its own queued job, then one synthesis call | Small calls suit an 8B model in 8k; parts are independent jobs, so other laptops can take them | One more call per question; synthesis can run long | Medium |
| Drop routing; always baseline | Simplest | Multi-part questions get one retrieval for several issues | None |

**Decision:** Rule-based router (`fstlegal/pipeline/router.py`): numbered or several question-marked parts go to the split route; everything else to the baseline. The RLM route exists behind a flag and stays off until it beats the baseline on the long-input set. The synthesis call sees only the parts' claims and source labels, and its output is checked against the merged sources like any brief; if it is cut off, the parts' claims are kept as they are.
**Why:** It keeps every route at its best measured option, and keeps the distributed-sub-call design (D-001) in use with a pipeline that works.
**Why not the others:** D-006's RLM route currently lowers quality. Always-baseline gives up the decomposition that multi-part questions need.
**Consequences:** `fstlegal/eval/multipart_check.py` measures one call against the split route on two-question prompts from FST headnotes. The RLM stays the subject of FYDP-II work (scaffold match, quantisation).
**Revisit if:** The RLM beats the baseline on the long-input set, or the split route does not beat one call on multi-part prompts.

---

## D-011: Layer 2 case records in SQLite, not PostgreSQL
**Date:** 2026-12-10 · **Status:** Accepted

**Context:** The proposal names PostgreSQL for case and hearing records. The rest of the system (corpus, job queue, device registry) is SQLite files on the hub. Layer 2 serves one lawyer or one office on one machine.

| Option | Good | Bad | Effort |
|---|---|---|---|
| PostgreSQL | Many concurrent writers; what the proposal names | A server to install, secure and back up on every deployment | Medium |
| SQLite file (`data/workflow/cases.db`) | No server; one file to back up; same as the rest of the system | One writer at a time | Low |

**Decision:** SQLite, through `fstlegal/workflow/store.py`, whose small interface (cases, hearings, documents) could be moved to PostgreSQL without changing its callers.
**Why:** It fits the single-office, offline deployment and adds nothing to install.
**Why not the others:** PostgreSQL's concurrency is not needed at this scale.
**Consequences:** The file is excluded from git (`.gitignore`), like the device registry.
**Revisit if:** Several staff need to edit the same case records at once from different machines.

---

## D-012: Structured RLM: the recursive pattern with a fixed program
**Date:** 2026-12-10 · **Status:** Accepted (experimental until the long-input results are in)

**Context:** The free-form RLM (D-007, D-009) needs the root model to write the program that slices the input and makes sub-calls. Qwen3-8B does not: 0–0.8 sub-calls per question, gold provision recall 0.10–0.11 against the baseline's 0.27–0.57. The community fine-tune trained for this answered 6 of 76 runs. Fine-tuning our own is not feasible in the time: no trajectories to train on, no stronger offline model to distil from, and QLoRA of an 8B model is at the edge of a 6 GB card.

| Option | Good | Bad | Effort |
|---|---|---|---|
| Keep the free-form RLM, tune prompts | Closest to the paper | Months of prompt work with no sign of progress | High |
| Fine-tune or distil a root model | The paper's route | No data, no teacher, no time on this hardware | Very high |
| Fixed program, model does the reading: split the papers, read each part in a queued sub-call, search the graph for each issue found, write the brief from the digest | Keeps the RLM's ideas (input held outside the window, sub-calls over slices, programmatic aggregation); each call is a small task an 8B model does well; sub-calls are jobs other laptops can take | The model no longer chooses its strategy | Low |

**Decision:** `fstlegal/rlm/structured.py`. Parts of 7,000 characters (up to 12, evenly spread for longer files) are read by queued sub-calls that return facts, issues and named provisions as JSON. The three issues raised most often are each searched with graph RAG; their top provisions and cases join the question's sources. One final call writes the brief from the digest of every part and those sources, and the brief is checked like any other.
**Why:** The baseline sees only the first 9,000 characters of the case papers; this reads all of them, and searches for every issue they raise, not only the question.
**Why not the others:** See the table.
**Consequences:** Measured on 100 long FST case files against the LLM alone, vanilla RAG and graph RAG (`docs/reports/long_*.json`). Becomes the router's route for long papers if it wins.
**Revisit if:** A root model that writes good decomposition code fits the hardware, or it loses on long inputs.

---

## D-013: Judgment structure from the judgments' own wording (Objective 2, first part)
**Date:** 2026-12-10 · **Status:** Accepted

**Context:** Objective 2 asks for section segmentation, each side's arguments, and how cited cases were treated. A trained segmenter (HiCoBERT, LeJA) needs labelled Pakistani judgments we do not have; running the 8B model over 24k judgments would take days of GPU time. Pakistani service judgments are formulaic: counsel "contended", "argued", "placed reliance on"; the court writes "we have heard", "reliance is placed on", "distinguishable".

| Option | Good | Bad | Effort |
|---|---|---|---|
| Train a segmenter | Best coverage | No labelled data; weeks | High |
| LLM over every judgment | Handles any wording | Days of GPU; unchecked output at scale | High |
| Rules on the judgments' wording, every claim traceable to a sentence | Minutes on a CPU; every label shows the sentence it came from | Misses unusual wording, mostly in old judgments | Low |

**Decision:** `fstlegal/corpus/structure.py`, written to `data/build/structure.db`: sections (facts, arguments, reasons, decision), argument sentences with the side that made them, and for each citation edge the sentence citing the case, labelled as cited by the appellant or the department, followed, distinguished, not followed, or referred to. The app shows a cited judgment's arguments and how later judgments treated it.
**Why:** It delivers the core of Objective 2 (arguments raised, and how precedent was treated) with a visible source sentence for every label.
**Why not the others:** See the table; the LLM route remains the way to fill the gaps.
**Consequences:** Coverage at first build: 98% of FST citations located in the text; arguments found in 1,665 of 2,176 FST judgments; a reasoning section in 841. The labels are not yet used by the brief pipeline (kept out of the 2026-12-10 evaluation runs so their results stay comparable).
**Revisit if:** A labelled sample shows low precision, or the LLM is used to label what the rules miss.

## D-014: Named entities from a trained token classifier, linked into the graph apart from the field edges
**Date:** 2026-12-14 · **Status:** Accepted

**Context:** The committee noted that Objectives 2 and 3 name entity extraction and that the graph was built only from structured record fields. A public annotated set exists for Pakistani judgments (Zenodo 21671415, CC BY 4.0: 214 Supreme Court civil appeal judgments, 14 entity types).

| Option | Good | Bad | Effort |
|---|---|---|---|
| Regular expressions and gazetteers | No training | Names of people and organisations are out of reach; nothing to report as accuracy | Low |
| Indian legal NER model (OpenNyAI) | Ready made | Trained on Indian courts; no measure on ours without annotation; spaCy pipeline pinned to old versions | Medium |
| Ask the 8B model | Any entity type | Days of GPU for 24k judgments; spans must be checked | High |
| Fine-tune RoBERTa-base on the Pakistani set | Matches our courts; measured on the authors' held-out split; minutes on the laptop GPU | Trained on Supreme Court text; other courts unmeasured | Low |

**Decision:** `fstlegal/corpus/ner.py`: fine-tune RoBERTa-base, report exact-span precision, recall and F1 on the held-out judgments (`docs/reports/ner_eval.json`), extract every judgment into `data/build/entities.db` with the sentence of each entity, and add edges REFERS_TO, CITES_TEXT, MENTIONS_ORG, HAS_RESPONDENT and HAS_COUNSEL to the graph. These are never merged with APPLIES or CITES. Retrieval uses them only as far as the leave-one-out evaluation shows a gain (`--entities`, `FSTLEGAL_ENTITIES`).
**Why:** The only option that is both trained on Pakistani judgments and measurable.
**Consequences:** torch and transformers are needed at build time only, in their own environment (`.venv-ner`). The application reads the SQLite result and needs neither.
**Revisit if:** A hand-annotated FST sample shows much lower accuracy than the Supreme Court test split.
