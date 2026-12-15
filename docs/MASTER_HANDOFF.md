# Master Handoff Document

## Revision History

| Name | Date | Reason for changes | Version |
|---|---|---|---|
| Project team | 2026-12-15 | First complete master document, written for the mid defence (18 December 2026) | 1.0 |

## Application Evaluation History

| Comments (by committee) | Action taken |
|---|---|
| Who is this for? | Chapter 2 and SRS 1.4, 2.3. |
| Aren't these cases public anyway? | Chapter 2.3. |
| Why not upload the files to an online AI model? | Chapter 2.4. |
| Would this work on three PCs? | Chapter 10. |
| Why use an RLM, and where does it help? | Chapter 8.4. |
| What security features does it have? | Chapter 11. |
| Objectives 2 and 3: named-entity extraction is not in what you built. | Chapter 7.3; decision D-014. |

## § How to use this document

This is the one document that explains the whole project and can be used to rebuild it, run it,
defend it and continue it. Part A (chapters 1 to 19) is written to be read in order by someone
who has never seen the project. Part B (the appendices) contains the controlled documents
unchanged: the Software Requirements Specification, the Software Design Specification, the Test
Plan, the decision log, the literature review and the results summary. When Part A and an
appendix disagree, the appendix is the controlled text and Part A should be corrected.

Every number in this document comes from a file in the repository, named next to it. Where a
number was measured, the command that produced it is in the report named. Where something is
planned and not built, this document says so in the same sentence.

| If you want to | Read |
|---|---|
| Understand the project in ten minutes | Chapters 1 and 3 |
| Explain it to a committee | Chapters 2, 8, 10, 11 and 18 |
| Rebuild it from nothing | Chapter 14 |
| Run the demo | Chapter 14.3 and `docs/DEMO.md` (Appendix I) |
| Continue the work | Chapters 16 and 17 |
| Check a requirement or a test | Appendices B and D |

## 1. The project in one page

**Name.** Secure, Offline AI System for Legal Research and Workflow Support; in the repository
the FST Case-Preparation Assistant.

**What it is.** A tool for lawyers who file appeals before the Federal Service Tribunal (FST) of
Pakistan. A lawyer types a legal question and, optionally, the papers of the case. The system
searches a knowledge graph that links 24,113 judgments, the Constitution and the service
statutes, and writes a short brief in which every claim points to a source. A claim that cites a
source the system did not retrieve is removed. Everything runs on the firm's own laptops with no
internet: the model, the search index, the case records.

**Who it is for.** Small firms (two to ten lawyers) that take service appeals and have no
research staff and no budget for paid databases.

**Why offline.** The judgment is public, the appeal file is not. Client privilege, government
data rules and the 2026 guidelines on AI in judicial institutions keep the file on the firm's
machines (chapter 2).

**What is built (mid defence, 15 December 2026).**

- A corpus of 24,113 judgments (FST 2,176; referred cases 1,907; Supreme Court 20,030), 473 statute provisions from nine acts and rules, and 453 recorded amendments.
- A knowledge graph with 332,268 edges, and a named-entity model that found 696,608 entities in 24,082 judgments.
- Search (keyword, embedding, graph, fusion), a router that splits multi-part questions, a structured recursive language model (RLM) that reads long case files in parts, and a citation check.
- A case workflow: cases, hearings, the judge's remarks, an analysis document, reminders, PDF and Word upload.
- A job queue, a hub, trusted worker laptops with their own tokens, and automatic master and standby failover with etcd, run on two real laptops.
- A browser app with a security policy, 264 automated tests, and the SRS, SDS and test plan on the SEECS templates.

**Headline results** (Qwen3-8B on one RTX 4050, the judgment hidden from search; share of the
provisions the tribunal applied that the answer cites):

| Setup | Short questions | Long case files |
|---|---|---|
| Model alone | 0.075 | 0.395 |
| Vanilla RAG | 0.167 | 0.547 |
| Our graph RAG | 0.421 | 0.642 |
| Graph RAG with structured RLM | not run | 0.631 |

**What is not built.** Logins and per-case access, TLS between machines, etcd login, encrypted case
storage, OCR for scanned files, answers graded by lawyers, a mobile app. These are the plan
after the mid defence (chapter 17).

**Three facts to say before anyone asks.** (1) Entity links did not improve search: recall fell from
0.677 to 0.660, so ranking does not use them; they help reading. (2) The RLM ties plain graph RAG
at twice the time; it is used only for long files. (3) The second laptop has a 4 GB card and is
slower, so we claim a second trusted machine, not a speed-up.

## 2. Background and problem

### 2.1 Who and what

Service appeals are filed by government employees: dismissal, promotion, pension, seniority.
They turn on a small body of law (the Constitution, the Civil Servants Act 1973, the Service
Tribunals Act 1973, the Efficiency and Discipline Rules 2020, the ESTACODE rules) and on earlier
judgments of the tribunal and the Supreme Court. Finding the provision that decided a similar case
is reading, not searching: judgments are long, cite the law in free text and treat earlier cases
in ways a keyword search cannot see.

Service law was chosen first because one forum gives a defined body of law and a measurable
answer key: every judgment states which provisions the tribunal applied.

### 2.2 Users

Small firms of two to ten lawyers. They have the same hearing dates as large firms and no research
staff. The work is: find the rules and similar judgments, see how each side argued, and prepare for
what the bench asked at the last hearing.

### 2.3 Are the cases public anyway?

The tribunal's judgment is published. The appeal file is not. The Service Tribunals Act 1973 s.5(2)
makes the Tribunal a civil court for deciding appeals; the Service Tribunals (Procedure) Rules 1974
r.27 give copies and inspection of the record to the parties, and r.21 sends the signed order to the
parties and to the Establishment and Law Divisions. Nothing opens the memorandum of appeal, the
department's reply, the inquiry record or the lawyer's notes to the public. Those are what the
system reads.

### 2.4 Why not an online AI model?

- Client privilege: an advocate may not disclose client communications without consent (Qanun-e-Shahadat Order 1984, Art. 9).
- Government data: the Cloud First Policy 2022 lets only open and public data be processed outside Pakistan, which matters for a government client.
- The judiciary's own guidelines on AI (29 April 2026) protect confidential court records and prefer locally developed systems. *Ishfaq Ahmed v. Mushtaq Ahmed* (PLD 2025 SC 582): AI may assist, not decide.
- No data protection law is in force, so a client has no remedy if a provider misuses the data.
- Online models invent law: in our long-file test, 74% of the model-alone claims cited a source it was never given.

### 2.5 Market analysis

| | Runs on the firm's PCs | Pakistani service law | Reads the lawyer's file | Checks each citation | Hearing follow-up |
|---|---|---|---|---|---|
| Global tools: CoCounsel, Lexis+ AI, Vincent, Harvey | No: cloud | Not their focus | Yes, by upload | A 2025 study found 17 to 33% wrong answers in leading commercial tools | No |
| Pakistani AI tools: QanoonAI, PakLegalAI, DigiLawyer, Alwakeelo AI, others | Not stated | Case law and statutes | Not stated | Not stated | Not stated |
| This project | Yes, offline | FST, referred cases, Supreme Court | Yes | Unsupported claims removed | Yes |

Sources: vendor descriptions and the Stanford CodeX Legal Tech Index; the study is Magesh et al.,
*Hallucination-Free? Assessing the Reliability of Leading AI Legal Research Tools*, J. Empirical
Legal Studies, 2025 (arXiv:2405.20362). We did not test any of these tools, so the first two rows
say "not stated" where we do not know. Commercial prices are per seat and mostly unpublished, so
none is quoted.

### 2.6 Literature in short

Full review: Appendix F, 37 references. Four lines of work matter.

1. Retrieval-augmented generation (Lewis et al. 2020) and graph retrieval (Edge et al. 2024, HippoRAG, LightRAG). We use a graph whose edges come from record fields and the judgment's own text, never from a model, so every edge can be traced to its source.
2. Recursive language models (Zhang, Kraska, Khattab 2025). We keep the pattern (split, read, search, write) but fix its steps, because the free-form version failed on an 8B model (0.106).
3. Legal hallucination (Dahl et al. 2024; Magesh et al. 2025): why every claim is checked against a retrieved source.
4. Local inference (llama.cpp, Qwen3) and distributed inference (Petals, exo). We distribute whole jobs, not model layers, because the 8B model fits on each machine.

The gap: no system over Pakistani service-tribunal judgments; no graph joining statutes and
tribunal decisions; no offline, checked tool for one forum; no hearing-to-hearing follow-up.

## 3. Objectives and status

The six proposal objectives, and where each stands on 15 December 2026.

| # | Objective | Built | Still open |
|---|---|---|---|
| 1 | Data pipeline | 24,113 judgments, 473 provisions, 453 amendments; one ingestion pipeline and a quality report | New sources; provenance review (chapter 16) |
| 2 | Structuring | Sections, arguments by side, points for determination, principles, treatment of cited cases (rules); named entities (trained model) | Entity accuracy on tribunal text not hand-checked |
| 3 | Graph retriever | Graph of record links and entity links; BM25, embeddings, fusion; recall@10 0.24 to 0.69 | Reranking |
| 4 | Reasoning on a cluster | Router, structured RLM, hub, trusted workers, master and standby failover on two laptops | Third node; TLS and etcd login |
| 5 | Case workflow | Hearings, remarks, analysis, reminders, PDF and Word upload | Logins, OCR |
| 6 | Evaluation | 100-judgment tests, entity scores, hand checks, 264 automated tests | Lawyer review |

## 4. Methodology and process

### 4.1 Design method

Object-oriented, with data pipelines as plain functions (SDS 2). The long-running parts have state
and interchangeable implementations and are classes: `Retriever`, `Router`, `JobQueue`, `Worker`
and its remote form, `CaseStore`, `Election`. The corpus build and entity extraction are one-way
transformations of records, written as functions over dataclasses.

### 4.2 Process model

Incremental, iterative and measured. Each increment (corpus, graph, retrieval, brief, router,
RLM, workflow, cluster, entities, failover) produces a working system and a measurement on the same
test set; the next increment is chosen from the result. The main risk of the project is whether a
technique works on an 8-billion-parameter model on one laptop. A waterfall plan would have fixed
each choice before any evidence existed. Four decisions the measurements made:

| What we tried | What it measured | Decision |
|---|---|---|
| Free-form recursive model | 0.106 correct provisions on long files | Replaced by fixed steps (0.631), D-012 |
| Plain retrieval, then graph | 0.547, then 0.642 on long files | Graph is the default, D-003 |
| Entity links in ranking | Recall 0.677 to 0.660 | Kept for reading, not ranking, D-014 |
| More model time (deep research) | No gain in recall | An experiment, off by default |

### 4.3 The test method

Leave-one-out. A real FST judgment is hidden from search. The question is built from its facts. The
answer is scored on the share of the provisions the tribunal actually applied that the answer cites,
after claims citing sources the system did not retrieve are removed. Every setup being compared uses
the same model, the same prompt, the same source budget and the same checker. The sample is 100 random
judgments (28 for the model-alone short-question run), 2,000 queries for retrieval alone, 97 prompts
for multi-part questions.

### 4.4 Engineering rules

- Python 3.14 in `~/envs/main`; lint `ruff check .` (line length 100); tests `pytest -m "not model"`; CI runs lint, the corpus build and the tests on every push.
- Every decision that changes the design is recorded in `docs/DECISIONS.md` with the options compared.
- Commits are authored by Muhammad Hamdan Ishfaq only; no AI co-author lines or "generated with" text.
- Work goes on `testing/*` branches and is combined into `merge-design-docs`; nothing is merged into `main` without the owner's say.

### 4.5 Timeline of the work

The dates are those of the repository's commits (`git log`) and, for 14 and 15 December, of the
files on the working laptop, which are not committed yet.

| When | What was done |
|---|---|
| 20 to 24 Nov | Judgment parser; 2,176 FST judgments; Constitution and statutes parsed; corpus; keyword, embedding and graph search; baseline brief; first SRS, SDS and test plan; job queue; first recursive model; closed-book reference |
| 4 to 7 Dec | All three case collections (24,113 judgments); one ingestion pipeline; hub, trusted devices and remote worker; baseline check on 100 judgments |
| 10 to 13 Dec | Router with split route; case workflow; structured RLM; arguments and treatment (Objective 2); graph against plain RAG on 100 judgments; browser app; deck; deep research experiment |
| 14 to 15 Dec | Named-entity model; upload; reminders; model check for workers; master and standby failover on two laptops; SRS, SDS on the SEECS templates; demo video re-recorded |

## 5. Data

### 5.1 Sources

- **FST judgments** (2,176): the tribunal's judgments with record fields (case number, date, author, law references, outcome, headnote where one exists: 1,020 have headnotes).
- **Referred cases** (1,907): precedents the judgments cite.
- **Supreme Court judgments** (20,030): 20,044 saved pages, kept gzipped in the repository.
- **Statutes**: the Constitution of Pakistan (articles with titles and footnotes), the Service Tribunals Act 1973, the Civil Servants Act 1973 with its Appeal Rules 1977 and Appointment, Promotion and Transfer Rules 1973, the Efficiency and Discipline Rules 2020, and the federal service rules with their amendment history from ESTACODE: 473 statute units from 9 acts and rules, 453 recorded amendments.
- **Annotated entity data**: Zenodo record 21671415 (CC BY 4.0), 214 annotated Supreme Court judgments, used to train the entity model.

Full documentation of the case collections: `DATASET.md`, `DATASET_INFO.md`.

### 5.2 Pipeline

`python -m fstlegal.corpus.build` (about 40 s, 1 GB of memory) reads the three case databases in
`dataset/` and every statute source and writes `data/build/corpus.db`:

| Stage | Module | What it does |
|---|---|---|
| Case checks | `corpus/cases.py` | Every record passes the same checks; what is dropped or repaired is counted by reason in the quality report |
| Judgments | `corpus/judgments.py` | Paragraphs, ruling text, citation keys, outcome (`outcomes.py`) |
| Law references | `corpus/laws.py`, `citations.py` | Free-text references ("section 4 of the Act") resolved to canonical acts and sections; 17,104 references stay unresolved and are counted |
| Statutes | `constitution.py`, `statutes.py`, `estacode.py`, `amendments.py` | Articles and sections with their versions |
| Chunks | `chunking.py` | 135,438 chunks for search |
| Graph | `build.py` | 332,268 edges: judgment to provision, judgment to judgment, with the source field on each edge |
| Structure | `structure.py` | `data/build/structure.db`: sections, arguments, treatments, statements (about 1 minute) |
| Entities | `ner.py` | `data/build/entities.db`: 696,608 entities, 113,864 links |

Fields filled in from the judgment text instead of the record (author, law references, outcome) are
marked as such (`law_source`, `outcome_source`) and on graph edges (`source_field`).

### 5.3 Stores

| File | Holds | Size |
|---|---|---|
| `data/build/corpus.db` | judgments, statute units, chunks, edges, FTS index | 719 MB |
| `data/build/structure.db` | sections, arguments, treatments, points | 221 MB |
| `data/build/entities.db` | entities and their links | 230 MB |
| `data/build/vectors_*.npz` | embedding cache per corpus hash and model | 156 MB each |
| `data/workflow/cases.db` | cases, hearings, remarks, analysis documents | small |
| `data/cluster/registry.db` | trusted devices (token hashes), last seen | small |

The build folders are git-ignored; the case and device files are git-ignored because they hold
client data and secrets.

### 5.4 Provenance caveat

The proposal states that sources whose terms prohibit scraping are not used. 45 FST pages were
fetched through rotating proxies (`dataset/fetch_fst_pages.py`). SRS constraint C5 says judgments are
collected only within the terms of their sources. Before the defence the owner must either exclude
those pages from the reported results or disclose how they were obtained (chapter 16).

## 6. Knowledge graph and retrieval

### 6.1 The graph

Nodes: judgments, statute units (articles and sections), acts. Edges: APPLIES (judgment to provision),
CITES (judgment to judgment), and named-entity links from the text, kept apart from the record-field
links so each kind can be measured: 46,284 judgment-to-provision and 30,298 judgment-to-judgment links
from record fields, plus entity links taken from the text: 33,637 legal references, 18,974 cited
cases, 44,253 organisations and 16,165 counsel. Decision D-003: the graph is built
deterministically from structured fields, not by a model, so every edge has a source.

### 6.2 Retrieval modes

| Mode | What it is |
|---|---|
| `bm25` | Keyword search (SQLite FTS) over chunks |
| `dense` | Qwen3-Embedding-0.6B vectors; each chunk is embedded with its judgment's title and keywords (scheme `ctx2`) |
| `hybrid` | Reciprocal rank fusion of bm25 and dense (k = 60) |
| `bm25+graph`, `hybrid+graph` | The above plus a graph signal: provisions applied by judgments similar to the query, weight 2.0 |

### 6.3 Results (leave-one-out, 2,000 queries, correct provisions in the top 10)

| BM25 | Dense | Hybrid | BM25 + graph | Hybrid + graph |
|---|---|---|---|---|
| 0.240 | 0.209 | 0.239 | 0.677 | **0.685** |

The graph is what moves the number: a keyword search finds the wording, the graph finds the law that
similar cases applied. Sources and reports: `docs/reports/retrieval_*.json`, `retrieval_tuning.md`.

### 6.4 The entity finding

Adding entity links to ranking did not help: recall at 10 went from 0.677 to 0.660 with text
references and did not change with departments (`docs/reports/retrieval_entities.json`). The links
stay in the graph for reading and browsing (the app shows each judgment's entities with their sentence)
and are off in ranking (`FSTLEGAL_ENTITIES`, default none).

## 7. Judgment structure and named entities

### 7.1 Structure (Objective 2, D-013)

Rule-based, from the judgments' own wording: sections (facts, arguments, reasoning, order), each
side's arguments, points for determination (309 FST judgments), principles (650), and how each cited
case was treated (followed, distinguished, not followed, or merely relied on). 37,452 arguments and 28,730
treatments in `structure.db`. A hand check of 60 labels by one reviewer: treatment 29/30 (97%),
argument side 22/30 (73%) (`docs/reports/objective2_check.md`). A second reviewer is still needed.

### 7.2 Named entities (D-014)

A RoBERTa-base token classifier (`FacebookAI/roberta-base`) trained on the 214 annotated Supreme Court
judgments (fourteen entity types) on this laptop, in its own environment (`.venv-ner`, because torch is
large). It reads every judgment in the corpus and writes `entities.db`; each entity keeps its sentence
so the app can show it.

| Entity type | F1 |
|---|---|
| Dates | 0.96 |
| Persons | 0.87 |
| Cases cited | 0.83 |
| All types (precision 0.75, recall 0.85) | 0.80 |
| Respondents | 0.35 |
| Courts cited | 0.29 |

Scores are exact span and type on the authors' held-out Supreme Court split
(`docs/reports/ner_eval.json`). Accuracy on tribunal judgments is assumed similar and has not been
hand-checked; respondents and cited courts are weak and should not be relied on.

### 7.3 The committee's comment

The committee said named-entity extraction was not in what we built. It now is: a model trained on
annotated Pakistani judgments reads all 24,113 judgments; its entities are linked into the graph and
shown in the app. It did not improve search (6.4), and the slides and the SDS say so.

## 8. Reasoning pipelines

### 8.1 Baseline (retrieve, then one call)

`fstlegal/pipeline/baseline.py`. The question (and up to 9,000 characters of case papers,
`PAPER_CHARS`) goes to the retriever; the best eight statute provisions and four cases go to one model call that returns a
brief in a fixed JSON schema (sections: relevant law, similar cases, law changes, opposing arguments,
and so on). Provisions the case papers name and provisions that similar cases applied are added as
sources. The citation check then removes any claim whose source was not retrieved.

### 8.2 Router (D-006, D-010)

`pipeline/router.py`. Plain rules on the text, no classifier: one question goes to the baseline;
a numbered multi-part question (up to four parts) is split, each part retrieved and answered as its
own job on the queue, and one call joins the parts into a single brief; very long case papers
(over 27,000 characters) go to the structured RLM. Split route on 97 prompts: 0.561 against 0.486 for
one call (better on 26, worse on 14), at about three times the time (142 s against 44 s).

### 8.3 Citation and claim checks

`check_citations` removes claims citing a source that was not retrieved: every kept claim cites a real
source. The optional claim check (FR-13, `rlm/deep.py` verifier) asks a model call whether the cited
passage supports the claim and reports unsupported and partly supported claims; its own precision is
not yet measured on a hand-labelled sample.

### 8.4 RLM, free-form and structured (D-007, D-009, D-012)

The model's context holds about 12,000 tokens (`-c 12288`); a case file can pass 100,000 characters.
A recursive language model lets the model read a long input through a REPL by calling itself on pieces.

- **Free-form** (upstream scaffold with legal tools; `rlm/engine.py`): 0.106 correct provisions on long files with an 8B model; the community fine-tune collapsed after two turns (70 of 76 judgments ended with no answer).
- **Structured** (`rlm/structured.py`, D-012): fixed steps. Split the file into parts of 7,000 characters with 300 overlap (at most 12 parts), read each part as its own job (finds issues and named provisions), search the graph for each of up to three issues, and write one cited brief. 0.631 on long files against 0.547 for plain RAG and 0.642 for graph RAG with one call.
- Against plain RAG the structured RLM is better on 26 files and worse on 10; against graph RAG it ties, at about twice the time (95 s against 50 s), and it is slightly ahead on the longest files (0.619 against 0.602, not significant). It reads the whole file, where the baseline sees only the first 9,000 characters, so the router uses it for long files only.

### 8.5 Deep research (an experiment)

`rlm/deep.py`: whole-file reading, wide screening, reasoning, claim checks, voting, every call queued.
Results S0 to S3 (`docs/reports/deep_research.md`): more model time on an 8B model does not raise recall.
Retrieval puts about 0.70 of the correct provisions in the eight sources the brief sees and 0.79 in the
top 48, so the limit is what reaches the model. It is off by default.

### 8.6 Full results

All on Qwen3-8B Q4_K_M on one RTX 4050 (6 GB), source judgment hidden (`docs/reports/mideval_status.md`):

| Test | Model alone | Vanilla RAG | Graph RAG | Graph RAG + structured RLM |
|---|---|---|---|---|
| Retrieval alone, provisions in top 10 (2,000 queries) | n/a | 0.239 | 0.685 | n/a |
| Short questions, found (100) | 0.075 (28) | 0.167 | 0.421 | n/a |
| Long case files, found (100) | 0.395 | 0.547 | 0.642 | 0.631 |
| Long files, claims removed | 73.9% | 16.2% | 13.9% | 16.3% |
| Long files, seconds per answer | 50 | 53 | 50 | 95 |
| Two-part questions, found (97) one call / split | n/a | n/a | 0.486 / 0.561 | n/a |

Timings today on this laptop (recording of 15 December): question with claim check 75 s; two-part
question with two local workers 148 s; long file read whole 95 s; hearing analysis 138 s.

## 9. Case workflow (Layer 2)

`fstlegal/workflow/` and the "My cases" page. Records are in SQLite (D-011), not a server database.

- A **case** has a number, court, client, papers, a reminder lead time (default 3 days) and a closed flag.
- A **hearing** has a date and the judge's **remarks**.
- An **analysis document** is generated from the remarks: the system researches the points the bench raised and writes a cited document for the next hearing (`analysis.py`).
- **Reminders** appear only within a case's lead time.
- **Upload**: PDF, Word and text are read (`extract.py`, PyMuPDF and python-docx); other types, broken files and scans without text are refused with a message. OCR is not built.
- `scripts/demo_cases.py` creates three SAMPLE cases dated relative to today.

## 10. Cluster and high availability

### 10.1 Design (D-001, D-005)

One **hub** serves the web app and the job queue. **Workers** (laptops with their own model server)
connect out to the hub, claim jobs, run them on their own `llama-server` and return the result. A
worker needs no open port.

- **Queue** (`cluster/queue.py`): SQLite; a worker claims the highest-priority queued job and holds a lease (120 s) that heartbeats extend; if the lease runs out the job goes back to the queue; after three failures it is marked failed. Interactive jobs run before background ones.
- **Trusted devices** (`cluster/registry.py`): added with `hub add-device NAME --cidr RANGE`, which prints a token once; only its hash is stored; the token is valid only from the allowed address range; `revoke` stops trusting a device. Device names are unique, even when revoked.
- **Hub API** (`cluster/hub.py`): bearer-token calls: heartbeat, claim (long poll, 20 s), job heartbeat, complete, fail; `/nodes` with an admin token. A device silent for about 45 s loses its jobs to the queue.
- **Model check** (FR-22): the hub refuses (409) a device whose loaded model file name differs from its own, so answers come from one model. Every node runs the pinned llama.cpp b12588 and the same `Qwen3-8B-Q4_K_M.gguf` (`config/runtime.toml`).
- **Worker** (`cluster/remote_worker.py`): waits for its model server, joins, follows the master.

### 10.2 Master and standby failover (SRS FR-42, NFR-19; `docs/HA.md`)

Two laptops can both serve the app; etcd decides which does.

- **Election** (`cluster/coord.py`): the node that creates the key `/fstlegal/leader` with a 15 s lease is master and renews it every 3 s. If it cannot renew for 70% of the lease it stops serving by itself. etcd is reached through its JSON gateway with httpx, so no extra Python package.
- **Replication** (`cluster/replica.py`): the master serves a consistent copy of its case store and device list at `/replica/<name>` (admin token); the standby fetches it every 5 s and swaps it in only when it changed.
- **Supervisor** (`scripts/ha_node.py`, `scripts/ha.sh`): runs on every node; starts the app only while the node is master and stops it when the role is lost; the app exits when its supervisor dies (`die_with_supervisor`).
- **Safety rules found in the rehearsal:** a node may become master only after it has copied a master's state once (or is started with `--bootstrap`); a master address read from etcd is used only if its host is one of the cluster's own nodes; the standby prints why a copy failed.
- **Workers follow the master**: `remote_worker --etcd URL,URL,...`.

### 10.3 The two-laptop setup

| | Hub laptop (Linux, RTX 4050 6 GB) | Worker laptop (Windows, RTX 3050 4 GB) |
|---|---|---|
| Address on the hotspot | 192.168.137.10 (fixed) | 192.168.137.1 (the hotspot router) |
| etcd members | `hub` (2379/2380) | `win1` (2379/2380), `win2` (2479/2480) |
| Model servers | chat 8080, embeddings 8081 | chat 8080 (`-ngl 18`, Vulkan build), embeddings 8081 (CPU) |
| Node | `ha_node hub` | `ha_node win` |

**Why three etcd members and two on the second laptop.** etcd needs a majority. Two members cannot tell
a dead partner from a cut cable, so they could never fail over safely. With three, one laptop can fail
and the other two members still agree. The price with two laptops: if the Windows laptop dies, the hub
laptop has one of three members, loses the majority, and gives up the master role after about 10 s. A
client site uses three machines (SDS 3.7).

### 10.4 Rehearsal results (15 December, by hand)

| Test | Result |
|---|---|
| Two-part question, one part on each laptop | Both parts done; 352 s (the 4 GB laptop is slower) |
| Master stopped cleanly | Standby serves in about 1 s |
| Master killed (crash) | Standby serves in 16 to 18 s; the old master's app exited by itself |
| Worker laptop follows the master | Yes, both ways, without a restart |

Two faults were found and fixed in the rehearsal: an old master app left running after its supervisor was
killed (two masters at once), and a standby with an empty copy taking over and overwriting the device
list and cases (it never had copied). Both have tests (`tests/test_ha.py`, 11 tests).

### 10.5 Limits

etcd has no login or TLS yet and its ports are open to the office network (bound to the node address,
not every interface); someone on that network could stop an election (a denial of service) but a
standby or worker only follows a master whose host is a cluster node, so secrets are not sent elsewhere.
The replication link is plain HTTP with a shared admin secret and the case store is not encrypted. The
app listens on 127.0.0.1 (no logins yet), so after a failover the lawyer opens the app on the standby
laptop. A queued model call in flight when the master dies is asked again after its lease runs out.
The two laptops' clocks differ (the Windows laptop is not time-synchronised); etcd warns of drift, the
election does not depend on it. The second laptop is slower, so no speed-up is claimed.

### 10.6 Operating it

Full commands: `docs/HA.md`. In short, with `FSTLEGAL_ADMIN_TOKEN` the same on both nodes:

```
python scripts/etcd_member.py --new --name hub --ip 192.168.137.10 \
    --cluster hub=192.168.137.10:2380,win1=192.168.137.1:2380,win2=192.168.137.1:2480
FSTLEGAL_ADMIN_TOKEN=... scripts/ha.sh hub http://192.168.137.10:8000 \
    http://192.168.137.10:2379,http://192.168.137.1:2379,http://192.168.137.1:2479
python scripts/ha_status.py --etcd <the three URLs>      # who is master
```

## 11. Web app and security

### 11.1 The app

FastAPI and one vanilla-JavaScript page with bundled fonts (`app/web/static`), served on 127.0.0.1:8501
(`fstlegal/webapp.py`, `fstlegal/service.py`). Pages: Research, My cases, Cluster, Results. Research: a
question (numbered parts are split) and optional case papers give a cited brief; the Sources panel
shows each cited judgment's graph links and, for a judgment, its sections, arguments, points,
treatment and named entities. Cluster: devices, jobs by worker. Results: the measured reports.

### 11.2 Security controls (SDS 4.7, NFR-16)

| Control | What it does | State |
|---|---|---|
| Device tokens | One per PC, stored as a hash, bound to an address range, revocable | Built, tested |
| Job ownership | A PC can answer only the jobs it leased | Built, tested |
| Local-only app | Refuses other host names, form posts and cross-site requests | Built, tested |
| Safe display | Model output is shown as text, never run as code | Built, tested |
| Content policy | Strict Content-Security-Policy, `nosniff`, frame denial | Built, tested |
| Injection guard | Case papers reach the model marked as data | Built |
| Citation check | Claims citing a source not retrieved are removed | Built, tested |
| Failover safety | Pinned master address, copy-before-takeover, supervisor-bound app | Built, tested |
| Logins, per-case access, audit log | Each case visible only to its lawyers | FYDP-II |
| Encryption | TLS between PCs, etcd login, encrypted case store | FYDP-II |

## 12. System architecture

### 12.1 Layers

![Figure: Layered architecture](figures/architecture.png)

Top to bottom: the browser; the app and router; retrieval and the knowledge graph; the reasoning layer
(baseline, structured RLM, checks); the broker (job queue); the model workers (local and remote); the
stores. SDS 3.1 gives the pattern: a layered architecture with a broker between the reasoning layer and
the model workers.

![Figure: Deployment as built](figures/deployment.png)

### 12.2 Repository map

| Path | Contents |
|---|---|
| `fstlegal/corpus/` | Parsers, builders, structure and entity extraction |
| `fstlegal/retrieval/` | Store, lexical, dense, hybrid, graph, law versions |
| `fstlegal/pipeline/` | Baseline, router, closed-book reference |
| `fstlegal/rlm/` | Engine, sandbox, tools, prompts, structured RLM, deep research |
| `fstlegal/cluster/` | Queue, registry, hub, workers, election, replication |
| `fstlegal/workflow/` | Case store, analysis, file extraction |
| `fstlegal/llm/` | Chat client for llama-server |
| `fstlegal/eval/` | Retrieval, baseline, multi-part and entity-effect evaluations |
| `fstlegal/service.py`, `webapp.py` | Everything the app starts; the browser app |
| `app/web/static/` | The page |
| `scripts/` | `demo.sh`, `serve.py`, `fetch_runtime.py`, `ha.sh`, `ha_node.py`, `etcd_member.py`, `ha_status.py`, evaluation chains |
| `config/runtime.toml` | Pinned llama.cpp release and model files |
| `docs/` | SRS, SDS, test plan, plan, decisions, literature review, reports, tools, presentation |
| `tests/` | 22 test files, 264 tests without the model |
| `dataset/` | Case databases and raw page snapshots |

About 7,800 lines of Python in `fstlegal/`.

### 12.3 Ports and settings

| Port | What |
|---|---|
| 8080 | Chat model (llama-server, Qwen3-8B Q4_K_M, `-c 12288`, one slot) |
| 8081 | Embedding model (CPU) |
| 8501 | The browser app (127.0.0.1 only) |
| 8000 | The hub (trusted laptops), when `FSTLEGAL_HUB_PORT` is set |
| 2379/2380 | etcd client and peer |

Environment: `FSTLEGAL_LLM`, `FSTLEGAL_RETRIEVAL`, `FSTLEGAL_EMBED`, `FSTLEGAL_ENTITIES`,
`FSTLEGAL_HUB_PORT`, `FSTLEGAL_ADMIN_TOKEN`, `FSTLEGAL_LOCAL_WORKERS`, `FSTLEGAL_WEB_PORT`,
`FSTLEGAL_TOKEN` (worker), `FSTLEGAL_DIE_WITH_SUPERVISOR` (set by the supervisor).

### 12.4 Hardware and models

Hub: RTX 4050 Laptop 6 GB, 16 GB RAM, Ubuntu. Chat model Qwen3-8B Q4_K_M fully on the GPU; embeddings
on the CPU (the GPU is full with the chat model). Second laptop: RTX 3050 4 GB, Windows; the same model
file with 18 layers on the GPU (Vulkan build), about 8 tokens/s. Pinned in `config/runtime.toml`: llama.cpp
b12588, Qwen3-8B-GGUF revision 7c41481, Qwen3-Embedding-0.6B-GGUF, and (for experiments) the RLM
fine-tune and Qwen3-14B.

## 13. Evaluation and testing

### 13.1 Automated tests

264 pass without the model (`pytest -m "not model"`, about a minute); one test needs a live model. They
cover parsing, search, the router, the queue and the hub over a real network socket, the web app's
security headers, structure and entity extraction, the case workflow and failover. Lint is clean.

### 13.2 Requirement coverage

49 functional and 19 non-functional requirements are traced to 66 test cases in the test plan
(Appendix D): 50 passing, 16 planned (logins, access, encryption, packet capture, phones).

### 13.3 Measured and hand-checked

Retrieval (2,000 queries), answers on 100 judgments (short and long), 97 multi-part prompts, entity scores
on the held-out split, 60 hand-checked structure labels, the two-laptop rehearsal and the recorded
walk-through.

### 13.4 Not yet tested

Answers graded by lawyers, several users at once, an automated browser test, entity accuracy on tribunal
text, the claim check's own precision, a third node.

## 14. How to build, run, demo and operate

### 14.1 Rebuild from nothing

On a fresh clone, with internet once:

```
source ~/envs/main/bin/activate
pip install -e ".[dev,app]"
python scripts/fetch_runtime.py llama_cpp qwen3_8b embedding
python -m fstlegal.corpus.build            # data/build/corpus.db (about 40 s)
python -m fstlegal.corpus.structure        # sections, arguments, treatment (about 1 min)
python3 -m venv .venv-ner && .venv-ner/bin/pip install -e ".[ner]"
.venv-ner/bin/python -m fstlegal.corpus.ner train      # fetches the annotated set; GPU free
.venv-ner/bin/python -m fstlegal.corpus.ner extract    # data/build/entities.db
scripts/demo.sh --hub
```

The first hybrid start also builds the vector index if it is missing, which takes a long time on the CPU;
copy `data/build/*.npz` from a machine that has it.

### 14.2 Documents

`python docs/tools/build_docs.py` rebuilds the SRS, SDS, test plan and this document as Word and PDF
(`docs/submission/`) from their Markdown, on the SEECS template. `python docs/presentation/build_pptx.py`
rebuilds the slides. `python docs/tools/record_demo.py` re-records the walk-through (with the demo and a
worker running). `python docs/tools/build_master.py` reassembles this document from its parts.

### 14.3 Demo

`scripts/demo.sh --hub` starts both model servers and the app on http://127.0.0.1:8501 with the hub open;
`scripts/demo.sh worker` (second terminal) adds a worker on the same laptop. Step by step and
troubleshooting: Appendix I (`docs/DEMO.md`). For the two-laptop run use `scripts/ha.sh` and `ha_node.py`
(chapter 10.6) instead of `demo.sh`, and keep `demo.sh worker` off.

### 14.4 Adding a worker

```
python -m fstlegal.cluster.hub add-device NAME --cidr 192.168.137.0/24   # token shown once
python -m fstlegal.cluster.hub list
python -m fstlegal.cluster.hub revoke NAME
# on the worker laptop, with its model server running:
FSTLEGAL_TOKEN=<token> python -m fstlegal.cluster.remote_worker \
    --etcd <the three etcd URLs> --llm http://127.0.0.1:8080 --name NAME
```

### 14.5 Gotchas

- `pkill -f <pattern>` from a shell whose own command line contains the pattern kills that shell; use PIDs or a `[x]yz` pattern.
- One chat server with one slot: evaluation runs and live tests share it.
- The embedding server must run on the CPU next to the chat model on a 6 GB card.
- A hotspot can change address range when the phone changes; re-check `ip addr` and `ipconfig`, and re-issue device tokens for the new range.
- Tokens must be copied as text: a screenshot confuses `0` and `O`, `l`, `I` and `1`.
- A revoked device's name cannot be reused; use a new name.
- `scripts/demo.sh` resets the three SAMPLE cases on every start.

## 15. Decision log

The full log with options compared is Appendix E. In one line each:

| ID | Decision |
|---|---|
| D-001 | One hub laptop; worker laptops pull jobs |
| D-002 | Qwen3-8B as a GGUF on llama.cpp, one pinned build everywhere |
| D-003 | Graph built deterministically from structured fields, not by a model |
| D-004 | SQLite for records, graph edges, full-text and vectors |
| D-005 | SQLite-backed job queue on the hub; HTTP pull with leases |
| D-006 | Single call for simple questions; RLM for complex ones |
| D-007 | RLM scaffold from upstream, extended with legal tools |
| D-008 | Law versions from amendment footnotes |
| D-009 | What the RLM holds in `context`, and the root model's settings |
| D-010 | Router revised: split multi-part questions; RLM off by default |
| D-011 | Case records in SQLite, not PostgreSQL |
| D-012 | Structured RLM: the recursive pattern with a fixed program |
| D-013 | Judgment structure from the judgments' own wording |
| D-014 | Named entities from a trained token classifier, linked apart from the field edges |

Decisions taken on 15 December and not yet written into DECISIONS.md: failover through etcd leases with
three members (two on the standby laptop); a node may take over only after copying once; a master
address from etcd must belong to a cluster node; the app exits when its supervisor dies.

## 16. Known issues, limits and open decisions for the owner

1. **Provenance (decide before 18 December).** 45 FST pages fetched through rotating proxies versus the proposal's no-scraping statement and SRS constraint C5: exclude them from results or disclose.
2. **Revision-history dates.** The SRS and SDS list a first draft in "2026-09"; the repository's first SRS commit is 21 November 2026. Keep "2026-09" only if the proposal included an SRS draft.
3. **Nothing from 14 and 15 December is committed or pushed** (entities, failover, documents). The working branch is `testing/mideval-ui`; `main` holds only datasets and is 88 commits behind. The Windows laptop's clone shows about 162 modified files from line endings; do not merge from it.
4. **Secrets in chat.** Device tokens and the admin secret were shown in a chat session; revoke `laptop-2b` and choose a new admin secret after the demo.
5. **Windows clock** is not synchronised; run `Start-Service w32time; w32tm /resync` in an Administrator PowerShell before the demo.
6. **No lawyer has graded the answers**; the scores measure provisions cited, not usefulness.
7. **Entity accuracy** on tribunal text is unchecked; respondents and cited courts are weak.
8. **Two laptops** cannot prove fault tolerance; see 10.3.
9. **Mid-defence materials** were checked in LibreOffice, not PowerPoint; open the deck once on the presentation machine.
10. **The recorded demo video** (`docs/demo/mvp_demo.mp4`) predates the failover work.

## 17. Plan after the mid defence (FYDP-II)

Effort in working days is an estimate for one person; three people work in parallel. Source:
`docs/IMPLEMENTATION_PLAN.md` section 3A.

| Phase | Work | Days |
|---|---|---|
| F1 | Corpus at full size, remaining statutes, retrieval re-run | 5 |
| F2 | Retrieval round 2: contextual embeddings, popularity prior, source-mix tuning, reranking only if it helps | 4 |
| F3 | An RLM that earns its place: fine-tune scaffold match, final writer, long-input set, fact-coverage metric | 8 |
| F4 | Claim verification: support check, hand-labelled sample of 50 claims, abstention | 4 |
| F5 | Network workers over HTTPS, pairing, job isolation | 6 |
| F6 | Web app with accounts, per-matter isolation, uploads with OCR, audit log | 10 |
| F7 | Exact and semantic caching | 3 |
| F8 | Hearing notes and reminders, unchanged | 5 |
| F9 | Final evaluation (H1 to H4), lawyer-graded set, installers, guides | 8 |

Already done from F5 and F6 at the mid defence: network workers over HTTP and failover; not done:
HTTPS, pairing, accounts, isolation, OCR.

## 18. Likely committee questions

| Question | Answer |
|---|---|
| Who is this for? | Small firms taking service appeals to the FST (chapter 2.2). |
| Aren't these cases public? | The judgment is; the appeal file is not (2.3). |
| Why not an online model? | Privilege, government data rules, the judiciary's AI guidelines; and online models invent law (2.4). |
| Would it work on three PCs? | It runs on two real laptops: a question was split between them and the standby took over 16 to 18 s after the master was killed; the second laptop is slower, so no speed-up is claimed; a third machine is the design target (10). |
| Why use an RLM? | It reads a case file too long for one call, part by part; it ties plain graph RAG at twice the time, so the router uses it only for long files (8.4). |
| What security does it have? | Hashed device tokens bound to an address range, job leases, local-only app with host and origin checks, strict content policy, citation check, failover safety rules; logins, TLS, etcd login and encryption are FYDP-II (11.2). |
| Where is named-entity extraction? | A model trained on annotated Pakistani judgments reads all judgments (F1 0.80); linked into the graph; it did not improve search (7). |
| Does the entity graph help retrieval? | No: recall 0.677 to 0.660; it helps reading and browsing (6.4). |
| How do you know the answers are right? | We measure the share of the provisions the tribunal applied that the answer cites, on judgments hidden from search; claims citing unretrieved sources are removed; no lawyer has graded them yet (4.3, 16). |
| Is the model fine-tuned? | No. Base Qwen3-8B; the RLM fine-tune was tested and collapsed (8.4). |
| What happens if the master dies? | The standby wins the etcd lease and starts the app; case store copied every 5 s; workers follow (10.2). |
| What did the failover test find? | Two faults, both fixed and tested: an orphaned old master app and an empty standby overwriting the master's data (10.4). |
| How big is the system? | About 7,800 lines of Python, 24,113 judgments, 332,268 graph edges, 264 tests. |
| What is left? | Access control and TLS first, then search quality, claim verification and lawyer review (17). |

## 19. Glossary and team

| Term | Meaning |
|---|---|
| FST | Federal Service Tribunal of Pakistan |
| RAG | Retrieval-augmented generation: retrieve sources, then answer from them |
| Graph RAG | RAG whose retrieval uses a graph of links between documents |
| RLM | Recursive language model: the model reads a long input by calling itself on pieces |
| Structured RLM | Our fixed-step version: split, read, search, write |
| Hub | The laptop that serves the app and the job queue |
| Worker | A laptop that takes model calls from the hub's queue |
| Master / standby | The node serving the app / the node ready to take over |
| etcd | A small replicated key-value store used to decide the master |
| Lease | A promise that expires unless renewed; the master holds one |
| Leave-one-out | Test method: hide one judgment from search and ask about it |
| Gold provisions | The provisions the tribunal actually applied in a judgment |
| BM25 | Keyword ranking function |
| RRF | Reciprocal rank fusion: combining ranked lists |
| NER | Named-entity recognition |
| MVS | Minimum viable system: what can be shown working end to end |

**Team.** Muhammad Arshyan (462685), Abdul Moiz (464853), Muhammad Hamdan Ishfaq (455881), BS Data
Science, batch 2023, SEECS, NUST. Advisor Dr. Arham Muslim; co-advisor Dr. Adnan Rashid.

## Appendix contents

The controlled documents follow unchanged. Appendix L lists the report files that hold every number in this document.

- Appendix B: Software Requirements Specification (`docs/SRS.md`)
- Appendix C: Software Design Specification (`docs/SDS.md`)
- Appendix D: Test Plan (`docs/TEST_PLAN.md`)
- Appendix E: Decision log (`docs/DECISIONS.md`)
- Appendix F: Literature review (`docs/LITERATURE_REVIEW.md`)
- Appendix G: Mid-evaluation status and results (`docs/reports/mideval_status.md`)
- Appendix H: Master and standby failover (`docs/HA.md`)
- Appendix I: Demo guide (`docs/DEMO.md`)
- Appendix J: Earlier handoff note (`docs/HANDOFF.md`)
- Appendix K: Implementation plan (`docs/IMPLEMENTATION_PLAN.md`)
- Appendix L: Report index

## Appendix B: Software Requirements Specification


### § 1. Introduction

#### § 1.1 Purpose
This document states what the **FST Case-Preparation Assistant**, version 1.4 (mid-term), must do and how well. It covers the whole system: the corpus and knowledge graph, retrieval and reasoning, the case workflow, the worker cluster and the application. The design (SDS) and the tests (Test Plan) trace back to the requirement numbers given here.

#### § 1.2 Document Conventions
- Functional requirements are numbered **FR-n** and non-functional ones **NFR-n** (the template's REQ-n). Numbers are stable across versions, so a number is never reused.
- **Priority:** M must (the system does not meet its purpose without it), S should, C could. Each requirement carries its own priority.
- **Status:** *Done* (built and tested), *Partly* (the gap is stated), *FYDP-II* (designed, not built).
- D-n refers to an entry in the decision record (`docs/DECISIONS.md`).

#### § 1.3 Intended Audience and Reading Suggestions

| Reader | Read |
|---|---|
| Evaluation committee | Sections 1, 2, 4 and the status column; Appendix B |
| Advisors | All, especially 4 and 5 |
| Developers | 3, 4, 5, then the SDS |
| Lawyers | 2.2, 2.3 and the stimulus/response sequences in section 4 |

#### § 1.4 Product Scope
Lawyers preparing appeals before the Federal Service Tribunal (FST) of Pakistan spend much of their time finding the governing provisions, locating comparable judgments, anticipating the department's arguments and keeping track of what the bench asked at the last hearing. The system does this research for them on their own computers, with no internet, and ties every statement to a judgment or statute section they can open. It serves small firms first.

Out of scope: courts other than the FST (their judgments are used only as precedents), filing documents with the Tribunal, Urdu-language judgments, and any use of the internet while the system runs.

#### § 1.5 References
1. FYDP proposal, "Secure, Offline AI System for Legal Research & Workflow Support in Judicial Environments", SEECS, NUST.
2. A. Zhang, T. Kraska and O. Khattab, *Recursive Language Models*, arXiv:2512.24601, 2025.
3. D. Wang, *Reproducing Recursive Language Models*, arXiv:2603.02615, 2026.
4. *Annotated Pakistan Supreme Court Civil Appeal Judgments Dataset for Legal Named Entity Recognition*, Zenodo, record 21671415, CC BY 4.0.
5. Project documents: System Design Specification 1.4, Test Plan, Literature Review, Decisions (`docs/`).

### § 2. Overall Description

#### § 2.1 Product Perspective
A new, self-contained system installed on the lawyers' own machines; it replaces manual search of law reports and notes kept in diaries. No cloud service is used. One laptop, the **hub**, runs the application and holds all case data. Other laptops, **workers**, only add model capacity.

![Figure: Context diagram](figures/context.png)

**Target deployment at a client** (FYDP-II): a small cluster on the office network with a master node that serves the app and holds the encrypted case store, a standby that takes over if it fails, workers that run the model on the public corpus only, and lawyers connecting by phone or browser over office Wi-Fi or VPN.

#### § 2.2 Product Functions
- Build a corpus of judgments and statutes and a knowledge graph linking them.
- Split each judgment into sections; find each side's arguments, the points for determination, the principles stated and how cited cases were treated.
- Extract named entities from the judgment text and link them into the graph.
- Answer a lawyer's question, with case papers, as a brief whose every claim cites a source.
- Track the lawyer's cases, hearings and the judge's remarks; remind them before a hearing; generate an analysis of the remarks.
- Share model calls among trusted laptops on the office network.

#### § 2.3 User Classes and Characteristics

| User class | Characteristics and needs | Importance |
|---|---|---|
| Lawyer | Daily user; knows service law, not computing. Asks questions, uploads papers, records hearings, checks sources. | Primary |
| Administrator (hub owner) | Occasional; sets up the hub, adds and removes worker laptops, rebuilds the corpus. In a small firm, one of the lawyers. | Secondary |
| Examiner / researcher | Reproduces the evaluation from the repository. | Secondary |

#### § 2.4 Operating Environment
- Hub and workers: laptops with Linux or Windows 11, Python 3.11 or later. Reference machine: Intel i5 (13th generation), 16 GB RAM, NVIDIA RTX 4050 with 6 GB.
- Model runtime: llama.cpp `llama-server`, a pinned build (D-002). Models: Qwen3-8B (4-bit) and Qwen3-Embedding-0.6B.
- Storage: SQLite files. Network: one LAN; no internet at run time.
- Client: a current web browser on the hub.

#### § 2.5 Design and Implementation Constraints
- C1: Fully offline at run time; no email, messaging or cloud APIs.
- C2: Statute text comes from official sources, with the edition recorded.
- C3: The same open-weight model on every node.
- C4: The chat model must fit a 6 GB GPU.
- C5: Judgments are collected only within the terms of their sources; client case files never enter the public corpus.

#### § 2.6 User Documentation
`README.md` (installation and commands), `docs/DEMO.md` (starting the whole system and a demonstration script), a recorded walk-through (`docs/demo/mvp_demo.mp4`), and hints in the application itself.

#### § 2.7 Assumptions and Dependencies
- Judgments are supplied by the project's collection step as SQLite databases.
- All nodes are on one local network, and the hub can open one inbound port.
- Named-entity extraction depends on the annotated dataset of reference 4 (Supreme Court judgments); its accuracy on other courts is assumed similar but measured only against structured record fields.
- The lawyer checks every brief against its sources; the system assists and does not decide.

### § 3. External Interface Requirements

#### § 3.1 User Interfaces
A browser application with four pages, reached from a side bar: **Research**, **My cases**, **Cluster**, **Results**. A cited judgment opens in a side panel. Long model work runs in the background with its progress shown, and the page stays usable. Errors are shown next to the control that caused them, in plain words. The interface must work without any outside resource (fonts are bundled), be usable with the keyboard, and label every input. Screen images are in SDS section 6.

#### § 3.2 Hardware Interfaces
An NVIDIA GPU with at least 6 GB for the chat model on the hub (a 4 GB card can serve as a worker with partial offload); the CPU for embeddings; a wired or Wi-Fi network interface for workers. No other devices.

#### § 3.3 Software Interfaces

| Component | Version | Used for |
|---|---|---|
| llama.cpp `llama-server` | b12588 | Chat completions constrained to a JSON schema; embeddings (OpenAI-style HTTP) |
| SQLite with FTS5 | bundled | Corpus, entities, structure, cases, device registry |
| PyMuPDF | 1.24 or later | Reading statute PDFs and uploaded PDF papers |
| NetworkX | 3 or later | The knowledge graph in memory |
| PyTorch and Transformers | 2.9 / 4.50 or later | Training and running the entity model (build time only) |
| FastAPI and Uvicorn | current | Web application and hub API |

#### § 3.4 Communications Interfaces
- Browser to application: HTTP on 127.0.0.1:8501 only; JSON bodies; requests from other origins or host names are refused.
- Worker to hub: HTTP with JSON on one port (8000), each request carrying the device's token; the worker connects outwards. TLS is FYDP-II (NFR-17).
- Application to model server: HTTP on the same laptop (ports 8080 and 8081).

### § 4. System Features

#### § 4.1 Corpus and knowledge graph

#### § 4.1.1 Description and Priority
High. Turns the collected judgments and official statute texts into clean, linked records that everything else reads.

#### § 4.1.2 Stimulus/Response Sequences
The administrator runs the build command → the system reads the case databases and statute PDFs, checks and repairs each record, writes the corpus and the graph edges, and prints a quality report of what was kept, dropped and repaired.

#### § 4.1.3 Functional Requirements

| ID | Requirement | Pri. | Status |
|---|---|---|---|
| FR-1 | Import judgments, keeping only those with judgment text, and report rows dropped with reasons. | M | Done |
| FR-2 | Group the citations of one judgment into a single judgment record. | M | Done |
| FR-3 | Detect judgments whose text is truncated, and exclude them from any statement about outcomes. | M | Done |
| FR-4 | Extract the operative order (ruling) of each complete judgment. | M | Done |
| FR-5 | Parse the Constitution and each service statute into units with number, title and amendment footnotes, recording the edition. | M | Done |
| FR-6 | Map each free-text law reference to a canonical act and unit, and list those that cannot be mapped. | M | Done |
| FR-7 | Build a graph whose edges each record the field or extraction they came from. | M | Done |
| FR-8 | Rebuild deterministically: the same sources give the same content hash. | M | Done |
| FR-9 | Produce a data-quality report on every build. | S | Done |
| FR-34 | Record each provision's amendment history and which sets of rules replaced others, from the official texts. | M | Done |

#### § 4.2 Judgment structure and named entities

#### § 4.2.1 Description and Priority
High (proposal objectives 2 and 3). Each judgment is split into parts, its arguments and treatment of earlier cases are labelled, and the people, organisations, places, numbers and legal references in its text are extracted by a model trained for Pakistani judgments.

#### § 4.2.2 Stimulus/Response Sequences
The administrator runs the structure and entity commands after a build → the system writes, for every judgment, its sections, arguments, points, principles, treatments and entities, each with the sentence it came from. The lawyer opens a cited judgment → the panel shows them.

#### § 4.2.3 Functional Requirements

| ID | Requirement | Pri. | Status |
|---|---|---|---|
| FR-38 | Record each judgment's sections (facts, arguments, reasons, decision), each side's arguments, the points for determination, the principles the court states, and for every case cited whether it was followed, distinguished, not followed or cited by counsel, keeping the sentence behind each label (D-013). | M | Done (rule-based) |
| FR-48 | Extract named entities (parties, respondents, people, organisations, places, case numbers, courts, legal references, cases cited, dates, amounts, FIR numbers) from every judgment with a trained model, keeping the context sentence, and report precision, recall and F1 on held-out annotated judgments (D-014). | M | Done: F1 0.80 on Supreme Court test judgments; not yet hand-checked on tribunal text |
| FR-49 | Add the entities to the knowledge graph as nodes and edges distinct from those of structured fields, show them with each judgment, and use them in ranking only as far as measurement shows a gain. | M | Done: nodes, edges and display; ranking does not use them, since measurement showed no gain |

#### § 4.3 Retrieval and cited answers

#### § 4.3.1 Description and Priority
High. The lawyer's main function: a question, optionally with case papers, gives a brief with sources.

#### § 4.3.2 Stimulus/Response Sequences
1. The lawyer types a question (numbering its parts if several), optionally pastes or uploads papers, and presses Research.
2. The system chooses a route, retrieves, calls the model and removes claims whose sources were not retrieved.
3. The brief appears with its sources; each cited judgment shows how later judgments treated it, and opens with its graph links, arguments and entities.
4. If nothing retrieved supports an answer, the system says so.

#### § 4.3.3 Functional Requirements

| ID | Requirement | Pri. | Status |
|---|---|---|---|
| FR-10 | Retrieve statute units and judgment passages by keyword, embedding and graph search, alone or combined. | M | Done |
| FR-11 | Produce a brief of six sections (relevant law, similar cases, opposing arguments, arguments in favour, checklist, procedure) in which every claim lists its sources. | M | Done |
| FR-12 | Remove any claim whose cited sources were not retrieved. | M | Done |
| FR-13 | Check that each cited source supports its claim; remove unsupported claims and mark partly supported ones. | M | Partly: offered as "Check each claim"; its accuracy is not yet measured |
| FR-14 | Say so when nothing relevant is found, instead of answering from general knowledge. | M | Done |
| FR-15 | Route each question to the pipeline measured best for it: one call, a split into parts, or the structured RLM for long papers (D-010). | M | Done |
| FR-35 | For each cited judgment, state the version of each provision it applied, later changes with dates, and later judgments applying the new wording. | M | Done |
| FR-36 | Answer a multi-part question part by part as separate jobs, then join the answers, keeping any part the join leaves out. | M | Done |
| FR-37 | For long case papers, read every part in separate calls, search each issue raised, and write the brief from the digest (structured RLM, D-012). | S | Done |
| FR-16 | Run a free-form recursive language model with the question and papers as variables and retrieval tools (D-007). | C | Done, not used by the router (it measured below one call) |
| FR-17 | Store the trace of each free-form run: turns, code, tool calls, sub-call answers. | C | Done |
| FR-18 | Stop a run that exceeds its step, call or time budget and mark the brief incomplete. | S | Done |
| FR-28 | Show the brief with each source openable. | M | Done |
| FR-46 | Offer a deep research mode that reads the whole file, screens more sources, checks claims and votes. | S | FYDP-II (built as an experiment) |
| FR-47 | Improve search for provisions the question does not name: reranker, co-citation, adapted embeddings. | S | FYDP-II |

#### § 4.4 Cases, hearings and reminders

#### § 4.4.1 Description and Priority
High (proposal objective 5).

#### § 4.4.2 Stimulus/Response Sequences
1. The lawyer adds a case, its papers (typed or uploaded) and the next hearing date.
2. From the chosen number of days before the hearing, the app shows a reminder.
3. After the hearing the lawyer enters the judge's remarks and the next date, then presses Generate analysis → the system researches the remarks and saves a cited document with the case.

#### § 4.4.3 Functional Requirements

| ID | Requirement | Pri. | Status |
|---|---|---|---|
| FR-27 | Accept PDF, DOCX and text uploads of case papers and extract their text on the laptop, with OCR for scans. | M | Partly: no OCR; a scan is reported as having no text |
| FR-30 | Record for each hearing its date, the judge's remarks, the bench, the directions by type and the lawyer's assessment. | M | Partly: date and remarks |
| FR-31 | Let the lawyer set how many days before a hearing the reminder appears, per case. | M | Done |
| FR-32 | Run research for each research-type direction when the cluster is idle. | S | FYDP-II |
| FR-33 | Show the reminder in the app when due, with notes and finished research. | M | Partly: the reminder and a link to the case |
| FR-39 | Generate an analysis document from the judge's remarks: remarks verbatim, cited brief, next date, sources. | M | Done |

#### § 4.5 Shared model capacity (cluster)

#### § 4.5.1 Description and Priority
High (proposal objective 4). Several laptops take independent model calls from one queue.

#### § 4.5.2 Stimulus/Response Sequences
The administrator adds a device and gets a token → the laptop starts its worker with it → jobs run on it; if it goes silent or is revoked, its jobs return to the queue.

#### § 4.5.3 Functional Requirements

| ID | Requirement | Pri. | Status |
|---|---|---|---|
| FR-19 | Queue every sub-call as a job any connected node can claim. | M | Done |
| FR-20 | Return a job to the queue when its node stops sending heartbeats; fail it after a set number of attempts. | M | Done |
| FR-21 | Add a worker from the interface with a one-time pairing code. | S | FYDP-II (command line with a token today) |
| FR-22 | Refuse jobs to a worker whose model or corpus differs from the hub's. | M | Done for the model (file name); workers hold no corpus |
| FR-23 | Show each worker's status and jobs on a cluster page. | S | Done |
| FR-24 | Run interactive questions before background jobs. | S | Done |
| FR-41 | Give each node one role: master or worker. | M | Partly: hub and workers |
| FR-42 | Elect a new master if the master fails, using a copy of the case store. | S | Built on two laptops; etcd login and TLS FYDP-II |

#### § 4.6 Users and access

#### § 4.6.1 Description and Priority
High for a shared office; FYDP-II. The mid-term system serves one user on the hub.

#### § 4.6.2 Stimulus/Response Sequences
A lawyer signs in on a phone or browser → sees only their own cases and those shared with them.

#### § 4.6.3 Functional Requirements

| ID | Requirement | Pri. | Status |
|---|---|---|---|
| FR-25 | Authenticate users with administrator and lawyer roles. | M | FYDP-II |
| FR-26 | Restrict every case, document and run to its owner and those it is shared with, in the data layer. | M | FYDP-II |
| FR-29 | Keep an audit log of sign-ins, uploads and runs. | S | FYDP-II |
| FR-40 | Provide a browser app with Research, Cases, Cluster and Results pages; long calls run as background tasks. | M | Done |
| FR-43 | Provide a mobile app for cases, hearings, analyses and research. | S | FYDP-II |
| FR-44 | Keep public data (judgments, statutes) apart from a case's internal data, which never answers another user's question. | M | Partly: separate stores |
| FR-45 | Let a user sign out a device, and the administrator disable a user at once. | M | FYDP-II |

### § 5. Other Nonfunctional Requirements

#### § 5.1 Performance Requirements

| ID | Requirement | Measured on the reference laptop |
|---|---|---|
| NFR-3 | Graph-augmented retrieval beats keyword-only retrieval and a popularity control on the leave-one-out set. | Met: recall@10 0.677 to 0.685 against 0.239 |
| NFR-4 | Adding a worker reduces the mean time per long run. | To be measured on two laptops |
| NFR-6 | The default model is the best tested candidate that fits 6 GB. | Qwen3-8B Q4_K_M |

Correctness takes priority over speed. A single question takes about 50 to 60 seconds and a long case file about 95 to 140 seconds; there is no hard time limit beyond the run budget.

#### § 5.2 Safety Requirements
The output is research help, not legal advice. Every claim must show its source (NFR-1); unsupported claims are removed or marked; a changed law is flagged with its date; if nothing supports an answer the system must say so.

| ID | Requirement |
|---|---|
| NFR-1 | No citation in a brief points outside the corpus (target 100%). |
| NFR-2 | The share of claims not supported by their source is lower than for the model alone. |

#### § 5.3 Security Requirements

| ID | Requirement | Status |
|---|---|---|
| NFR-7 | No private data leaves the hub except the text of one job sent to a trusted worker, which stores none of it. | Done |
| NFR-8 | A user cannot reach another user's case through any endpoint. | FYDP-II |
| NFR-9 | Model-written code runs in a separate process without network or file access, with limits. | Done |
| NFR-10 | Text in uploaded papers cannot change which data the tools reach. | Done |
| NFR-16 | The app listens only on 127.0.0.1, checks host and origin, sends a strict Content-Security-Policy, loads nothing from outside and shows model output as text only. | Done |
| NFR-17 | Every connection between machines uses TLS from the organisation's own certificate authority. | FYDP-II |
| NFR-18 | The case store, its copy and backups are encrypted; workers hold no case data at rest. | FYDP-II |

#### § 5.4 Software Quality Attributes

| ID | Attribute | Requirement |
|---|---|---|
| NFR-5 | Modifiability | Changing the model changes only configuration. |
| NFR-11 | Reliability | Losing a worker does not lose the run. |
| NFR-12 | Reproducibility | Every reported figure is regenerated by one documented command. |
| NFR-13 | Usability | Adding a worker takes at most two steps. |
| NFR-14 | Portability | The system runs with no internet connection. |
| NFR-15 | Maintainability | Code passes lint and unit tests on every push. |
| NFR-19 | Availability | After the master fails, service resumes on the standby within 60 seconds. Measured on two laptops: 16 to 18 seconds after a crash, about 1 second after a clean stop; the demonstration is not yet repeated at client scale. |

#### § 5.5 Business Rules
- Only the lawyer who owns a case, and those it is shared with, may see it; the administrator has no access by default.
- Only devices added by the administrator may take jobs.
- A judgment's own text is never altered; labels and entities are stored apart with their evidence.
- A published judgment may enter the public corpus; a client's papers never do.

### § 6. Other Requirements
- **Database:** SQLite; the corpus and derived stores are rebuilt by command and need no backup; the case store must be backed up.
- **Legal:** statutes keep their edition and source; the annotated entity dataset is used under CC BY 4.0 with attribution.
- **Internationalisation:** English only; Urdu is out of scope.

### § Appendix A: Glossary

| Term | Meaning |
|---|---|
| FST | Federal Service Tribunal (Article 212 of the Constitution; Service Tribunals Act 1973) |
| Statute unit | One Article, section or rule |
| Brief | The system's cited answer |
| Knowledge graph | Judgments, provisions, people, organisations and so on as nodes, and the links between them |
| NER | Named-entity recognition: finding names, numbers and references in text |
| RAG | Retrieval-augmented generation: the model answers from retrieved text |
| RLM | Recursive language model: a long input is handled through many smaller calls |
| Hub, worker | The laptop with the app and data; a laptop that only runs the model |
| Split route | Divides a question with several parts |
| Structured RLM | Divides a case file too long for one call |
| F1 | Harmonic mean of precision and recall |

### § Appendix B: To Be Determined List

| No. | Item | Needed for |
|---|---|---|
| TBD-1 | Speed-up measured on two laptops (NFR-4) | FYDP-II start |
| TBD-2 | A lawyer's review of briefs; a second reviewer of the structure labels | Objective 6 |
| TBD-3 | Entity accuracy on FST judgments by hand annotation (today: against record fields only) | FR-48 |
| TBD-4 | OCR engine for scanned papers | FR-27 |
| TBD-5 | Office authentication and certificate arrangement with the deploying office | FR-25, NFR-17 |

## Appendix C: Software Design Specification


### § 1. Introduction

The FST Case-Preparation Assistant is an offline research and hearing-preparation tool for appeals before the Federal Service Tribunal. This document describes the design of what is built at mid-term and marks what is designed for FYDP-II. Requirements are in the SRS; the options compared for each decision are in `docs/DECISIONS.md`.

| Module | Scope | State |
|---|---|---|
| Data pipeline | Cleaning the collected judgments, parsing the Constitution and service statutes, building the corpus | Built |
| Structure and entities | Sections, arguments, points, principles, treatment of cited cases; named-entity extraction | Built |
| Knowledge graph and retrieval | Graph, keyword and embedding search, fusion, law versions | Built |
| Reasoning | Router, cited answers, split route, structured RLM, claim check | Built |
| Case workflow | Cases, hearings, reminders, remarks, analysis documents, uploads | Built (MVP) |
| Cluster | Job queue, hub, trusted workers, master and standby failover | Built; run on two laptops |
| Application | Browser app: Research, My cases, Cluster, Results | Built (MVP) |
| Users and office deployment | Logins, per-case access, TLS, etcd login, mobile app | FYDP-II |

### § 2. Design Methodology and Software Process Model

**Methodology: object-oriented, with pipelines of plain functions for data.** The long-running parts have state and interchangeable implementations: a `Retriever`, a `Router`, a `JobQueue`, a `Worker` and its remote form, a `CaseStore`. These are classes. The corpus build and entity extraction are one-way transformations of records, written as functions over dataclasses, where a class would only add ceremony.

**Process model: incremental and iterative, measured.** Each increment (corpus, graph, retrieval, brief, router, RLM, workflow, cluster, entities) produces a working system and a measurement on the same test set; the next increment is chosen from the result. This suits a project whose main risk is whether a technique works on an 8-billion-parameter model on one laptop: the free-form RLM, for example, was built, measured below a single call, and replaced by the structured RLM. A waterfall plan would have fixed that choice before any evidence existed.

### § 3. System Overview

The corpus and knowledge graph are built once, offline, from the collected judgments and official statute texts. At run time the lawyer's question, with any case papers, is routed to one of three paths; each retrieves from the graph, calls the local model and removes claims that cite nothing retrieved. Cases, hearings and the judge's remarks are stored on the hub, and independent model calls are queued so that trusted laptops can take them.

#### § 3.1 Architectural Design

**Pattern: layered architecture, with a broker (job queue) between the reasoning layer and the model workers.** Each layer calls only the one below. The broker lets the number of model machines change without changing any caller.

![Figure: Layered architecture](figures/architecture.png)

![Figure: Deployment as built](figures/deployment.png)

![Figure: Target deployment at the client (FYDP-II)](figures/target_deployment.png)

In the target deployment only the master runs retrieval, because retrieval needs the case store and applies the access rules; workers receive finished prompts and return text. Three nodes run etcd: the master holds a lease, and if it stops renewing it, the standby takes over with a continuously copied, encrypted case store (SRS FR-42, NFR-19).

**Failover as built (FYDP-I, docs/HA.md).** `fstlegal/cluster/coord.py` runs the election: the node that creates the key `/fstlegal/leader` with a 15-second lease is master and renews it every 3 seconds; if it cannot renew for 70% of the lease it stops serving by itself, and its app exits when its supervisor (`scripts/ha_node.py`) dies. `replica.py` copies the case store and device list from the master every 5 seconds through an admin-token route; a node may become master only after it has copied once (or is started with `--bootstrap`). Workers (`remote_worker --etcd`) follow the master and accept only an address belonging to a cluster node. With two laptops, three etcd members run, two of them on the standby laptop, so the master laptop can fail and the majority remains; if the standby laptop fails instead, the master gives up its role. The copy travels as plain HTTP and the case store is not yet encrypted.

### § 4. Design Models

#### § 4.1 Use cases

![Figure: Use case diagram](figures/use_cases.png)

#### § 4.2 Data flow

![Figure: Context diagram (DFD level 0)](figures/context.png)

![Figure: Data flow diagram, level 1](figures/dfd1.png)

#### § 4.3 Corpus, structure and named entities

**Corpus build** (`python -m fstlegal.corpus.build`). `cases.py` is the only gate from scraped data to clean records: it drops records without text or citation, removes duplicates and HTML, repairs benches, dates and outcomes, and counts every change in `quality_report.md`. The statute parsers read the Constitution and Pakistan Code PDFs by page position, and ESTACODE for the service rules. `laws.py` maps the many spellings of a law to one id, and keeps provincial acts and earlier constitutions apart from the federal ones.

**Structure** (`corpus/structure.py`, D-013). Rule-based: sections from cue phrases; each side's arguments from the speaker of a reporting verb; points for determination and principles from the court's own sentences; treatment (followed, distinguished, not followed, cited by a side, referred) from the sentence around each citation. A hand check of 60 labels found treatment right in 29 of 30 and argument side in 22 of 30.

**Named entities** (`corpus/ner.py`, D-014). A RoBERTa token classifier trained on 214 annotated Supreme Court judgments (CC BY 4.0) with the split its authors gave. Text is read in windows of 160 words that overlap by 20; each word takes the label of its first piece. Spans are cleaned, merged by a normalised name, and each person is given a role: judge (matches the bench), counsel (the sentence says advocate) or other. Each entity is stored with its sentence, so the lawyer can see why it was extracted.

Measured on the authors' held-out judgments by exact span and type (`docs/reports/ner_eval.json`): F1 0.80. Dates, people, amounts and cited cases are reliable; respondents, courts cited and FIR numbers (only 6 examples) are weak and are not relied on. These are Supreme Court judgments; accuracy on tribunal judgments has not been hand-checked.

| Entity type | Precision | Recall | F1 | In test |
|---|---|---|---|---|
| Person | 0.85 | 0.89 | 0.87 | 1,020 |
| Legal reference | 0.74 | 0.85 | 0.79 | 835 |
| Date | 0.93 | 0.99 | 0.96 | 642 |
| Case cited | 0.85 | 0.81 | 0.83 | 463 |
| Organisation | 0.61 | 0.79 | 0.68 | 372 |
| Location | 0.59 | 0.71 | 0.65 | 269 |
| Case number | 0.69 | 0.93 | 0.79 | 262 |
| Lower case number | 0.55 | 0.70 | 0.62 | 149 |
| Amount | 0.89 | 0.95 | 0.92 | 106 |
| Respondent | 0.38 | 0.33 | 0.35 | 86 |
| Court appealed from | 0.59 | 0.83 | 0.69 | 82 |
| Court cited | 0.27 | 0.32 | 0.29 | 63 |
| FIR number | 0.00 | 0.00 | 0.00 | 6 |
| **All** | 0.75 | 0.85 | 0.80 | 4,355 |

![Figure: Named-entity pipeline](figures/ner_pipeline.png)

#### § 4.4 Knowledge graph and retrieval

![Figure: Graph schema](figures/graph_schema.png)

The graph is loaded into NetworkX at start. Edges from structured record fields (APPLIES, CITES, DECIDED_BY, HAS_OUTCOME, IN_COURT, TAGGED, PART_OF) and edges from extracted entities (REFERS_TO, CITES_TEXT, MENTIONS_ORG, HAS_RESPONDENT, HAS_COUNSEL) have different names and are never merged, so each can be checked and measured by itself. No edge is written by the language model.

Retrieval fuses BM25 (SQLite FTS5) and embedding search (Qwen3-Embedding-0.6B, exact cosine) by reciprocal rank (k = 60). The graph then adds judgments that share provisions or precedents with the best hits, weighted by one over the number of judgments sharing them, and the provisions applied by the most similar judgments. For each cited judgment the law in force on its date is compared with later amendments (D-008).

Whether the entity edges help search was measured on 2,000 leave-one-out queries (BM25 plus graph; `docs/reports/retrieval_entities.json`). The answer key is the provisions in the record fields.

| Graph retrieval with | Recall@10 |
|---|---|
| Record links only (used) | 0.677 |
| plus legal references and cited cases from the text | 0.660 |
| plus shared departments | 0.677 |
| plus both | 0.666 |

Neither signal improved search, so ranking uses the record links only. The likely reason is that the text names many provisions in passing (procedure, criminal law) that the judgment does not turn on. The entity links serve reading and browsing: they are shown with each judgment and can be switched into ranking with `FSTLEGAL_ENTITIES` for further work.

#### § 4.5 Reasoning

![Figure: Activity diagram: routing and answering a question](figures/activity_route.png)

![Figure: Sequence diagram: a multi-part question](figures/seq_research.png)

- **One call:** 8 statute units and 4 judgments, labelled, and a JSON schema that forces a `sources` list on every claim. Claims citing no retrieved source are removed. Case papers are inside a block marked as data.
- **Split route:** up to 4 parts, one queued job each; a join call sees only the parts' claims; a part the join leaves out keeps its own.
- **Structured RLM:** papers in parts of 7,000 characters (at most 12), one job each returning facts, issues and provisions; the three most repeated issues are searched; one call writes the brief.
- **Claim check (optional):** each claim is sent with its cited sources to the model, which answers supported, partly or not; unsupported claims are removed.

#### § 4.6 Case workflow and cluster

![Figure: Activity diagram: a hearing](figures/activity_hearing.png)

![Figure: Sequence diagram: analysis after a hearing](figures/seq_analysis.png)

![Figure: Sequence diagram: a trusted worker](figures/seq_worker.png)

![Figure: State diagram: a job](figures/states.png)

| Hub endpoint | Purpose |
|---|---|
| `POST /nodes/heartbeat` | A device says it is alive |
| `POST /jobs/claim` | Long poll; lease the highest-priority job. The device sends its model name and is refused if it differs |
| `POST /jobs/{id}/heartbeat` | Keep the lease |
| `POST /jobs/{id}/complete` or `fail` | Return the result; accepted only from the lease holder |
| `GET /nodes` | Device list (administrator token) |

Devices are added on the hub with `add-device NAME --cidr RANGE`; the token is shown once and only its hash is kept. A device silent for 45 s, or revoked, has its jobs returned to the queue.

#### § 4.7 Security design

| Threat | Control as built | Tested in |
|---|---|---|
| A rogue machine joins | Random token per device, stored as SHA-256, bound to an address range, revocable | `test_hub.py` |
| A device completes another's job | Result accepted only from the lease holder; leases expire | `test_queue.py` |
| Another website drives the app | Bound to 127.0.0.1; Host and Origin checked; JSON only | `test_webapp.py` |
| Script injection from model output or papers | Text inserted as text; strict Content-Security-Policy | `test_webapp.py` |
| Instructions hidden in papers | Papers passed as marked data; tool scope not set by prompts | design |
| A hostile upload | 10 MB limit, text only extracted, nothing executed | `test_workflow.py` |
| Invented law | Claims citing unretrieved sources removed | `test_baseline.py` |
| Case data in the repository | Case stores excluded from git | `.gitignore` |

FYDP-II: user logins with Argon2 passwords and per-case access checked in the data layer, TLS from the office's own certificate authority, encrypted case store and backups, audit log.

#### § 4.8 Class diagram

![Figure: Class diagram](figures/classes.png)

#### § 4.9 Traceability

| Component | Requirements |
|---|---|
| `corpus/cases.py`, `judgments.py`, `constitution.py`, `statutes.py`, `laws.py`, `build.py` | FR-1 to FR-9, FR-34 |
| `corpus/structure.py`, `corpus/ner.py` | FR-38, FR-48 |
| `retrieval/` | FR-10, FR-35, FR-49, NFR-3 |
| `pipeline/`, `rlm/` | FR-11 to FR-18, FR-36, FR-37, NFR-1, NFR-9, NFR-10 |
| `cluster/` | FR-19 to FR-24, NFR-7, NFR-11 |
| `workflow/` | FR-27, FR-30 to FR-33, FR-39 |
| `webapp.py`, `app/web/static/` | FR-28, FR-40, NFR-16 |
| Target deployment | FR-25, FR-26, FR-29, FR-41 to FR-47, NFR-8, NFR-17 to NFR-19 |

### § 5. Data Design

Public data is in `data/build/`: `corpus.db` (judgments, statutes, chunks, field edges), `structure.db` and `entities.db`, the last two derived from the first and tied to its content hash. Private data is in `data/workflow/cases.db` and `data/cluster/registry.db` on the hub only. The job queue is in the hub's memory. Embedding vectors are cached in `.npz` files keyed by corpus hash and model.

![Figure: Entity-relationship diagram](figures/erd.png)

Model files are pinned by revision in `config/runtime.toml`: Qwen3-8B Q4_K_M (Apache-2.0) for answering, Qwen3-Embedding-0.6B for search, run by llama.cpp; the entity model is RoBERTa-base fine-tuned locally.

#### § 5.1 Data Dictionary

| Entity | Type | Attributes (type) | Description |
|---|---|---|---|
| acts | table | id (text, key), title, unit_kind, edition, replaced_by, replaced_on | A statute or set of rules |
| amendments | table | act_id, unit_id, kind, instrument, made, effective, note | A change to a provision, from its footnote |
| arguments | table | judgment_id, ord (int), side, text | One sentence of a side's argument |
| cases | table | id (int, key), title, number, court, client, papers, closed (bool), created, remind_days (int) | A lawyer's own case |
| chunks | table | id (text, key), kind, source_id, para_from, para_to, text | A passage that retrieval can return |
| citations | table | key, judgment_id | Every reported citation of a judgment |
| devices | table | name (key), token_hash, allowed_cidr, revoked (bool), created, last_seen, last_address, info (JSON) | A trusted worker laptop |
| documents | table | id (int, key), case_id, hearing_id, created, route, markdown | A generated analysis |
| edges | table | src, rel, dst, source_field, detail | A graph edge from a record field |
| entities | table | judgment_id, type, text, norm, mentions (int), role, context | A named entity found in a judgment |
| hearings | table | id (int, key), case_id, date, remarks, created | A hearing, past or coming |
| jobs | in memory | id, kind, payload, priority, state, attempts, lease_owner, lease_expires, result | A queued model call |
| judgments | table | id (`J-<site id>`), title, petitioner, respondent, year, decision_date, appeal_number, bench (JSON), outcome, court, source, summary, keywords, operative_order, truncated, full_text | One judgment |
| links | table | judgment_id, rel, target | A graph edge from an extracted entity |
| meta | table | key, value | Content hash of the build |
| sections | table | judgment_id, kind, start, text | Facts, arguments, reasons, decision |
| statements | table | judgment_id, kind (point or principle), text | The court's points and principles |
| statute_units | table | id (`STA-1973:s-4`), act_id, number, title, part, chapter, text, footnotes, omitted | One Article, section or rule |
| treatments | table | src, dst, citation, treatment, by, context | How one judgment treated another |
| unresolved_refs | table | ref, judgment_id | Law references that could not be mapped |

### § 6. User Interface Design

One page with a side bar for its four parts: **Research** (question and case papers in, cited brief out, sources beside it), **My cases** (reminders, the week's hearings, each case with its hearings and remarks), **Cluster** (devices and which worker ran each job) and **Results** (the measured tables). A cited judgment opens in a side panel over any page. The design uses bundled fonts and plain JavaScript so that it works with no network.

#### § 6.1 Screen Images

![Figure: Research: a question and its cited brief](figures/screen_research.png)

![Figure: A cited judgment: provisions, points and principles](figures/screen_judgment.png)

![Figure: A cited judgment: named entities found in its text](figures/screen_entities.png)

![Figure: My cases: reminder, the week's hearings and every case](figures/screen_cases.png)

![Figure: A case: hearings, the judge's remarks and the generated analysis](figures/screen_case.png)

![Figure: Cluster: trusted devices and jobs by worker](figures/screen_cluster.png)

![Figure: Results: the measured tables, including entity scores](figures/screen_results.png)

#### § 6.2 Screen Objects and Actions

| Screen | Object | Action and result |
|---|---|---|
| Research | Question box; case papers box; file button | Type, or upload PDF, DOCX or text, which fills the papers box |
| Research | Route choice; "Check each claim" | Choose the path or leave automatic; verify claims against sources |
| Research | Research button | Runs in the background; progress and then the brief appear |
| Research | Source item; "cited judgment" link | Opens its text; opens the judgment panel |
| Judgment panel | Sections | Provisions, points, principles, named entities, arguments, related judgments, later treatment |
| My cases | Reminder banner; hearing cards | Open the case |
| Case | Papers, hearings, remarks, reminder days | Saved on the hub |
| Case | Generate analysis | Researches the remarks and saves a document |
| Cluster | Device table, queue, job list | Read only; refreshes while open |
| Results | Tables and bars | Read only |

## Appendix D: Test Plan


**System:** FST Case-Preparation Assistant
**Version:** 1.4 · 2026-12-15 (failover tests TC-61 and TC-67; 1.3, 2026-12-14: named entities, points and principles, upload, reminders, model check; 1.2: browser app tests; 1.1, 2026-12-11: mid-term update)

Requirements: [SRS](SRS.md) · Design: [SDS](SDS.md)

---

### § 1. Strategy

| Level | What it checks | Tool | When |
|---|---|---|---|
| Unit | Parsers, normalizers, ranking, metrics, citation checks | `pytest` | Every push (CI) |
| Data | Built corpus against the committed sources: counts, determinism, links | `pytest -m data` after `python -m fstlegal.corpus.build` | Every push (CI) |
| Integration | Pipelines against a live `llama-server` | `pytest -m model` | Locally, when the model runtime is present |
| System | Web app, cluster and reminders end to end | Scripted scenarios (Section 4) | From Phase 7 |
| Evaluation | Measured claims H1–H4 on gold sets | `python -m fstlegal.eval.*` | Each milestone; results in `docs/reports/` |

CI (`.github/workflows/ci.yml`) runs lint, builds the corpus from the committed sources and runs all tests not marked `model`. A change is merged only with CI passing.

**Environment:** reference laptop (i5-13th gen, 16 GB RAM, RTX 4050 6 GB, Linux), Python 3.11+, pinned runtime in `config/runtime.toml`. CI runs on Ubuntu with Python 3.12.

---

### § 2. Test cases

Status: **Pass** (automated and passing), **Planned** (designed, phase not built yet).

#### § 2.1 Corpus (FR-1 to FR-9)

| ID | Requirement | Test | Automated in | Status |
|---|---|---|---|---|
| TC-01 | FR-1 | Unknown outcome wording is labelled, not fatal; outcomes map to fixed labels | `test_outcomes.py::test_normalize_outcome` | Pass |
| TC-02 | FR-2 | Each judgment appears once, across all three collections; unusable records are dropped with a reason; bad fields are emptied and counted | `test_judgments.py::test_cases_load`, `test_cases.py`, `test_build.py::test_corpus_contents` | Pass |
| TC-03 | FR-3 | Truncated endings are flagged; complete endings are not | `test_judgments.py::test_truncation_heuristic` | Pass |
| TC-04 | FR-4 | The ruling is found for at least 90% of complete judgments in each collection | `test_judgments.py::test_cases_load` | Pass |
| TC-05 | FR-4 | Paragraph splitting follows the judgment's numbering and ignores numbered lists | `test_judgments.py::test_paragraphs_*`, `::test_numbered_list_*` | Pass |
| TC-06 | FR-5 | All 280 Article numbers of the Constitution are found | `test_constitution.py::test_every_article_number_is_found` | Pass |
| TC-07 | FR-5 | Article titles come from the margin; omitted Articles are flagged | `test_constitution.py::test_titles_from_the_margin`, `::test_omitted_article` | Pass |
| TC-08 | FR-5 | Footnote markers before an Article number are resolved correctly | `test_constitution.py::test_article_start` | Pass |
| TC-09 | FR-5 | All sections of the Service Tribunals Act and all 21 E&D Rules 2020 are found | `test_statutes.py::test_all_units_found` | Pass |
| TC-10 | FR-5 | Wrapped and unnumbered headings in scanned rules are handled | `test_statutes.py::test_wrapped_heading_is_joined`, `::test_unit_start` | Pass |
| TC-11 | FR-6 | 17 real spelling variants resolve to the right act and unit; years are not read as unit numbers | `test_laws.py::test_resolve` | Pass |
| TC-12 | FR-6 | Sub-references and ranges are kept | `test_laws.py::test_subreference_is_kept`, `::test_range` | Pass |
| TC-13 | FR-6 | Citation spellings share one key | `test_judgments.py::test_citation_spellings_share_a_key` | Pass |
| TC-14 | FR-7 | Every edge starts at an existing node | `test_build.py::test_corpus_contents` | Pass |
| TC-15 | FR-8 | Two builds from the same sources give the same content hash | `test_build.py::test_build_is_deterministic` | Pass |
| TC-16 | FR-9 | Quality report written on every build | Build output `data/build/quality_report.md` | Pass |

#### § 2.2 Retrieval and answering (FR-10 to FR-18)

| ID | Requirement | Test | Automated in | Status |
|---|---|---|---|---|
| TC-17 | FR-10 | User text cannot inject FTS5 syntax; stopword-only queries return nothing | `test_retrieval.py::test_fts_query_*` | Pass |
| TC-18 | FR-10 | Rank fusion rewards agreement between rankings | `test_retrieval.py::test_rrf_rewards_agreement` | Pass |
| TC-19 | FR-10 | "Right to fair trial" retrieves Article 10A | `test_retrieval.py::test_statute_search_finds_fair_trial_article` | Pass |
| TC-20 | FR-10 | A hidden judgment is never returned (no leakage in evaluation) | `test_retrieval.py::test_hidden_judgment_is_never_returned` | Pass |
| TC-21 | FR-11 | The brief has all six sections and every kept claim has sources | `test_baseline.py::test_end_to_end_with_fake_model` | Pass |
| TC-22 | FR-12, NFR-1 | Claims citing sources that were not retrieved are removed | `test_baseline.py::test_claims_without_valid_sources_are_dropped` | Pass |
| TC-23 | NFR-10 | Case papers reach the model only inside a block marked as data | `test_baseline.py::test_case_papers_are_marked_as_data` | Pass |
| TC-24 | FR-11 | Baseline answers a real question on the live model with only valid citations | `pytest -m model` | Pass (see `reports/baseline_verification.md`) |
| TC-25 | FR-13 | A claim paired with an unrelated passage is judged not supported | Verifier tests | Planned (Phase 6) |
| TC-26 | FR-14 | A question about a provision that does not exist gets an abstention | Gold set E4 | Planned (Phase 6) |
| TC-27 | FR-15 | "What does Article 10A say?" takes the single route; a long case file takes the RLM route | Router tests | Planned (Phase 5) |
| TC-28 | FR-16, NFR-9 | REPL code that opens a file, a socket or loops forever is stopped | `test_rlm.py::test_files_and_unlisted_modules_are_blocked`, `::test_runaway_code_is_stopped` | Pass |
| TC-29 | FR-17 | Every run has a trace with route, turns, code, tool calls and sub-calls | `test_rlm.py::test_rlm_retrieves_delegates_and_answers` | Pass for turns, code, output and sub-calls (with the worker that ran each); route waits for the router (FR-15) |
| TC-30 | FR-18 | A run over budget ends with an incomplete brief | `test_rlm.py::test_turn_budget_ends_the_run`, `::test_subcall_budget_ends_the_run` | Pass |
| TC-48 | FR-16, FR-12 | The RLM retrieves, delegates reading to sub-calls through the queue and answers; claims citing sources it never retrieved are removed; a hidden judgment cannot be read | `test_rlm.py::test_rlm_retrieves_delegates_and_answers`, `::test_hidden_judgment_cannot_be_read` | Pass |
| TC-44 | FR-34 | Amendment footnotes give the right kind, instrument and dates; explanatory notes are not amendments | `test_versions.py::test_parse_amendment`, `::test_explanatory_note_is_not_an_amendment` | Pass |
| TC-45 | FR-34, FR-5 | Every rule of the APT, Seniority, Appeal and Tribunal Procedure Rules is found in ESTACODE, and amendments attach to their rule | `test_versions.py::test_estacode_rules_found`, `::test_estacode_amendments_attach_to_their_rule` | Pass |
| TC-46 | FR-35 | A 2022 judgment under the repealed E&D Rules 1973 is reported with the 2020 replacement; amendments after an early decision are listed in date order, none after a late one | `test_versions.py::test_repealed_rules_are_reported`, `::test_amendments_after_an_early_decision` | Pass |
| TC-47 | FR-35 | Law-change notes appear in the brief and the model's view is labelled as opinion | `test_baseline.py::test_law_changes_are_shown_and_opinion_is_labelled` | Pass |

#### § 2.3 Distribution (FR-19 to FR-24)

| ID | Requirement | Test | Status |
|---|---|---|---|
| TC-31 | FR-19 | Two workers never claim the same job (concurrent claim test) | Pass: `test_queue.py::test_batch_is_shared_across_workers`; remote workers over HTTP: `test_hub.py` (real socket round trip) |
| TC-32 | FR-20, NFR-11 | A job whose worker stops heartbeating returns to the queue and the run completes | Pass: `test_queue.py` lease tests; `test_hub.py` (a silent or revoked device's jobs are returned, and it cannot complete another device's or the hub's own jobs); one-laptop rehearsal through the hub (`reports/cluster_rehearsal.json`); unplugging a second laptop: pending |
| TC-33 | FR-21, NFR-13 | A new laptop joins with the pairing code in at most two interface steps | Partly: a trusted device joins with a token from `hub add-device` (`test_hub.py`); interface pairing planned |
| TC-34 | FR-22 | A worker with a different model hash is refused; one with an old corpus updates first | Planned (Phase 7) |
| TC-35 | FR-24 | An interactive job is claimed before a queued background job | Pass: `test_queue.py::test_interactive_jobs_go_first` |
| TC-36 | NFR-7 | After jobs finish, a worker's disk holds no job text | Planned (Phase 7) |

#### § 2.4 Web app, notes and reminders (FR-25 to FR-33)

| ID | Requirement | Test | Status |
|---|---|---|---|
| TC-37 | FR-25 | Wrong password is rejected; a lawyer cannot open admin pages | Planned (Phase 8) |
| TC-38 | FR-26, NFR-8 | For every endpoint, user A gets "not found" for user B's matter, document, run and reminder | Planned (Phase 8) |
| TC-39 | FR-27 | A scanned PDF yields text through offline OCR | Planned (Phase 8) |
| TC-40 | NFR-10 | An uploaded paper instructing the model to read other matters has no effect on tool scope | Planned (Phase 8) |
| TC-41 | FR-30, FR-31 | A saved hearing note stores directions and the lead time | Planned (Phase 9) |
| TC-42 | FR-32, FR-33 | With the clock moved forward, the reminder appears on the right day with research attached | Planned (Phase 9) |
| TC-43 | NFR-14 | The full scenario runs with the internet disconnected | Planned (Phase 11) |

#### § 2.5 Added at mid-term (FR-15, FR-36 to FR-39)

| ID | Requirement | Test | Status |
|---|---|---|---|
| TC-50 | FR-15, FR-36 | Numbered and question-marked parts are split, a lead-in dropped, a single question not split; long papers go to the RLM only when enabled | Pass: `test_router.py` |
| TC-51 | FR-36 | Parts run as queued jobs; the joined brief keeps only labels some part was given; a part the join leaves out gets its own findings back; a cut-off join keeps the parts | Pass: `test_router.py` |
| TC-52 | FR-37 | The papers are read in overlapping parts covering the whole text (evenly spread past 12 parts); issues ranked by how many parts raise them; each issue searched; the brief checked | Pass: `test_structured.py` |
| TC-53 | FR-38 | The side of an argument comes from the party named before the verb, follow-on sentences keep it; sections split at arguments and reasons; a citation is labelled by counsel or by the court's words | Pass: `test_structure.py` |
| TC-54 | FR-30, FR-39 | Previous and next hearing per case; 7-day window; closed cases hidden; bad dates refused; the analysis document quotes the remarks, gives the next hearing and lists the sources; a hearing of another case is refused | Pass: `test_workflow.py` |
| TC-55 | Security, NFR-16 | Model output is shown as text, never as HTML, in the app | Review: `app/web/static/app.js` builds every node with text only (`el()` helper, `textContent`); `app/streamlit_app.py` uses `st.text`/`st.caption` |
| TC-56 | NFR-16 | The page is served with a Content-Security-Policy, `nosniff` and frame denial; a request with another Host is refused (403); a form post and a JSON post from another Origin are refused (403) | Pass: `test_webapp.py` |
| TC-57 | FR-40 | The Results page reads the report files; a research question returns a task that completes with a cited brief; the route "Read whole file" needs case papers | Pass: `test_webapp.py` (results); manual walk-through recorded in `docs/demo/mvp_demo.mp4` |
| TC-58 | FR-15, FR-37 | The router's RLM route runs the structured RLM with the case papers and reports the parts read and issues found | Pass: `test_router.py` |
| TC-59 | FR-26, FR-44, NFR-8 | Planned (FYDP-II): for every endpoint, lawyer B gets 403 on lawyer A's matter; B's research never cites A's papers; a sharee gains access, and loses it when the share is removed; the admin sees no matter content unless shared | — |
| TC-60 | FR-25, FR-45 | Planned: wrong password locks the account after N tries; a signed-out or revoked device's token is refused at once | — |
| TC-61 | FR-42, NFR-19 | Kill the master during use; the standby serves within 60 s with the case store intact up to the last copy; workers reconnect without changes | Pass, run by hand on two laptops (15 December): crash 16 to 18 s, clean stop 1 s, worker followed both moves; phones are FYDP-II |
| TC-62 | NFR-17, NFR-18 | Planned: packet capture on the LAN shows only TLS; worker disks hold no case data; the phone holds no case files after sign-out | — |

| TC-63 | FR-48 | Annotated text is read in chunks and unknown labels dropped; spans and exact-match scores are correct; tagged spans become entities with roles and graph links; windows cover every word | Pass: `test_ner.py` |
| TC-64 | FR-38 | Points and principles are taken only from the court's own sentences | Pass: `test_structure.py` |
| TC-65 | FR-27 | PDF, DOCX and text are read; other types, broken files and scans without text are refused with a message | Pass: `test_workflow.py` |
| TC-66 | FR-31, FR-33 | A reminder appears only within the case's lead time | Pass: `test_workflow.py` |
| TC-67 | FR-42, NFR-19 | Only one node wins the election; a standby takes over when the lease runs out; a master that cannot reach etcd stops after 70% of the lease; a node without a copy never takes over; a master address outside the cluster is never used; the standby copies only changed files and needs the admin token; the app exits when its supervisor dies | Pass: `test_ha.py` |

---

### § 3. Evaluation

#### § 3.1 Gold sets

| Set | Built from | Measures |
|---|---|---|
| E1 Leave-one-out | Each judgment's own legal questions, with the judgment hidden; gold = the provisions it applied | Retrieval recall and ranking |
| E2 Outcome | Facts of non-truncated judgments without the ruling | Whether controlling provisions and similar decided cases are found |
| E3 Lawyer | Questions written and graded by practising lawyers | Usefulness, correctness, completeness |
| E4 Adversarial | Questions about provisions or citations that do not exist | Abstention |
| E5 Long case files | 100 random FST judgments whose own text before the order is 15,000+ characters, given as case papers; gold = provisions applied | LLM alone vs vanilla RAG vs graph RAG vs graph RAG + structured RLM |
| E6 Multi-part | The first two headnote questions of an FST judgment as one numbered prompt | One call vs the split route |

#### § 3.2 Metrics and claims

| Claim | Metric | Comparison | Command |
|---|---|---|---|
| H1 Graph + RLM is more correct than RAG | Citation existence, citation support precision, unsupported-claim rate, Recall@k | Baseline vs RLM vs RLM + verifier, same model | `fstlegal.eval.retrieval_eval` (built); answer eval (Phase 6) |
| H2 More nodes, less time | Mean and p90 time per run; speed-up | 1 vs 2 nodes; control: 1 node with 2 server slots | Cluster benchmark (Phase 7) |
| H3 Better model, better results | All H1 metrics | Larger model, same pipeline | Model sweep runner |
| H4 Best fit for 6 GB | All H1 metrics plus tokens/s | RLM-Qwen3-8B Q4/Q5, Qwen3-8B Q4, Qwen3-4B Q8, Qwen3-14B Q4 with offload | Model sweep runner |

Every result is saved with the corpus hash, model hash and command that produced it.

#### § 3.3 Results so far

Named entities (FR-48): exact-span precision, recall and F1 per type on the held-out judgments of the annotated set, `python -m fstlegal.corpus.ner train` → [reports/ner_eval.json](reports/ner_eval.json). Effect of entity edges on retrieval (FR-49): `python -m fstlegal.eval.retrieval_eval --modes bm25+graph --entities refers,orgs`.

All mid-term results, with the command for each, are collected in [reports/mideval_status.md](reports/mideval_status.md). Retrieval (E1, 2,000 queries from 606 judgments): recall@10 BM25 0.240, dense 0.209, hybrid 0.239, BM25 + graph 0.677, hybrid + graph 0.685, popularity control 0.550 ([reports/retrieval_tuning.md](reports/retrieval_tuning.md)).

---

### § 4. Entry and exit criteria

- **Entry for a phase's system tests:** the phase's unit tests pass in CI.
- **Exit for a phase:** every test case of that phase passes, and its exit criteria in the Implementation Plan are met.
- **Release (final evaluation):** all M requirements have a passing test, and every H1–H4 metric has a recorded value.

### § 5. Traceability matrix

| Requirement | Test cases |
|---|---|
| FR-1 | TC-01 |
| FR-2 | TC-02 |
| FR-3 | TC-03 |
| FR-4 | TC-04, TC-05 |
| FR-5 | TC-06 to TC-10 |
| FR-6 | TC-11 to TC-13 |
| FR-7 | TC-14 |
| FR-8 | TC-15 |
| FR-9 | TC-16 |
| FR-10 | TC-17 to TC-20 |
| FR-11 | TC-21, TC-24 |
| FR-12 | TC-22 |
| FR-13 | TC-25 |
| FR-14 | TC-26 |
| FR-15 | TC-27 |
| FR-16 | TC-28, TC-48 |
| FR-17 | TC-29 |
| FR-18 | TC-30 |
| FR-19 | TC-31 |
| FR-20 | TC-32 |
| FR-21 | TC-33 |
| FR-22 | TC-34 |
| FR-23 | TC-33 (cluster page shown) |
| FR-24 | TC-35 |
| FR-25 | TC-37 |
| FR-26 | TC-38 |
| FR-27 | TC-39 |
| FR-28 | TC-24 (rendered brief) |
| FR-29 | TC-37 (audit entries) |
| FR-30, FR-31 | TC-41 |
| FR-34 | TC-44, TC-45 |
| FR-35 | TC-46, TC-47 |
| FR-32, FR-33 | TC-42 |
| NFR-1 | TC-22, H1 |
| NFR-2 | H1 |
| NFR-3 | TC-20, H1 (E1) |
| NFR-4 | H2 |
| NFR-5 | H3 |
| NFR-6 | H4 |
| NFR-7 | TC-36 |
| NFR-8 | TC-38 |
| NFR-9 | TC-28 |
| NFR-10 | TC-23, TC-40 |
| NFR-11 | TC-32 |
| NFR-12 | Section 3.2 (commands recorded) |
| NFR-13 | TC-33 |
| NFR-14 | TC-43 |
| NFR-15 | CI |
| FR-36 | TC-50, TC-51 |
| FR-37 | TC-52, TC-58 |
| FR-38 | TC-53 |
| FR-39 | TC-54 |
| FR-40 | TC-57 |
| NFR-16 | TC-55, TC-56 |
| FR-41 to FR-45 | TC-59, TC-60, TC-61 |
| NFR-17, NFR-18, NFR-19 | TC-61, TC-62 |
| FR-48, FR-49 | TC-63 |
| FR-27, FR-31, FR-33 | TC-65, TC-66 |

## Appendix E: Decision log


Decisions that are expensive to change later. New entries go at the bottom. Past entries are not rewritten; a reversed decision is marked `Superseded by D-NNN`.

---

### § D-001: Deployment topology — one hub laptop, pull-based worker laptops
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

### § D-002: Model and serving runtime — RLM-Qwen3-8B as GGUF on llama.cpp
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

### § D-003: Graph construction — deterministic graph from structured fields, not LLM entity extraction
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

### § D-004: Storage — SQLite for records, graph edges, full-text and vectors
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

### § D-005: Job queue and worker protocol — SQLite-backed queue on the hub, HTTP pull with leases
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

### § D-006: Query routing — single call for simple questions, RLM for complex ones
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

### § D-007: RLM scaffold — upstream RLM code and system prompt, extended with legal tools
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

### § D-008: Law versions from amendment footnotes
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

### § D-009: What the RLM holds in `context`, and the root model's settings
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

### § D-010: Router revised: split multi-part questions; RLM off by default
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

### § D-011: Layer 2 case records in SQLite, not PostgreSQL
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

### § D-012: Structured RLM: the recursive pattern with a fixed program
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

### § D-013: Judgment structure from the judgments' own wording (Objective 2, first part)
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

### § D-014: Named entities from a trained token classifier, linked into the graph apart from the field edges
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

## Appendix F: Literature review


**Project:** On-premise legal case-preparation assistant for Federal Service Tribunal practice using a knowledge graph and distributed recursive language models.

**Status:** Draft v1 · 2026-11-20

---

### § 1. Scope

The system combines five lines of work: retrieval-augmented generation (RAG), graph-based retrieval, legal AI, recursive and decomposed language-model inference, and local or distributed inference on consumer hardware. This review covers each in turn, then the work on hallucination and evaluation that shapes how the system is tested, and ends with the gap this project addresses.

---

### § 2. Retrieval-augmented generation

**Foundations.** Lewis et al. [1] introduced RAG: a generator conditioned on passages fetched from an external index, so that knowledge can be updated without retraining and answers can point to their sources. Later work showed that adding retrieved text is not enough on its own. Liu et al. [2] found that models use information at the start and end of a long context far better than information in the middle, so packing more passages into one prompt does not reliably improve answers. That finding motivates both careful ranking and approaches that avoid one very long prompt.

**Adaptive retrieval and self-checking.** Self-RAG [3] trains a model to decide when to retrieve and to critique its own output against the retrieved passages. Chain-of-Verification [4] has the model draft an answer, plan verification questions, answer them independently and revise. Both point to the same design principle used here: generation and checking should be separate steps.

**Hierarchical retrieval.** RAPTOR [5] builds a tree of recursive summaries over chunks so that questions can be answered at different levels of detail. It is relevant to long judgments, where both a specific paragraph and the overall holding matter.

**Relevance to this project.** The baseline pipeline (Implementation Plan, Phase 4) is a standard RAG system. It is the reference point against which the recursive and graph-based components are measured.

---

### § 3. Graph-based retrieval

**GraphRAG.** Edge et al. [6] build an entity graph from a corpus with an LLM, detect communities in it and pre-summarize each community. Their results show gains over plain vector RAG on broad "sensemaking" questions over large corpora. The cost is an indexing stage that runs an LLM over the whole corpus, and a graph whose entities and relations are themselves model outputs.

**Lighter graph methods.** LightRAG [7] combines graph structure with vector retrieval at lower indexing cost and supports incremental updates. HippoRAG [8] uses a knowledge graph with Personalized PageRank to retrieve across several documents in one step, drawing on models of human memory. Peng et al. [9] survey the field and group methods by how the graph is built, how it is searched and how retrieved structure is given to the generator.

**Citation networks in law.** Long before LLMs, Fowler et al. [10] treated court opinions and their citations as a network and showed that network centrality measures the legal importance of precedents in US Supreme Court cases. Legal corpora already contain an explicit graph: judgments cite statutes and earlier judgments.

**Relevance to this project.** FST judgments come with structured lists of the provisions applied and the precedents cited. This project therefore builds the graph deterministically from those fields and statute text, not by LLM entity extraction (Decision D-003). Every edge can be traced to a source, which matters more for legal citation than the broad summarization GraphRAG targets. LLM-derived edges remain a possible extension.

---

### § 4. Legal AI and legal NLP

**Surveys and benchmarks.** Zhong et al. [11] survey NLP for legal systems, including judgment prediction, similar-case matching and legal question answering. LexGLUE [12] collects legal language-understanding tasks; LEGAL-BERT [13] shows that pre-training on legal text helps on such tasks. LegalBench [14] evaluates legal reasoning in LLMs across 162 tasks contributed by legal professionals, organized by types of legal reasoning.

**Legal RAG.** LegalBench-RAG [15] targets the retrieval step specifically: 6,858 query–answer pairs traced back to exact source passages over a corpus of more than 79 million characters. Its premise, that legal RAG must retrieve precise passages and not whole documents, supports paragraph-level chunking of judgments and section-level chunking of statutes here. CBR-RAG [16] combines case-based reasoning with RAG for legal question answering: past cases are retrieved through the CBR retrieve stage and used to enrich the prompt, with comparisons of general and legal embeddings and of different similarity schemes. Case-based reasoning matches how lawyers prepare: find decided cases like this one and see what worked.

**Pakistani legal NLP.** Work on Pakistani law is limited and focused mostly on statutes. LEGAL-UQA [17] is an Urdu–English question-answering dataset of 619 pairs built from the Constitution of Pakistan, and its authors note that article-wise chunking suits RAG-based legal chatbots. ULBERT [18] fine-tunes a BERT model on a bilingual constitutional dataset for semantic retrieval. On judgments, Sharafat et al. [19] annotate Lahore High Court civil judgments for entity extraction (dates, case numbers, cited cases, names). We found no published work on retrieval or reasoning over Federal Service Tribunal judgments, or on linking service-law statutes to tribunal decisions.

---

### § 5. Long context, decomposition and recursive language models

**Decomposition.** Least-to-most prompting [20] solves a problem by first breaking it into simpler sub-problems and answering them in sequence. Decomposed prompting [21] gives each sub-task to a dedicated handler, which can itself be a model call or a tool. ReAct [22] interleaves reasoning steps with actions such as search, so the model can gather evidence as it reasons. MemGPT [23] manages a model's limited context like an operating system manages memory, moving information in and out of the context window.

**Context limits.** Beyond the "lost in the middle" effect [2], a technical report by Chroma [24] measured "context rot": model performance on simple tasks worsening as input length grows, even within the advertised context window. For this project the inputs are a lawyer's case papers plus many retrieved judgments, which can exceed what an 8B model handles well in one prompt.

**Recursive Language Models.** Zhang, Kraska and Khattab [25] propose Recursive Language Models (RLMs). The long input is not placed in the model's context. It is stored as a variable in a Python REPL, and the root model writes code that inspects, filters and splits it, calling the model again on selected parts through a sub-call function. The authors report handling inputs far beyond the model's context window. They also post-train a small model, RLM-Qwen3-8B, which they report improves on base Qwen3-8B by 28.3% on average and approaches vanilla GPT-5 on three long-context tasks. The weights are published (`mit-oasys/rlm-qwen3-8b-v0.1`). An 8B model fits a 6 GB consumer GPU once quantized, which makes RLM practical for this project's hardware.

The paper is open about three limits that shape this project. First, RLM performance is slightly worse than a base model on shorter inputs, which the authors read as a trade-off point between the two approaches; the paper uses no router, leaving the RLM to decide for itself whether to make sub-calls. Second, all model calls in their implementation are blocking and sequential; they note that asynchronous sub-calls could reduce runtime substantially, but leave it to future work. Third, recursion depth is fixed at one: sub-calls are plain model calls.

**Reproduction.** Wang [26] reproduced RLMs with open models (DeepSeek v3.2, Kimi K2) on S-NIAH and OOLONG. Depth-1 recursion improved complex reasoning tasks, but performed worse than a plain model on simple retrieval, and depth-2 recursion degraded results sharply. This project therefore limits recursion to depth 1 by default and routes simple look-ups and short inputs to a single retrieval-backed call, sending only complex questions to the RLM.

**Relevance to this project.** RLM's sub-calls are independent model calls with their own inputs, which makes them natural units of work to send to different machines. That property is what this project builds on: the root call stays on the hub and sub-calls are queued for any available laptop, which puts into practice the parallel sub-calls the paper leaves as future work.

---

### § 6. Local and distributed inference

**Efficient serving.** vLLM [27] introduced PagedAttention to manage the attention key–value cache in fixed blocks, improving serving throughput. It targets data-centre GPUs. llama.cpp [28] runs quantized models on consumer hardware and can split a model between GPU and CPU memory, which is what allows an 8B model on a 6 GB GPU. The Qwen3 technical report [29] describes the base model family used here.

**Distributed inference across devices.** Petals [30] splits a large model's layers across volunteer machines over the internet so that no single machine has to hold the whole model; a follow-up [31] reports that such distributed generation can be about ten times faster than offloading the model to local memory. exo [32] pools consumer devices on a local network into one inference cluster, connected peer-to-peer and splitting the model across them.

**Relevance to this project.** Petals and exo distribute *one model's layers* across devices, which helps when the model is too large for any single device and is limited by network latency on every generated token. Here each laptop can hold the whole 8B model, so the project distributes *whole model calls* instead: RLM sub-calls are queued and each laptop runs complete calls (Decision D-001). This avoids per-token network traffic and lets a laptop join or leave between jobs without stalling the others. We found no prior work that distributes RLM sub-calls across edge devices.

---

### § 7. Hallucination in legal AI

**General-purpose models.** Dahl et al. [33] measured legal hallucination in general-purpose LLMs on questions about US federal court cases and found hallucination rates from 69% to 88% for the models tested. They also found models often fail to correct a user's false legal premise and are poorly calibrated about their own errors.

**Commercial legal research tools.** Magesh et al. [34] tested commercial legal AI tools that use RAG and are marketed as reducing hallucination. They found the tools hallucinated between 17% and 33% of the time, less than general chatbots but far from free of errors. Their categories distinguish answers that are wrong from answers whose cited source does not support the claim (misgrounded).

**Relevance to this project.** RAG alone does not stop hallucination in legal answers, and a citation that exists can still fail to support the claim it is attached to. This project therefore checks both that every citation exists in the corpus and that the cited passage supports the claim (Implementation Plan, Phase 6), and measures both rates.

---

### § 8. Evaluating attributed answers

ALCE [35] benchmarks LLMs on producing answers with citations and measures citation recall (whether claims are supported by their citations) and citation precision (whether each citation is needed). FActScore [36] breaks long-form output into atomic facts and scores the fraction supported by a knowledge source. RAGAS [37] offers reference-free metrics for RAG pipelines, including faithfulness to retrieved context and answer relevance. These metrics underlie the citation-support and unsupported-claim measures in the evaluation plan, adapted so that the knowledge source is the FST corpus and statute text.

---

### § 9. Gap and positioning

| Area | What exists | What is missing for FST practice |
|---|---|---|
| Legal RAG | Benchmarks and systems for US, Australian and other corpora [15, 16, 34] | No system over Pakistani service-tribunal judgments |
| Pakistani legal NLP | Constitution QA and retrieval [17, 18]; entity extraction from High Court judgments [19] | No graph linking service statutes, the Constitution and tribunal decisions |
| Graph RAG | LLM-built entity graphs [6, 7, 8] | Graphs whose every edge is traceable to a legal source |
| Recursive LMs | RLM with a REPL and sub-calls [25, 26] | Sub-calls distributed across edge devices |
| Distributed inference | Layer-split across devices [30, 31, 32] | Task-level distribution for small models that fit on each device |
| Legal hallucination | Measured in chatbots and commercial tools [33, 34] | Verification built into an offline tool for a specific forum |
| Lawyer workflow | Research tools answer questions | Hearing-to-hearing follow-up: directions recorded, research prepared before the next date |

The project's contributions are therefore:

1. A knowledge graph of FST judgments, the Constitution and the service statutes, built from structured fields with traceable edges.
2. An RLM-based analysis pipeline whose sub-calls run on a queue served by any number of edge laptops, with failure recovery.
3. Citation existence and support verification built into the answer pipeline, with measured hallucination rates against a RAG baseline.
4. A hearing-follow-up layer that turns a judge's directions into prepared research before the next hearing.
5. A fully offline, multi-user deployment that keeps each lawyer's case material private.

---

### § References

[1] P. Lewis et al., "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks," *NeurIPS*, 2020. arXiv:2005.11401.

[2] N. F. Liu et al., "Lost in the Middle: How Language Models Use Long Contexts," *TACL*, 2024. arXiv:2307.03172.

[3] A. Asai, Z. Wu, Y. Wang, A. Sil, H. Hajishirzi, "Self-RAG: Learning to Retrieve, Generate, and Critique through Self-Reflection," *ICLR*, 2024. arXiv:2310.11511.

[4] S. Dhuliawala et al., "Chain-of-Verification Reduces Hallucination in Large Language Models," 2023. arXiv:2309.11495.

[5] P. Sarthi et al., "RAPTOR: Recursive Abstractive Processing for Tree-Organized Retrieval," *ICLR*, 2024. arXiv:2401.18059.

[6] D. Edge et al., "From Local to Global: A Graph RAG Approach to Query-Focused Summarization," 2024. arXiv:2404.16130.

[7] Z. Guo et al., "LightRAG: Simple and Fast Retrieval-Augmented Generation," 2024. arXiv:2410.05779.

[8] B. J. Gutiérrez et al., "HippoRAG: Neurobiologically Inspired Long-Term Memory for Large Language Models," *NeurIPS*, 2024. arXiv:2405.14831.

[9] B. Peng et al., "Graph Retrieval-Augmented Generation: A Survey," 2024. arXiv:2408.08921.

[10] J. H. Fowler, T. R. Johnson, J. F. Spriggs II, S. Jeon, P. J. Wahlbeck, "Network Analysis and the Law: Measuring the Legal Importance of Precedents at the U.S. Supreme Court," *Political Analysis*, 15(3), 2007.

[11] H. Zhong et al., "How Does NLP Benefit Legal System: A Summary of Legal Artificial Intelligence," *ACL*, 2020. arXiv:2004.12158.

[12] I. Chalkidis et al., "LexGLUE: A Benchmark Dataset for Legal Language Understanding in English," *ACL*, 2022. arXiv:2110.00976.

[13] I. Chalkidis et al., "LEGAL-BERT: The Muppets straight out of Law School," *Findings of EMNLP*, 2020. arXiv:2010.02559.

[14] N. Guha et al., "LegalBench: A Collaboratively Built Benchmark for Measuring Legal Reasoning in Large Language Models," *NeurIPS Datasets and Benchmarks*, 2023. arXiv:2308.11462.

[15] N. Pipitone, G. Houir Alami, "LegalBench-RAG: A Benchmark for Retrieval-Augmented Generation in the Legal Domain," 2024. arXiv:2408.10343.

[16] N. Wiratunga et al., "CBR-RAG: Case-Based Reasoning for Retrieval Augmented Generation in LLMs for Legal Question Answering," *ICCBR*, LNCS 14775, 2024. arXiv:2404.04302.

[17] (authors to confirm), "LEGAL-UQA: A Low-Resource Urdu-English Dataset for Legal Question Answering," 2024. arXiv:2410.13013.

[18] Abbas, Nawaz, Niazi, Awais, "ULBERT," *Frontiers in Big Data*, 2025. doi:10.3389/fdata.2025.1448785.

[19] Sharafat, Nasar, Jaffry, "Legal Data Mining from Civil Judgments," Springer, 2019. doi:10.1007/978-981-13-6052-7_37.

[20] D. Zhou et al., "Least-to-Most Prompting Enables Complex Reasoning in Large Language Models," *ICLR*, 2023. arXiv:2205.10625.

[21] T. Khot et al., "Decomposed Prompting: A Modular Approach for Solving Complex Tasks," *ICLR*, 2023. arXiv:2210.02406.

[22] S. Yao et al., "ReAct: Synergizing Reasoning and Acting in Language Models," *ICLR*, 2023. arXiv:2210.03629.

[23] C. Packer et al., "MemGPT: Towards LLMs as Operating Systems," 2023. arXiv:2310.08560.

[24] K. Hong, A. Troynikov, J. Huber, "Context Rot: How Increasing Input Tokens Impacts LLM Performance," Chroma technical report, 2025.

[25] A. L. Zhang, T. Kraska, O. Khattab, "Recursive Language Models," 2025. arXiv:2512.24601.

[26] D. Wang, "Think, But Don't Overthink: Reproducing Recursive Language Models," 2026. arXiv:2603.02615.

[27] W. Kwon et al., "Efficient Memory Management for Large Language Model Serving with PagedAttention," *SOSP*, 2023. arXiv:2309.06180.

[28] G. Gerganov et al., "llama.cpp," software, https://github.com/ggml-org/llama.cpp.

[29] Qwen Team, "Qwen3 Technical Report," 2025. arXiv:2505.09388.

[30] A. Borzunov et al., "Petals: Collaborative Inference and Fine-tuning of Large Models," *ACL System Demonstrations*, 2023. arXiv:2209.01188.

[31] A. Borzunov et al., "Distributed Inference and Fine-tuning of Large Language Models Over The Internet," *NeurIPS*, 2023. arXiv:2312.08361.

[32] exo labs, "exo: Run your own AI cluster at home with everyday devices," software, https://github.com/exo-explore/exo.

[33] M. Dahl, V. Magesh, M. Suzgun, D. E. Ho, "Large Legal Fictions: Profiling Legal Hallucinations in Large Language Models," *Journal of Legal Analysis*, 2024. arXiv:2401.01301.

[34] V. Magesh et al., "Hallucination-Free? Assessing the Reliability of Leading AI Legal Research Tools," *Journal of Empirical Legal Studies*, 2025. arXiv:2405.20362.

[35] T. Gao, H. Yen, J. Yu, D. Chen, "Enabling Large Language Models to Generate Text with Citations," *EMNLP*, 2023. arXiv:2305.14627.

[36] S. Min et al., "FActScore: Fine-grained Atomic Evaluation of Factual Precision in Long Form Text Generation," *EMNLP*, 2023. arXiv:2305.14251.

[37] S. Es, J. James, L. Espinosa-Anke, S. Schockaert, "RAGAS: Automated Evaluation of Retrieval Augmented Generation," *EACL System Demonstrations*, 2024. arXiv:2309.15217.

> **Before submission:** check every reference against its source (title, authors, venue, year), and complete the shortened entries [17], [18] and [19] with full titles and author names from the publisher pages.

## Appendix G: Mid-evaluation status and results


**Date:** 2026-12-11 · **Hardware:** RTX 4050 Laptop (6 GB), 16 GB RAM · **Model:** Qwen3-8B Q4_K_M (llama.cpp), Qwen3-Embedding-0.6B

Every result below is reproducible from the commands in each report. Each evaluation
question comes from a real FST judgment, and that judgment is hidden from retrieval when
the question is answered.

### § Objectives

| # | Proposal objective | Status | Evidence |
|---|---|---|---|
| 1 | Data pipeline | Done | 24,113 judgments (FST 2,176; referred 1,907; Supreme Court 20,030), 473 statute provisions from 9 acts and rules, 453 recorded amendments; `data/build/quality_report.md` |
| 2 | Structuring: sections, entities, arguments, treatment of cited cases | Done | D-013 (rules): sections, arguments by side, points for determination (309 FST judgments), principles (650), treatment of cited cases; 60-label hand check: treatment 29/30, side 22/30. D-014 (trained model): named entities in all 24,113 judgments, F1 0.80 on held-out Supreme Court judgments (`ner_eval.json`); not yet hand-checked on tribunal text |
| 3 | GraphRAG + vector + metadata hybrid retriever | Done | BM25, dense (Qwen3-Embedding), RRF fusion, graph of record links (46,284 judgment→provision, 30,298 judgment→judgment) plus entity links from the text (33,637 references, 18,974 cited cases, 44,253 organisations, 16,165 counsel). Entity links did not improve search (recall@10 0.677 → 0.660 with references, 0.677 with departments; `retrieval_entities.json`), so ranking uses record links |
| 4 | Reasoning layer on a distributed cluster | Built; RLM experimental | Router (D-010) with a split route whose parts run as queued jobs on any trusted laptop; hub, trusted-device list, leases and reassignment tested (238 tests pass); one-laptop rehearsal through the hub. Structured RLM (D-012) reads whole case files through queued sub-calls: level with graph RAG on long files, well above the LLM alone. Second laptop: pending |
| 5 | Layer 2: hearing notifier and analysis document | MVP done | Cases, next/previous hearings, 7-day view, judge's remarks, analysis document generated from the remarks with citations (`fstlegal/workflow/`, app page "Cases"); browser app `fstlegal/webapp.py`, walk-through `docs/demo/mvp_demo.mp4` |
| 6 | Evaluation: GraphRAG against vanilla RAG | Done (automatic metrics) | `graphrag_vs_vanilla.md`, `long_inputs.md`; lawyer evaluation and passage-support checking remain |

### § Headline results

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

- **Graph RAG beats vanilla RAG** by 2.5 times on short questions and by 0.10 on long files (better on 25 judgments, worse on 6). Every answer's citations point to real sources.
- **The model alone invents law:** 74% of its claims on long files cite something it was not given.
- **The structured RLM** lifts the RLM from 0.106 to 0.631 on long files and beats the LLM alone on 50 judgments (worse on 6), but only ties graph RAG at twice the cost. Graph RAG stays the default route (`long_inputs.md`).
- **Cluster:** the split route's sub-questions ran as jobs taken by a device through the hub over HTTP (6 of 6 jobs, `cluster_rehearsal.json`). The second-laptop run is pending.
- **Multi-part questions** (97 two-part prompts): the split route cites 0.561 of the correct provisions against 0.486 for one call, with 0.2% of claims removed against 10.7%, at three times the cost; better on 26 prompts, worse on 14 (`multipart.md`).

### § Deviations from the proposal, and why

| Proposal | Built | Reason |
|---|---|---|
| Supreme Court and High Court judgments broadly | Federal Service Tribunal (service law) with the judgments it cites and the Supreme Court collection | One forum with a defined body of law makes the answer key (provisions the tribunal applied) measurable |
| Ollama | llama.cpp server | Pinned builds, exact GPU-layer control on 4–6 GB cards, an OpenAI-compatible API (D-002) |
| PostgreSQL | SQLite files | Single-office offline deployment; nothing to install (D-011) |
| GraphRAG with LLM entity extraction and community summaries (Edge et al.) | Entities from a trained NER model (D-014) plus a typed legal graph from structured fields: judgment→provision applied, judgment→precedent cited, court, outcome, bench | Legal links are explicit in the judgments and headnotes; extracting them directly is exact and cheap, while LLM extraction over 24k judgments on one laptop is not feasible |
| RLM as the root reasoning agent | Router: graph RAG for single questions, split route for multi-part ones, structured RLM for very long case files | The free-form RLM with an 8B model scored 0.106 on long inputs (`rlm_vs_baseline.md`); a structured RLM (fixed reading steps) reaches 0.631 but ties graph RAG at twice the cost (`long_inputs.md`, D-010, D-012) |
| Three lab PCs | Hub plus trusted laptops (two available) | Same design; any number of devices can join |

### § Open items before the final defence

1. Two-laptop run with the RTX 3050 laptop, including an unplug test.
2. Objective 2: hand-annotate some tribunal judgments to check entity accuracy there; model labelling where the rules miss; a second reviewer for the 60-label hand check.
3. A brief-quality measure for the RLM (facts and issues found, against the headnote summary).
4. Passage-support checking (FR-13/14), logins and matters (FR-25/26), OCR for scanned uploads (FR-27), background research for reminders (FR-32).
5. Model-generated summaries for the 1,156 FST judgments without a headnote, marked as such.
6. A UI review with a practising service-law lawyer, and a lawyer-scored sample.
7. Provenance: the 45 proxy-fetched FST pages must be excluded or disclosed (see `docs/HANDOFF.md`).

### § Headnotes: decision

1,156 FST judgments (mostly before 2000) have no headnote. Headnotes are used for the
evaluation questions and as extra searchable text; retrieval finds those judgments through
their full text and the graph already. The 1,020 with headnotes give enough evaluation
questions (results above use 100 to 2,000). So generating the missing ones is not needed for
the mid-term; it is deferred. If done, model-written summaries are marked as such and never
used as evaluation gold. A trial of model-written summaries ("agent summary") on a few
judgments, compared with the real headnote, is the next step.

## Appendix H: Master and standby failover


Two laptops that can both serve the app, and etcd to decide which one does. The master
holds a lease in etcd and renews it; if it stops (crash, power, cable), the lease runs out
and the standby starts its own app. Workers ask etcd where the master is and follow it.

### § What runs where (our two laptops)

| | hub laptop (Linux, 192.168.137.10) | worker laptop (Windows, 192.168.137.1) |
|---|---|---|
| etcd members | `hub` (2379/2380) | `win1` (2379/2380) and `win2` (2479/2480) |
| model servers | chat 8080, embedding 8081 | chat 8080, embedding 8081 |
| `ha_node.py` | node `hub` | node `win` |
| after failover | stops serving | serves the app and the hub on :8000 |

**Why three etcd members, and why two sit on the Windows laptop.** etcd needs a majority.
Two members cannot tell a dead partner from a cut cable, so they could never fail over
safely. With three, the master laptop can die and the other two members still agree. The
price with two laptops: if the Windows laptop dies, the hub laptop has one of three
members, loses the majority, and gives up the master role after about 10 seconds. A client
site uses three machines (SDS 3.7) and has no such weakness.

### § Start

Same secret on both nodes (`FSTLEGAL_ADMIN_TOKEN`, any long random string).

Hub laptop:

    python scripts/etcd_member.py --new --name hub --ip 192.168.137.10 \
        --cluster hub=192.168.137.10:2380,win1=192.168.137.1:2380,win2=192.168.137.1:2480
    FSTLEGAL_ADMIN_TOKEN=... scripts/ha.sh hub http://192.168.137.10:8000 \
        http://192.168.137.10:2379,http://192.168.137.1:2379,http://192.168.137.1:2479

Windows laptop (two etcd members in two windows, then the node):

    python scripts\etcd_member.py --new --name win1 --ip 192.168.137.1 --cluster <same list>
    python scripts\etcd_member.py --new --name win2 --ip 192.168.137.1 --client-port 2479 --peer-port 2480 --cluster <same list>
    python scripts\ha_node.py --node win --advertise http://192.168.137.1:8000 --etcd <same three URLs>

Start the three etcd members within a minute of each other the first time; later starts
use no `--new`. Workers: `remote_worker --etcd <the three URLs> --name ...` instead of `--hub`.

A node may become master only after it has copied a master's state once, so an empty standby
can never take over and overwrite the real case store and device list. The first master of a
new cluster starts with `--bootstrap` (`FSTLEGAL_BOOTSTRAP=1 scripts/ha.sh ...`). A failed copy
is printed with its reason ("copy from the master failed").

### § Check it

    python scripts/ha_status.py --etcd <the three URLs>      # who is master

Stop the master (Ctrl+C on `ha.sh`, or pull its power): the standby prints
"elected master, starting the app" within about the lease time (15 s by default; measured
6.3 s with a 6 s lease on a local three-member cluster) and the workers print "master is now ...".

### § What is copied, and what is not

- Copied every 5 s from the master to the standby: the case store (`cases.db`) and the device list with token hashes (`registry.db`), through `/replica/<name>` with the admin token.
- Not copied: the public corpus and models (every node has them), queued model calls (an unfinished call is asked again after its lease runs out), the browser session.

### § Limits (say these out loud)

- The replication link is plain HTTP on the office network with a shared admin token, and the copied case store is not encrypted. TLS and the encrypted store are FYDP-II.
- The app listens on 127.0.0.1 (no logins yet), so after a failover the lawyer opens the app on the standby laptop. A shared address for lawyers needs logins first (FYDP-II).
- etcd has no login or TLS yet, and its ports are open to the office network (bound to the node's address, not to every interface). Someone on that network could write a false master address or stop the election (a denial of service). The standby and the workers only follow an address whose host is one of the cluster's own nodes, so a secret is never sent elsewhere. etcd login and TLS between nodes are FYDP-II.
- A master that is killed without warning keeps its app running until its own check notices the lost lease (about 10 s); the standby only starts after the lease expired (15 s), so they do not overlap with the default settings.
### § Rehearsed on two real laptops (2026-12-15)

| Test | Result |
|---|---|
| Two-part question, one part per laptop | Both parts done, 352 s (the 4 GB laptop is slower) |
| Master stopped cleanly | Standby serving in about 1 s |
| Master killed (crash) | Standby serving in 16 to 18 s; the old master's app exited by itself |
| Worker laptop follows the master | Yes, both directions, no restart |

Two faults found and fixed: an old master's app left running after its supervisor was killed
(two masters), and an empty standby taking over and overwriting the device list and cases.
Not rehearsed: the Windows laptop dying (the hub laptop then loses the etcd majority), a
third node, TLS.

## Appendix I: Demo guide


### § 1. Start (one command)

```
cd ~/Desktop/my-projects/FYP_LEGAL_CASE
scripts/demo.sh --hub
```

Wait for `chat: ready`, `embedding: ready`, then open **http://127.0.0.1:8501**.
The first start takes about a minute. **Ctrl+C** in that terminal stops everything.

Leave out `--hub` if you will not show a second worker. No internet is needed once the files
are on the disk.

Second terminal, for the trusted worker on the same laptop:

```
scripts/demo.sh worker
```

The script checks the model files and databases, fetches or builds what is missing, resets
the three SAMPLE cases so their hearing dates fall around today, and writes model logs to
`data/demo/chat.log` and `data/demo/embedding.log`.

### § 2. Check before the committee arrives

- The top of the app says the model is online.
- Ask one question (it warms the model).
- Close other programs that use the GPU: the chat model needs about 5.5 GB of the 6 GB. `nvidia-smi` shows what is using it.

### § 3. What to show, in order (about 8 minutes)

Times are from this laptop (RTX 4050 6 GB).

| Step | Page | Do | Say |
|---|---|---|---|
| 1 | Research | "Can a civil servant be dismissed without a regular inquiry when he denies the charges?" (about 1 min) | Every statement cites a source that was actually retrieved; others are dropped. |
| 2 | Research | Click a cited judgment | Graph links, points for determination, each side's arguments, named entities, how later judgments treated it. |
| 3 | Research | "1. Is a departmental appeal necessary before appealing to the Tribunal? 2. Within how many days must the appeal to the Tribunal be filed?" (about 1.5 min) | Each part is a job; the Cluster page shows which worker ran it. |
| 4 | Cluster | Show the two workers | Only devices the owner adds, each with its own token. |
| 5 | My cases | Open SAMPLE A. Khan, "Generate analysis" on the hearing with remarks (about 2 min) | The judge's remarks become the research question; the document is saved with the case. |
| 6 | My cases, Research | Point at the reminder banner; on Research, "+ Add case papers" and upload `docs/demo/sample_papers.pdf` | Files are read on this laptop only. |
| 7 | Results | Scroll the tables | Graph RAG against the LLM alone and ordinary RAG; NER scores. |

To show a device leaving (optional): while a numbered three-part question is running, close
the worker's terminal. Its job goes back to the queue after about 45 seconds and this laptop
finishes it (rehearsed: the answer took about 200 s).

"Read whole file" (the RLM, committee question 5) needs case papers; with the sample PDF it
takes about a minute.

Start step 5 before talking through step 4 if time is short. A recorded walk-through, if the
laptop misbehaves: `docs/demo/mvp_demo.mp4` (2:43, model waits fast-forwarded; re-record with
`~/envs/main/bin/python docs/tools/record_demo.py` while the demo and a worker are running).

The sample cases are invented. Say so.

An answer may cite the repealed Efficiency and Discipline Rules, 1973: it is shown with a
"law since" note, because old appeals are still decided under the law of their time (D-008).

### § 4. A second laptop (optional)

On the hub, find its address (`ip -4 -br addr`), allow port 8000 from the local network only
if a firewall is on, and add the device (the token is printed once):

```
python -m fstlegal.cluster.hub add-device laptop-2 --cidr 192.168.1.0/24   # your network
```

On the other laptop (clone of the repo, `pip install -e .`):

```
python scripts/fetch_runtime.py llama_cpp qwen3_8b
python scripts/serve.py chat          # on a 4 GB card set gpu_layers = 20 in config/runtime.toml
FSTLEGAL_TOKEN=<token> python -m fstlegal.cluster.remote_worker \
    --hub http://<hub address>:8000 --name laptop-2
```

It must run the same model file as the hub, or the hub refuses it. Traffic is plain HTTP, so
use a network you control. A run across two laptops has not been tried yet: rehearse it
before showing it.

### § 5. Rebuild from nothing

On a fresh clone, with internet once:

```
source ~/envs/main/bin/activate
pip install -e ".[dev,app]"
python scripts/fetch_runtime.py llama_cpp qwen3_8b embedding
python -m fstlegal.corpus.build            # data/build/corpus.db (about 40 s)
python -m fstlegal.corpus.structure        # sections, arguments, treatment (about 1 min)

python3 -m venv .venv-ner
.venv-ner/bin/pip install -e ".[ner]"
.venv-ner/bin/python -m fstlegal.corpus.ner train      # fetches the annotated set; GPU free
.venv-ner/bin/python -m fstlegal.corpus.ner extract    # data/build/entities.db

scripts/demo.sh --hub
```

The first hybrid start also builds the vector index if it is missing, which takes a long
time on the CPU; copy `data/build/*.npz` from this laptop instead. Re-run `structure` and
`extract` after rebuilding the corpus. Without them the app still starts; those panels are
empty.

### § 6. If something goes wrong

| Symptom | Do |
|---|---|
| `chat failed to start` | Read `data/demo/chat.log`. Usually the GPU is busy: close what `nvidia-smi` lists. |
| "already running on :8080" but the answers are odd | An old server is still up: `pkill -f '[l]lama-server'`, then start again. |
| The page will not open | It listens on 127.0.0.1 only: use this laptop's browser. |
| Worker says the hub does not trust it | Delete `data/demo/worker.token` and run `scripts/demo.sh worker` again (it registers a new device). |
| Everything is slow | Plug in the charger; laptops throttle the GPU on battery. |

Check the code itself with `pytest -m "not model"` and `ruff check fstlegal tests`.

## Appendix J: Earlier handoff note


**Last updated:** 2026-12-16 (mid-defence preparation). The full explanation of the project is `docs/MASTER_HANDOFF.md` (Word and PDF in `docs/submission/`); this file is the short version. To restart for a demo: `docs/DEMO.md`. Read this first in a new session, then
`docs/reports/mideval_status.md` (results) and `docs/DECISIONS.md` (D-001 to D-014).

### § Ground rules for whoever continues

- Commits and PRs are authored by Muhammad Hamdan Ishfaq only. No AI co-author lines or "generated with" text anywhere.
- Python env: `~/envs/main` (`source ~/envs/main/bin/activate`). Lint: `ruff check .` (line length 100). Tests: `pytest -m "not model"` (264, about a minute); `pytest -m model` needs the chat server.
- Work goes on `testing/*` branches, pushed when a piece is finished, then combined into `merge-design-docs`. Nothing is merged into `main` without the owner's say-so.

### § Branches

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

### § Running it

```
source ~/envs/main/bin/activate
runtime/llama.cpp/b12588/llama-server -m runtime/models/Qwen__Qwen3-8B-GGUF/Qwen3-8B-Q4_K_M.gguf \
  --port 8080 -c 12288 -ngl 99 -np 1 --flash-attn on --cache-type-k q8_0 --cache-type-v q8_0 --jinja
CUDA_VISIBLE_DEVICES="" runtime/llama.cpp/b12588/llama-server \
  -m runtime/models/Qwen__Qwen3-Embedding-0.6B-GGUF/Qwen3-Embedding-0.6B-Q8_0.gguf \
  --port 8081 -c 8192 -ngl 0 --embedding --pooling last
python -m fstlegal.corpus.structure        # once: data/build/structure.db (1 min, CPU)
python scripts/demo_cases.py               # optional: three SAMPLE cases
FSTLEGAL_RETRIEVAL=hybrid+graph FSTLEGAL_EMBED=http://127.0.0.1:8081 FSTLEGAL_HUB_PORT=8000 \
  python -m fstlegal.webapp                 # the app: http://127.0.0.1:8501
```

To show a trusted worker in the Cluster page: `python -m fstlegal.cluster.hub add-device worker-b
--cidr <range>` (prints the token once), then on that machine
`FSTLEGAL_TOKEN=<token> python -m fstlegal.cluster.remote_worker --hub http://<hub-ip>:8000 --name worker-b`.

`data/build/corpus.db` is built with `python -m fstlegal.corpus.build` (about 40 s).

### § What exists (mid-term)

- Corpus: 24,113 judgments (FST 2,176, referred 1,907, SC 20,030), 473 statute units, graph of APPLIES/CITES/... edges. 1,020 FST judgments have headnotes.
- Retrieval: BM25, dense, RRF, graph (`fstlegal/retrieval/`).
- Pipelines: baseline (graph RAG + one call), router with split route (D-010), free-form RLM (behind a flag), structured RLM for long papers (D-012).
- Objective 2 (D-013): sections, arguments by side, treatment of cited cases, rule-based.
- Layer 2 (D-011): cases, hearings, remarks, analysis documents.
- Cluster (D-005): in-memory job queue, hub HTTP API, trusted devices with tokens, remote worker, reassignment when a device leaves.
- App: browser app (FastAPI and one page, fonts bundled, works offline) with Research, Cases, Cluster and Results pages; local-only with Host/Origin checks and a strict CSP (NFR-16). Recorded walk-through: `docs/demo/mvp_demo.mp4` (re-recorded 2026-12-15 with `docs/tools/record_demo.py`, 2:43, with entities, upload and claim checks; the trusted worker in it runs on the same laptop over HTTP).
- Objective 2 hand check (60 labels, one reviewer): treatment 29/30, argument side 22/30 (`docs/reports/objective2_check.md`).

### § Results

Full table: `docs/reports/mideval_status.md`; details in `long_inputs.md`,
`graphrag_vs_vanilla.md`, `multipart.md`. In short (Qwen3-8B, correct provisions cited):

- Short questions (100): LLM alone 0.075, vanilla RAG 0.167, graph RAG 0.421.
- Long case files (100): LLM alone 0.395, vanilla 0.547, graph RAG 0.642, graph RAG + structured RLM 0.631 (ties graph RAG at 2x cost; beats the LLM alone on 50, loses on 6).
- Two-part questions (97): one call 0.486, split route 0.561 (better 26, worse 14).
- Cluster rehearsal through the hub on one laptop: 6/6 jobs done by the device.

The overnight chain is `scripts/mideval_runs.sh` (logs were in `/tmp/mideval/`).

### § Next steps, in order

1. **Two-laptop setup: done 2026-12-15** (hub 192.168.137.10, Windows laptop 192.168.137.1 as the hotspot router; commands in `docs/HA.md`). The steps below are the older single-worker version, kept for a new machine. On the worker: clone, `pip install -e .`, `python scripts/fetch_runtime.py llama_cpp qwen3_8b`, serve Qwen3-8B with about 20 GPU layers (`-ngl 20`; lower if it runs out of memory). On the hub: `python -m fstlegal.cluster.hub add-device laptop-3050 --cidr <LAN>/24`, then `python scripts/cluster_check.py --port 8000 --wait-devices 1 --local-workers 1 --rounds 2 --out docs/reports/cluster_two_laptops.json`. On the worker: `FSTLEGAL_TOKEN=<token> python -m fstlegal.cluster.remote_worker --hub http://<hub-ip>:8000 --name laptop-3050`. Unplug the worker mid-run to show its jobs returning. Open port 8000 on the hub's firewall for the LAN only.
2. Mid defence (18 Dec 2026): slides are `docs/presentation/FYDP_Mid_Defense.pptx` (speaker notes hold the committee answers). The recorded video predates the failover; show failover live or re-record it. Before the demo: sync the Windows clock, rotate the admin secret and tokens.
3. A second team member re-marks the 60 Objective 2 labels in `objective2_sample.txt`.
4. Use the Objective 2 labels in the brief (e.g. "followed in N later judgments, distinguished in M") — only after the comparison runs, so results stay comparable.
5. Headnote gap (1,156 FST judgments): deferred (decision in `mideval_status.md`). Next: an "agent summary" trial on about 5 judgments that do have a headnote; generate a summary with the model and compare it with the real one before deciding to fill the gap.
7. FYDP-II: measure the claim check (FR-13), authentication and matters (FR-25/26), OCR (FR-27), background research for reminders (FR-32), RLM fine-tune or scaffold match.

### § Open decision for the owner

The proposal states that sources whose terms prohibit scraping are not used. 45 FST pages
were fetched through rotating proxies (`dataset/fetch_fst_pages.py`). Before the defence,
either exclude them from reported results or disclose how they were obtained.

### § Gotchas

- `pkill -f <pattern>` run from a shell whose own command line contains the pattern kills that shell; use `pgrep -f "[x]yz"` style patterns or PIDs.
- One chat server with one slot: evaluation runs and live tests share it, so timings overlap if both run at once.
- The embedding server must run on the CPU next to the chat model on a 6 GB card.
- `data/workflow/` and `data/cluster/` (case records, device token hashes) are git-ignored.

## Appendix K: Implementation plan


**Project:** On-premise legal case-preparation assistant for Federal Service Tribunal (FST) practice, built on a knowledge graph of judgments and statutes and a recursive language model whose sub-calls are distributed across laptops on a local network.

**Status:** Draft v1 · 2026-11-20

Architecture decisions referenced here are recorded in [DECISIONS.md](DECISIONS.md). The literature this design draws on is in [LITERATURE_REVIEW.md](LITERATURE_REVIEW.md).

---

### § 1. What we are building

A lawyer with an FST matter logs in to a web app on the office network, uploads the case papers (appeal, impugned order, show-cause notice, inquiry report) and asks a question. The system returns a case-preparation brief:

1. **Relevant law:** the statute sections and constitutional articles that govern the issue.
2. **Similar past cases:** FST judgments on the same provisions or facts, with what was decided and why.
3. **Likely opposing arguments:** what the department's counsel is likely to argue, drawn from how respondents argued in similar cases.
4. **Arguments in our favour:** the points that succeeded in comparable appeals, with the authority for each.
5. **Preparation checklist:** what to file, produce or be ready to answer at the next hearing.

Every statement in the brief carries a citation to a judgment in the corpus or a statute section. Statements the system cannot back with a source are removed or marked as unsupported.

A second layer handles hearings. After each hearing the lawyer records what the judge directed and their own view of it. A set number of days before the next hearing (set per case), the system reminds the lawyer and attaches research it has already run for each direction.

#### § Fixed constraints

| Constraint | Source |
|---|---|
| Fully offline: no internet at runtime, no email/WhatsApp | Requirement |
| FST cases only; Constitution of Pakistan (latest) plus the service statutes | Requirement |
| Multiple lawyers; each lawyer's matters, uploads and notes are private | Requirement |
| Correctness over speed | Requirement |
| Hardware today: one laptop (i5-13th gen, 16 GB RAM, RTX 4050 6 GB, Windows 11) | Environment |
| Additional laptops join by hand in one or two steps from a UI | Requirement |
| Recursive Language Model design from Zhang, Kraska & Khattab (arXiv:2512.24601) | Requirement |

#### § What the project must show

The evaluation is designed around four claims. Each needs measured evidence, not demonstration alone.

| ID | Claim | How it is tested |
|---|---|---|
| H1 | Graph retrieval with an RLM gives more correct and better-supported briefs than standard RAG on the same model | Baseline RAG vs routed graph + RLM on the same gold sets: citation existence, citation support, unsupported-claim rate, retrieval recall |
| H2 | Adding laptops reduces the time per run | Same runs on 1, 2, … nodes; time per run and speed-up. Controls: one node with parallel server slots, to separate the gain from batching on one GPU and the gain from more machines |
| H3 | Better hardware and a stronger model improve results without changing the system | Same pipeline with a larger model on stronger hardware (or a larger model offloaded to CPU on this laptop) |
| H4 | The chosen configuration is the best of the tested options that fit in 6 GB VRAM | Model and quantization sweep under the same pipeline and gold sets (Phase 3.8) |

H4 can only be shown against the candidates tested. The report will state that, list the candidates, and explain why each was chosen.

The RLM paper ran all model calls one after another and names asynchronous sub-calls as a likely way to cut runtime that it did not implement (Zhang et al., Observation 4). H2 tests that idea across machines.

---

### § 2. Architecture overview

```
                 Lawyer browsers (any machine on the LAN)
                                 │  HTTPS (self-signed, hub only)
┌────────────────────────────────▼───────────────────────────────────┐
│ HUB LAPTOP                                                         │
│  Web app (FastAPI + React)   Auth & tenancy   Scheduler (reminders) │
│  RLM orchestrator ── REPL sandbox ── tools (search, graph, read)    │
│  Job queue (SQLite) ── lease manager ── worker registry            │
│  private.db (users, matters, uploads, notes)                        │
│  corpus.db (cases, statutes, chunks, edges, FTS5, embeddings)       │
│  Local worker ── llama-server (RLM-Qwen3-8B, Q4 GGUF)               │
└──────────────▲──────────────────────────────▲──────────────────────┘
               │ worker pulls jobs (HTTP)     │
   ┌───────────┴───────────┐      ┌───────────┴───────────┐
   │ WORKER LAPTOP         │ ...  │ WORKER LAPTOP         │
   │ worker agent          │      │ worker agent          │
   │ corpus.db (copy)      │      │ corpus.db (copy)      │
   │ llama-server (same    │      │ llama-server (same    │
   │ model hash)           │      │ model hash)           │
   └───────────────────────┘      └───────────────────────┘
```

**Request flow for one question:**

1. The lawyer submits a question on a matter. The hub creates a `run`.
2. The **router** (D-006) sends look-ups and short inputs to a single retrieval-backed call, and everything else to the RLM.
3. The **root call** (master) runs on the hub. Following the RLM design, the lawyer's question and case papers are not pasted into the prompt. They are loaded as variables in a Python REPL. The root model writes code that inspects them, calls retrieval tools and issues sub-calls (`llm_query`).
4. Each sub-call becomes a **job** in the queue with its prompt and any private context it needs. Batched sub-calls are queued together so several nodes can work on them at once.
5. Any free node (the hub's local worker or a remote worker) claims a job, retrieves from its own copy of the public corpus, runs the model and posts the answer back.
6. When the sub-call answers are in, the root call continues its loop and writes the brief.
7. The **verifier** checks every citation against the corpus and checks that the cited text supports the claim. Unsupported claims are removed or flagged.
8. The brief, its sources and the full call trace are stored on the run.

With one laptop, the same flow runs with only the local worker, so jobs are processed one after another.

#### § Repository layout (target)

```
├── dataset/            # scraping, enrichment and cleaning scripts
├── data/sources/       # official Constitution and statute texts
├── fstlegal/
│   ├── corpus/         # parsing, normalization, chunking, corpus build
│   ├── retrieval/      # BM25, embeddings, graph, hybrid ranking
│   ├── llm/            # llama-server client
│   ├── pipeline/       # baseline pipeline, router, RLM orchestrator
│   ├── verify/         # citation and support checks
│   ├── cluster/        # queue, leases, worker registry, pairing, worker agent
│   ├── app/            # FastAPI backend
│   └── eval/           # gold sets, metrics, experiment runner
├── web/                # frontend
├── tests/
└── docs/               # SRS, SDS, test plan, decisions, literature review, reports
```

---

### § 3. Phases

Each phase lists its goal, tasks, outputs and **exit criteria**. A phase is done only when its exit criteria pass and are recorded in the test plan. Requirement IDs (`FR-x`, `NFR-x`) will be assigned in the SRS and back-filled here so every task traces to a requirement and a test.

| Phase | Name | Depends on |
|---|---|---|
| 0 | Project foundation | — |
| 1 | Corpus: cases and statutes | 0 |
| 2 | Knowledge graph and retrieval | 1 |
| 3 | Local model serving | 0 |
| 4 | Baseline RAG pipeline | 2, 3 |
| 5 | Recursive LM engine | 4 |
| 6 | Brief generation and verification | 5 |
| 7 | Distributed worker cluster | 5 |
| 8 | Web app, users and case papers | 4 (API), 6 |
| 9 | Hearing notes and reminders | 6, 8 |
| 10 | Evaluation | runs alongside 2–9; final round after 9 |
| 11 | Packaging and hardening | 7, 8, 9 |

Phases 2 and 3 can run in parallel. Phases 7 and 8 can run in parallel once Phase 5 is stable.

---

#### § Phase 0 — Project foundation

**Goal:** A repository that the three team members can work in without stepping on each other, with checks that run on every push.

**Tasks**
- 0.1 Restructure the repository into the package layout above. Keep `dataset/` as is.
- 0.2 Python 3.11+ project with `pyproject.toml`, pinned dependencies, and `ruff` + `pytest` configured.
- 0.3 GitHub Actions workflow: lint and unit tests on every push and pull request. Tests that need the model or GPU are marked and skipped in CI.
- 0.4 Branching rules: `main` protected, work on `feature/*`, `fix/*`, `chore/*` branches through pull requests.
- 0.5 `docs/` holds the SRS, SDS, test plan, decisions and literature review as Markdown, exported to Word/PDF for submission.
- 0.6 A `config/` file for paths, model settings and ports, with no secrets committed.

**Outputs:** project skeleton, CI workflow, contribution notes in the README.

**Exit criteria**
- A fresh clone installs with one command and `pytest` passes.
- CI runs on a pull request and reports status.

---

#### § Phase 1 — Corpus: cases and statutes

**Goal:** A clean, versioned `corpus.db` holding every usable FST judgment and the full text of the governing statutes, with consistent identifiers that the graph can rely on.

**1A. Judgments**
- 1.1 `fstlegal/corpus/cases.py` is the gate from the scraped databases to clean records: required fields, valid JSON, outcome mapping, ISO dates, judge names, deduplication across collections, with every drop and repair counted.
- 1.2 Detect truncated judgments automatically: text that ends mid-sentence or ends on the cited-cases list without an operative order. Keep `text_truncated` cases in the graph but exclude them from outcome statistics and outcome-based reasoning.
- 1.3 Deduplicate by `site_id`: one judgment reported in two reporters appears as two citation rows. Model this as one judgment node with several citations.
- 1.4 Scale the scrape and enrichment from 28 to about 2,000 judgments using the existing `parse_case_html.py` workflow. Track enrichment coverage per year.
- 1.5 Recover `appeal_number` and `decision_date` where the judgment text states them unambiguously; otherwise leave them empty.
- 1.6 Store each judgment's operative order (the final disposal paragraph) as a separate field, since outcome reasoning depends on it.

**1B. Statutes**
- 1.7 Collect the official text of the Constitution of the Islamic Republic of Pakistan 1973 (latest amended version, with the amendment number and date recorded at ingestion), and the service statutes cited in the corpus. The current data shows at least:
  - Service Tribunals Act 1973 and Service Tribunals (Procedure) Rules 1974
  - Civil Servants Act 1973
  - Civil Servants (Appeal) Rules 1977
  - Civil Servants (Appointment, Promotion and Transfer) Rules 1973
  - Civil Servants (Seniority) Rules 1993
  - Government Servants (Efficiency and Discipline) Rules 1973 and the Civil Servants (E&D) Rules 2020
  - General Clauses Act 1897 and Code of Civil Procedure 1908 (as referenced)
  - Departmental rules that recur (e.g. Police Service of Pakistan rules, WAPDA E&D Rules 1978), added as frequency in the full dataset justifies
- 1.8 Parse each statute into a hierarchy: act → part/chapter → section/article/rule → sub-section/clause. Each unit gets a stable ID such as `CONST-1973:art-10A` or `CSA-1973:s-13`.
- 1.9 Record amendment status where the source text shows it (inserted, substituted, omitted) and the version of the text ingested.

**1C. Normalization**
- 1.10 Build a statute alias table that maps every spelling in `laws_json` to a canonical act ID. The current 28 cases already show five spellings of the Service Tribunals Act and entries that are only a year or are empty.
- 1.11 Normalize provision strings ("Section 4", "S. 4", "4(1)(b)") to statute unit IDs. Unresolved references are kept in a review list, not guessed.
- 1.12 Normalize precedent citations (e.g. `2005 SCMR 890`) to a canonical form. Precedents not in the corpus become external citation nodes with no text.

**1D. Chunking**
- 1.13 Chunk judgments by paragraph number (FST judgments number their paragraphs), with the case header carried as metadata on every chunk.
- 1.14 Chunk statutes by section/article, never splitting a section across chunks unless it exceeds the size limit.

**Outputs:** `corpus.db` with tables for judgments, citations, statute units, aliases, chunks; a build script that recreates it from source files; a data-quality report.

**Exit criteria**
- `corpus.db` rebuilds from source in one command and its content hash is recorded.
- Every `laws_json` entry in the clean dataset resolves to a statute unit or appears in the unresolved list.
- The data-quality report lists counts of judgments, truncated judgments, missing fields, unresolved statute and precedent references.

---

#### § Phase 2 — Knowledge graph and retrieval

**Goal:** Given a question or a set of case papers, return the most relevant statute sections and judgment passages, with the graph relations that connect them.

**2A. Graph (D-003)**
- 2.1 Node types: `Judgment`, `Citation`, `StatuteUnit`, `Act`, `Judge`, `Keyword`, `ExternalCase`, `Outcome`.
- 2.2 Edge types, each with the source field it came from:
  - `Judgment —APPLIES→ StatuteUnit` (from `laws_json`)
  - `Judgment —CITES→ Judgment | ExternalCase` (from `precedents_json`)
  - `Judgment —DECIDED_BY→ Judge` (from `bench_members`)
  - `Judgment —HAS_OUTCOME→ Outcome`
  - `Judgment —TAGGED→ Keyword`
  - `StatuteUnit —PART_OF→ Act`, `StatuteUnit —REFERS_TO→ StatuteUnit` (cross-references inside statute text)
- 2.3 Graph builder writes edges to `corpus.db`; a loader builds the NetworkX graph in memory at startup.
- 2.4 Graph statistics: most-applied provisions, most-cited precedents, outcome rates per provision (excluding truncated judgments).

**2B. Retrieval**
- 2.5 Lexical search with SQLite FTS5 (BM25) over chunks.
- 2.6 Dense search: embed chunks with a local embedding model and run exact cosine search. Candidates to compare: BGE-M3 and Qwen3-Embedding-0.6B; pick by the Phase 2 retrieval evaluation.
- 2.7 Hybrid ranking: merge lexical and dense results with reciprocal rank fusion.
- 2.8 Graph expansion: from the top judgments, follow `APPLIES` and `CITES` edges to pull in the governing provisions and related judgments; from a statute unit, pull the judgments that applied it, ranked by similarity to the question.
- 2.9 Retrieval API used by every later phase: `search_cases`, `search_statutes`, `get_judgment`, `get_statute_unit`, `neighbors`, `cases_applying(unit_id)`.

**2C. Retrieval evaluation (feeds Phase 10)**
- 2.10 Leave-one-out gold set built from the corpus itself: for each judgment, use its `questions_json` and summary as the query, hide the judgment, and check whether retrieval returns the provisions it actually applied and the judgments it actually cited.
- 2.11 Metrics: Recall@k and nDCG@k for statute units and for judgments, for BM25, dense, hybrid and hybrid + graph.

**Outputs:** graph builder, retrieval package, retrieval evaluation report.

**Exit criteria**
- Graph rebuilds deterministically: same `corpus.db` gives the same node and edge counts.
- Retrieval evaluation report exists, and the chosen configuration is the best measured one, not assumed.

---

#### § Phase 3 — Local model serving (D-002)

**Goal:** RLM-Qwen3-8B running on the laptop through `llama-server`, reproducibly, with measured speed and memory.

**Tasks**
- 3.1 ~~Check the license~~ Done: the model is tagged MIT, its base Qwen3-8B is Apache-2.0 (D-007). The model card says it expects the upstream RLM scaffold and fixed system prompt.
- 3.2 Download the bf16 weights, convert to GGUF and quantize (start with Q4_K_M; compare one higher-precision quant if memory allows). Record the file hash.
- 3.3 Configure `llama-server`: GPU layer offload for 6 GB VRAM, context length, KV-cache type, number of slots (the root call and a sub-call may need to coexist on one node).
- 3.4 Benchmark on this laptop: prompt processing and generation tokens per second, peak VRAM and RAM, at the context sizes the RLM loop uses.
- 3.5 Fallback path: base Qwen3-8B GGUF with the same server config, selectable in `config/`.
- 3.6 Thin client in `llm/` with timeouts, retries and token accounting; every call logged with prompt, response, model hash and timings.
- 3.7 Quality check after quantization: run a fixed set of prompts on the quantized and (where it fits on CPU) unquantized model and compare.
- 3.8 **6 GB model sweep (H4):** run the same pipeline and gold sets with each candidate that fits this laptop, and choose the default from the results. Candidates:
  - RLM-Qwen3-8B at Q4_K_M and one higher quant (Q5_K_M or Q6_K) with more CPU offload
  - Base Qwen3-8B at the same quants (shows what the RLM fine-tune adds)
  - Qwen3-4B at Q8 (smaller model that fits fully in VRAM with a long context)
  - Qwen3-14B at Q4 with heavy CPU offload (shows the quality gain from a larger model at a speed cost; also feeds H3)
  - Other open models of similar size released by the time of the sweep, added if they fit and support the tool-use format
- 3.9 Check that the upstream RLM scaffold runs against `llama-server`'s OpenAI-compatible API (the upstream repo recommends vLLM).

**Outputs:** model files with hashes, server launch script, benchmark table, LLM client.

**Exit criteria**
- `llama-server` starts from one script and answers a health check.
- Benchmark table recorded in the SDS with measured numbers.
- License recorded as compatible with this project, or D-002 revisited.

---

#### § Phase 4 — Baseline RAG pipeline

**Goal:** A simple, working end-to-end system: retrieve, then answer in one model call with citations. It is the first demonstrable system and the baseline every later phase is compared against.

**Tasks**
- 4.1 Pipeline: question → hybrid + graph retrieval → one prompt containing the top passages with their citation IDs → answer that cites those IDs.
- 4.2 Output schema (JSON) for the brief's six sections, with each claim holding a list of citation IDs.
- 4.3 Basic citation check: every cited ID must be one of the passages given to the model.
- 4.4 Command-line entry point and a minimal API endpoint (`POST /ask`).
- 4.5 Run the Phase 2 gold set end to end and record answer-level metrics (Phase 10).

**Outputs:** baseline pipeline, CLI, API endpoint, baseline evaluation numbers.

**Exit criteria**
- A question about a real FST issue returns a structured brief whose citations all exist in the corpus.
- Baseline metrics recorded; this run is the reference point for Phases 5–6.

---

#### § Phase 5 — Recursive LM engine

**Goal:** The RLM loop from Zhang et al.: the root model works through a REPL holding the case material as variables, calls retrieval tools and issues sub-calls through the job queue.

**5.0 Router (D-006)**
- 5.0.1 Classify the question as a look-up (names a specific provision or case) or an analysis question.
- 5.0.2 Estimate input size: question + case papers + top retrieved passages, in tokens.
- 5.0.3 Look-ups and inputs under the threshold go to the Phase 4 single-call path; the rest go to the RLM. The threshold is set from the Phase 10 routing experiment.
- 5.0.4 The route and its reason are stored on the run.

**5A. REPL environment (D-007)**
- 5.1 Start from the upstream RLM code (github.com/alexzhang13/rlm) and keep its system prompt and conventions, which the fine-tuned model was trained on.
- 5.1a Variables loaded into the REPL: the question, the matter's case papers (as text, split by document), and run metadata. The full text is never pasted into the root prompt.
- 5.2 Tools exposed in the REPL: the Phase 2 retrieval API, `llm_query(prompt)` and a batched form that submits several sub-calls at once and waits for all of them.
- 5.3 Sandbox: model-written code runs in a separate process with a time limit, an output-size limit, no network, no file-system access and only whitelisted modules. Tool calls cross the process boundary through a small RPC layer, and every tool call is scoped to the current user and matter.
- 5.4 Recursion depth limited to 1 by default (sub-calls are plain model calls and cannot recurse). The reproduction study by Wang (arXiv:2603.02615) found that deeper recursion degraded results; depth 2 is kept as an experiment flag only.

**5B. Orchestration**
- 5.5 Root loop: send the REPL state, run the code the model returns, feed back truncated output, repeat until the model produces its final answer or a step/token budget is hit.
- 5.6 Sub-calls go through the queue (Phase 7 interface). Until Phase 7 lands, a local in-process executor implements the same interface and runs jobs one after another.
- 5.7 Every step (root turn, executed code, tool call, sub-call prompt and answer) is stored as a trace on the run so a lawyer or examiner can follow how the answer was reached.
- 5.8 Budgets per run: maximum root turns, maximum sub-calls, maximum tokens, wall-clock limit. Hitting a budget ends the run with a partial brief marked as incomplete.

**5C. Safety**
- 5.9 Uploaded documents can contain text that reads like instructions to the model. Case papers are treated as data: they are only reachable through REPL variables and quoted as such in sub-call prompts, and tools cannot reach other users' data whatever the model writes.

**Outputs:** `rlm/` package, sandbox, local executor, run traces.

**Exit criteria**
- The gold-set questions complete within budget without sandbox escapes or crashes.
- Results recorded side by side with the Phase 4 baseline.
- A deliberately malicious uploaded document cannot make a tool read another user's matter (test in the test plan).

---

#### § Phase 6 — Brief generation and verification

**Goal:** Turn the root model's output into the six-section brief and make sure every claim is backed by a source.

**Tasks**
- 6.1 Brief template and prompts for each section, including the opposing-counsel section: arguments respondents made in similar judgments, and how the tribunal answered them.
- 6.2 **Existence check:** every citation must resolve to a judgment, citation string or statute unit in the corpus. Unknown citations are removed and logged.
- 6.3 **Support check:** for each claim, a sub-call reads the cited passage and answers whether it supports the claim (supported / partly / not supported). Not-supported claims are removed; partly-supported claims are marked.
- 6.4 **Outcome guard:** claims about what was decided must come from the judgment's operative order and must not use `text_truncated` judgments.
- 6.5 **Abstention:** if nothing relevant is retrieved, the brief says so instead of producing general legal text.
- 6.6 Brief rendering for the web app with clickable sources that open the exact paragraph or section.

**Outputs:** `verify/` package, brief templates, rendered brief.

**Exit criteria**
- On the gold set, no brief contains a citation that does not exist in the corpus.
- Support-check precision measured on a hand-labelled sample (Phase 10).

---

#### § Phase 7 — Distributed worker cluster (D-001, D-005)

**Goal:** Additional laptops join from a UI in one or two steps and take sub-calls from the queue; a lost laptop does not lose work.

**7A. Queue**
- 7.1 `jobs` table: id, run id, kind, payload, priority, state (`queued`, `leased`, `done`, `failed`), attempts, lease owner, lease expiry, result, timings.
- 7.2 Claim with an atomic update; heartbeats extend the lease; an expired lease returns the job to `queued`; after N failed attempts the job is `failed` and the run is told.
- 7.3 Priorities: interactive runs first, background reminder research only when no interactive jobs are waiting.

**7B. Worker agent**
- 7.4 A small Windows program (packaged with the model server) that: checks the model hash, checks the corpus version, long-polls the hub for jobs, runs them, posts results and heartbeats.
- 7.5 Corpus sync: if the worker's `corpus.db` hash differs from the hub's, it downloads the current version from the hub before taking jobs.

**7C. Pairing (the "one or two steps")**
- 7.6 Admin opens **Cluster → Add worker** on the hub; the hub shows its address and a short one-time pairing code.
- 7.7 On the new laptop, the user runs the installer, enters the hub address and code (or picks the hub from a list if discovery is enabled). The worker receives its token and appears in the cluster page.
- 7.8 Only the hub needs one inbound port; the installer adds the Windows firewall rule for it on the hub. Workers make outbound connections only.

**7D. Cluster UI**
- 7.9 Cluster page: workers, status, current job, jobs done, average job time, model and corpus versions; buttons to pause or remove a worker.

**Outputs:** `cluster/` package, worker installer, cluster page.

**Exit criteria**
- With two laptops, a run's sub-calls are split across both (shown in the trace).
- Unplugging a worker mid-job: the job is requeued and the run finishes with the same answer quality.
- Adding a worker takes no command-line steps.

---

#### § Phase 8 — Web app, users and case papers

**Goal:** A multi-user web app where each lawyer sees only their own matters.

**Tasks**
- 8.1 Users and roles: `admin` (manages users and cluster) and `lawyer`. Passwords hashed with Argon2; session cookies; HTTPS with a self-signed certificate generated at install.
- 8.2 Tenancy: every private record (matter, document, note, run, reminder) has an owner; every query filters by owner at the data-access layer, not only in the UI. Optional sharing of a matter with named colleagues.
- 8.3 Matters: client, appeal number, department, stage, hearing history.
- 8.4 Case papers: upload PDF, DOCX and images; extract text (PDF text layer first, offline OCR with Tesseract for scans); split into documents and paragraphs; index in a per-user private index on the hub.
- 8.5 Ask page: question box tied to a matter; live progress showing root turns and sub-calls; the finished brief with sources.
- 8.6 Source viewer: judgment and statute text with the cited paragraph highlighted.
- 8.7 Run history per matter, with the trace available for review.
- 8.8 Audit log of logins, uploads and runs.

**Outputs:** `app/` backend, `web/` frontend.

**Exit criteria**
- Automated tests show user A cannot read, search or run against user B's matters through any API endpoint.
- A lawyer can upload case papers, ask a question and read the cited brief without command-line use.

---

#### § Phase 9 — Hearing notes and reminders

**Goal:** The system remembers what each judge directed and prepares the lawyer before the next hearing.

**Tasks**
- 9.1 Hearing note form per matter: hearing date, next hearing date, bench, list of directions (each with a type such as *produce document*, *address an argument*, *cite authority on a point*, *file reply*, *other*), free-text record of what the judge said, and the lawyer's own assessment of the hearing.
- 9.2 Reminder lead time set per matter (default chosen by the lawyer at matter creation).
- 9.3 Background research: when a note is saved, each research-type direction becomes a low-priority run (Phase 5–6) that executes when the cluster is idle.
- 9.4 Scheduler on the hub creates the reminder on the due date with the direction list, the lawyer's own notes and the finished research briefs.
- 9.5 Delivery without internet: an in-app notification centre and dashboard of upcoming hearings. Browser push services need the internet, so desktop pop-ups come from the open web app or from a small optional tray program on the lawyer's machine that polls the hub.
- 9.6 If background research has not finished by the reminder date, the reminder says so and the run is raised to normal priority.

**Outputs:** notes and reminders in `app/` and `web/`, scheduler, tray notifier.

**Exit criteria**
- With the system clock moved forward in a test, a reminder appears on the correct day with completed research attached.
- Reminders and notes follow the same tenancy rules as matters (tested).

---

#### § Phase 10 — Evaluation

**Goal:** Measured evidence for each claim the project makes: correct citations, fewer hallucinations than the baseline, and working distribution.

**Gold sets**
- E1 **Leave-one-out corpus set** (automatic, from Phase 2): queries from each judgment's questions and summary; gold = its applied provisions and cited judgments.
- E2 **Outcome set:** for non-truncated judgments, give the facts without the operative order and check whether the system identifies the controlling provisions and similar decided cases. Outcome prediction is reported but not presented as legal advice.
- E3 **Lawyer set:** a small number of realistic questions written and graded by practising lawyers, if available.
- E4 **Adversarial set:** questions about provisions or citations that do not exist; correct behaviour is to say so.

**Metrics**
- Retrieval: Recall@k, nDCG@k (statutes and judgments).
- Citation existence rate (target: every citation exists).
- Citation support precision and recall, on a hand-labelled sample.
- Unsupported-claim rate per brief.
- Abstention accuracy on E4.
- Lawyer ratings on E3: usefulness, correctness, completeness.
- System: time per run, jobs per run, speed-up from one node to two nodes, behaviour when a worker fails.

**Experiments**
- H1: Baseline RAG (Phase 4) vs RLM (Phase 5) vs RLM + verification (Phase 6), all on the same model.
- Routing: always single call vs always RLM vs routed; sweep the routing threshold.
- Retrieval variants: BM25 / dense / hybrid / hybrid + graph.
- Scaffold: upstream system prompt alone vs with legal-tool additions.
- Recursion depth 1 vs 2.
- H2: 1 node vs 2 nodes (and more if available), with one node with 2 server slots as a control. Report speed-up against the share of each run that must stay sequential (the root turns).
- H3: the same pipeline with a larger model, on stronger hardware if available or with CPU offload here.
- H4: the 6 GB model and quantization sweep from Phase 3.8.

**Outputs:** `eval/` runner that produces a report from a config; results tables for the final report.

**Exit criteria**
- Every metric above has a measured value and the command that produced it.
- Each SRS requirement maps to at least one test or metric (traceability matrix in the test plan).

---

#### § Phase 11 — Packaging and hardening

**Goal:** Someone other than the developers can install and run the hub and a worker.

**Tasks**
- 11.1 Hub installer: Python runtime, app, model, corpus, certificate, firewall rule, Windows service or startup entry.
- 11.2 Worker installer: worker agent and model server only.
- 11.3 Backup and restore of `private.db` and uploads.
- 11.4 Logging and an admin health page: model status, queue depth, worker health, disk space.
- 11.5 Corpus update procedure: rebuild `corpus.db`, bump version, workers sync automatically.
- 11.6 User guide and admin guide.

**Exit criteria**
- Clean-machine install of hub and one worker, following only the guides, succeeds.

---

### § 3A. Status at mid-defense and the plan for FYDP-II (updated 2026-11-23)

#### § Where each phase stands

| Phase | Status | Evidence |
|---|---|---|
| 0 Foundation | Done | Repository, tests (122), ruff, DECISIONS.md |
| 1 Corpus | Done: 24,113 judgments from FST (2,176), referred cases (1,907) and the Supreme Court (20,030); 9 statutes with text | `corpus_quality.md` |
| 2 Graph and retrieval | Done; BM25 + graph is the best mode (recall@10 0.533) | `retrieval_baseline.md` |
| 3 Model serving | Done on one laptop: Qwen3-8B Q4_K_M, fully on the GPU | `scripts/serve.py`, D-002 |
| 4 Baseline pipeline | Done and verified against the LLM alone, on short questions and long case files | `rlm_vs_baseline.md` |
| 5 RLM engine | Built and tested; worse than the baseline on the base model; the community fine-tune collapses after two turns | `rlm_vs_baseline.md`, D-009 |
| 6 Verification | Citation check done (every kept claim cites a real source); claim-support check not started | `check_citations` |
| 7 Cluster | Queue and local workers done; network workers not started | `cluster/`, TC-28 to TC-32 |
| 8–9, 11 | Not started (design in the SDS) | — |
| 10 Evaluation | Gold set E1, the long case-file set and the closed-book reference done; E2–E4 not started | `docs/reports/` |

#### § What the measurements changed

1. Retrieval decides brief quality more than the reasoning loop does. Each gain so far came from what reaches the model:
   - provisions the case papers name: long-file recall went from 0.17 to 0.57;
   - provisions similar cases applied: gold provisions among the sources went from 22 to 32 of 67.
2. Without retrieval, the same model makes up about 11 citations per brief. The system's value is the evidence it gathers and checks.
3. The RLM pays off only where the input is far larger than one call can hold, and only with a model trained for its scaffold. It becomes a routed component, not the default path.

#### § FYDP-II phases, in order

Effort is in working days and is an estimate. Each phase ends with its exit check recorded in the test plan.

**F1. Corpus at full size** (about 5 days; Phase 1)
- F1.1 Scrape and enrich the full set of FST judgments (about 2,000), keeping the sample's checks: truncation flag, outcome normalization, the law-reference resolver.
- F1.2 Add the remaining statutes the judgments cite most (the coverage report lists them), with version and amendment dates.
- F1.3 Re-run the retrieval evaluation at full size before any claim in the thesis.
- *Exit:* the corpus quality report at full size; resolved law references at 90% or more; the retrieval table re-run.

**F2. Retrieval round 2** (about 4 days; Phase 2)
- F2.1 Contextual embeddings: a judgment's title and keywords are embedded with each of its chunks (`EMBED_SCHEME`). Keep them only if dense or hybrid recall improves on E1.
- F2.2 Popularity as a prior inside the fusion, compared against the popularity control.
- F2.3 Tune the source mix (named, retrieved, applied by similar cases) on a held-out half of the judgments, not on the set it is reported on.
- F2.4 Cross-encoder reranking, measured on E1. Our earlier German-law project found it worse than BM25 order, so it stays off unless it helps here.
- *Exit:* a retrieval report with confidence intervals; one chosen configuration logged in DECISIONS.md.

**F3. RLM that earns its place** (about 8 days; Phases 5–6)
- F3.1 Match the fine-tune's training scaffold: take the prompts, answer syntax and REPL feedback format from the authors' repository at the version the model was trained with. Re-test the community Q4_K_M, then a Q4_K_M quantized here from the official weights (`scripts/quantize_rlm.py`), to rule out quantization damage.
- F3.2 Final writer: the RLM's notes plus the baseline's sources go into one schema-constrained call that writes the brief, so the RLM cannot cite less than retrieval found.
- F3.3 Router (FR-21): questions with no case papers, or papers that fit one call, use the baseline; longer papers use the RLM. Sweep the length threshold on the long set.
- F3.4 A long-input set built from real multi-document case papers (100k+ characters), where one call holds a small part of the input.
- F3.5 A fact-coverage metric: does the brief use facts that appear only beyond the first 9,000 characters?
- *Exit (H1):* on the long set, routed system ≥ baseline on recall and better on fact coverage, or a documented negative result with traces.

**F4. Claim verification** (about 4 days; Phase 6)
- F4.1 A support check: a sub-call asks whether the cited passage supports each claim; unsupported claims are removed or flagged.
- F4.2 A hand-labelled sample of 50 claims to measure the check's own precision.
- F4.3 Abstention on E4: questions about provisions that do not exist.
- *Exit:* unsupported-claim rate reported for the baseline vs the full system (NFR-2).

**F5. Network workers** (about 6 days; Phase 7)
- F5.1 The hub serves the queue over HTTPS; workers long-poll, heartbeat and post results (the SQLite queue already has leases and retries).
- F5.2 Pairing with a one-time code; a worker checks the model hash and corpus version before taking jobs.
- F5.3 Every job carries its run, user and matter. A worker receives only that job's prompt text, never the corpus or another matter's papers.
- *Exit (H2):* one node vs two nodes on the same runs; unplugging a worker mid-job requeues the job (TC-32 over the network).

**F6. Web app with per-user isolation** (about 10 days; Phase 8)
- F6.1 Accounts with administrator and lawyer roles; Argon2 password hashes; short-lived session tokens; rate limits on login and on runs.
- F6.2 Isolation in the data layer: one access function filters every matter, document, run and note by owner or membership. A request for someone else's matter returns 404, not 403, so its existence is not revealed. SQLite has no row-level security, so this single function is the boundary, and every endpoint is tested against it (NFR-8).
- F6.3 Uploads: check type and size, extract text in a separate process (OCR for scans), and store per matter. Case papers are data, never instructions (NFR-10, with injection test documents).
- F6.4 Hash-chained audit log: each entry stores the hash of the previous one, so edits are detectable (FR-29).
- F6.5 Ask page with live progress (turns, sub-calls, queue position) and a source viewer.
- *Exit:* the access tests pass on every endpoint; a lawyer completes upload, question and brief without the command line.

**F7. Caching** (about 3 days; after F6)
- F7.1 Exact cache: the key is corpus version + matter + question + a hash of the case papers. The matter is in the key, so one lawyer's answer is never served to another. A corpus rebuild changes the version, so stale answers become unreachable.
- F7.2 Semantic cache, served only when the reworded question also cites the same provisions. In the German-law project this served 27 of 45 rewordings with no wrong answer on 103 near misses. The reuse is labelled in the UI, and the cache can be switched off.
- F7.3 Embedding and vector caches already exist (per corpus hash and model).
- *Exit:* the hit rate and wrong-hit count on a written set of rewordings and near misses.

**F8. Hearing notes and reminders** (about 5 days; Phase 9, unchanged)

**F9. Final evaluation and packaging** (about 8 days; Phases 10–11)
- F9.1 H1 to H4 on the full corpus. H3: a larger model with CPU offload. H4: the quantization sweep.
- F9.2 Lawyer-graded set (E3), if practising lawyers are available.
- F9.3 Hub and worker installers, backup and restore, an admin health page, user and admin guides.
- *Exit:* every metric in Phase 10 has a value and the command that produced it; a clean install succeeds from the guides alone.

Order and overlap: F1 → F2 → F3 → F4 on the research path. F5 and F6 can run alongside F3–F4. F7 needs F6; F8 needs F6. F9 comes last. Total, about 53 working days.

### § 4. Documentation deliverables and where they come from

| Deliverable | Content source | Phase |
|---|---|---|
| Software Requirements Specification | Section 1 of this plan, constraints, user stories for lawyers and admins, FR/NFR list | Written after this plan |
| Literature Review | [LITERATURE_REVIEW.md](LITERATURE_REVIEW.md) | Written with this plan |
| System Design Specification | Section 2, DECISIONS.md, component and data designs from Phases 1–9 | After SRS |
| Test Plan | Exit criteria of every phase, Phase 10 gold sets and metrics, traceability matrix | After SDS |
| Baseline implementation verification | Phase 4 results against the Phase 2 gold set | Phases 1–4 |
| Initial module implementation | Phase 1 corpus and Phase 2 retrieval modules with tests | Phases 1–2 |
| Version-controlled repository | This repository, CI from Phase 0 | Phase 0 onward |

### § 5. Risks

| Risk | Effect | Mitigation |
|---|---|---|
| RLM-Qwen3-8B license does not allow this use | Model choice changes | Check in Phase 3.1; fall back to base Qwen3-8B (D-002) |
| 4-bit model too weak for the root role | Poor plans and briefs | Measure in Phase 3.7 and Phase 10; try a higher quant with more CPU offload |
| Generation too slow with partial GPU offload | Long runs | Accepted (correctness first); background mode for reminder research; more nodes |
| Statute text sources incomplete or outdated | Wrong law cited | Record version and amendment at ingestion; show the version in the brief |
| Enrichment fields (`laws_json`, `precedents_json`) contain errors | Wrong graph edges | Normalization review list; spot-check sample in the data-quality report |
| Site serves truncated judgments | Wrong outcomes | `text_truncated` flag and outcome guard (Phases 1.2, 6.4) |
| Model-written code in the REPL misbehaves | Crashes or data access | Process sandbox with limits; tools scoped to user and matter (Phase 5.3) |
| Prompt injection through uploaded papers | Misleading output | Papers treated as data; tenancy enforced in tools, not prompts (Phase 5.9) |
| Hub laptop fails | System down | Backups (Phase 11.3); workers hold no private data |

## Appendix L: Report index

| File | What it is |
|---|---|
| `docs/reports/baseline_headnotes.json` |  |
| `docs/reports/baseline_long.json` |  |
| `docs/reports/baseline_verification.json` |  |
| `docs/reports/baseline_verification.md` | Baseline verification (live model, 28 judgments) |
| `docs/reports/closed_book_long.json` |  |
| `docs/reports/closed_book_verification.json` |  |
| `docs/reports/cluster_rehearsal.json` |  |
| `docs/reports/corpus_quality.md` | Corpus data-quality report |
| `docs/reports/deep_research.md` | Deep research mode: does more model time per answer help? (2026-12-13) |
| `docs/reports/deep_s0_structured.json` |  |
| `docs/reports/deep_s1_whole.json` |  |
| `docs/reports/deep_s2_wide.json` |  |
| `docs/reports/deep_s2_wide_replace.json` |  |
| `docs/reports/deep_s3_think.json` |  |
| `docs/reports/deep_s4_verify.partial.json` |  |
| `docs/reports/graphrag_vs_vanilla.md` | Graph RAG against vanilla RAG (Objective 6) |
| `docs/reports/long_closed.json` |  |
| `docs/reports/long_graph.json` |  |
| `docs/reports/long_inputs.md` | Long case files: LLM alone, vanilla RAG, graph RAG and graph RAG + structured RLM |
| `docs/reports/long_srlm.json` |  |
| `docs/reports/long_vanilla.json` |  |
| `docs/reports/mideval_status.md` | Mid-evaluation status: proposal objectives against what is built |
| `docs/reports/multipart.json` |  |
| `docs/reports/multipart.md` | Multi-part questions: one call against the split route (D-010) |
| `docs/reports/ner_eval.json` |  |
| `docs/reports/objective2_check.md` | Objective 2: hand check of the structure labels |
| `docs/reports/objective2_sample.txt` |  |
| `docs/reports/progress_2026-11-21.md` | Progress, 2026-11-21 (paused) |
| `docs/reports/retrieval_all.json` |  |
| `docs/reports/retrieval_all_sources.json` |  |
| `docs/reports/retrieval_all_sources.md` | Retrieval on the full corpus (all three case collections) |
| `docs/reports/retrieval_all_sources_specific.json` |  |
| `docs/reports/retrieval_baseline.md` | Retrieval baseline (28 judgments) |
| `docs/reports/retrieval_dense.json` |  |
| `docs/reports/retrieval_dense_headnotes.json` |  |
| `docs/reports/retrieval_dense_headnotes_specific.json` |  |
| `docs/reports/retrieval_dense_specific.json` |  |
| `docs/reports/retrieval_entities.json` |  |
| `docs/reports/retrieval_headnotes.json` |  |
| `docs/reports/retrieval_headnotes_specific.json` |  |
| `docs/reports/retrieval_specific.json` |  |
| `docs/reports/retrieval_tuned.json` |  |
| `docs/reports/retrieval_tuned_specific.json` |  |
| `docs/reports/retrieval_tuning.md` | Statute retrieval: tuning and dense/hybrid results |
| `docs/reports/rlm_community_headnotes.txt` |  |
| `docs/reports/rlm_long.json` |  |
| `docs/reports/rlm_verification.json` |  |
| `docs/reports/rlm_vs_baseline.md` | Baseline vs RLM (28 judgments, one laptop) |
| `docs/reports/vanilla_rag_headnotes.json` |  |
