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

- A corpus of 24,113 judgments (FST 2,176; referred cases 1,907; Supreme Court 20,030), 473
  statute provisions from nine acts and rules, and 453 recorded amendments.
- A knowledge graph with 332,268 edges, and a named-entity model that found 696,608 entities in
  24,082 judgments.
- Search (keyword, embedding, graph, fusion), a router that splits multi-part questions, a
  structured recursive language model (RLM) that reads long case files in parts, and a citation
  check.
- A case workflow: cases, hearings, the judge's remarks, an analysis document, reminders, PDF and
  Word upload.
- A job queue, a hub, trusted worker laptops with their own tokens, and automatic master and
  standby failover with etcd, run on two real laptops.
- A browser app with a security policy, 264 automated tests, and the SRS, SDS and test plan on
  the SEECS templates.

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

- Client privilege: an advocate may not disclose client communications without consent
  (Qanun-e-Shahadat Order 1984, Art. 9).
- Government data: the Cloud First Policy 2022 lets only open and public data be processed outside
  Pakistan, which matters for a government client.
- The judiciary's own guidelines on AI (29 April 2026) protect confidential court records and prefer
  locally developed systems. *Ishfaq Ahmed v. Mushtaq Ahmed* (PLD 2025 SC 582): AI may assist, not
  decide.
- No data protection law is in force, so a client has no remedy if a provider misuses the data.
- Online models invent law: in our long-file test, 74% of the model-alone claims cited a source it
  was never given.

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

1. Retrieval-augmented generation (Lewis et al. 2020) and graph retrieval (Edge et al. 2024,
   HippoRAG, LightRAG). We use a graph whose edges come from record fields and the judgment's own
   text, never from a model, so every edge can be traced to its source.
2. Recursive language models (Zhang, Kraska, Khattab 2025). We keep the pattern (split, read, search,
   write) but fix its steps, because the free-form version failed on an 8B model (0.106).
3. Legal hallucination (Dahl et al. 2024; Magesh et al. 2025): why every claim is checked against
   a retrieved source.
4. Local inference (llama.cpp, Qwen3) and distributed inference (Petals, exo). We distribute whole
   jobs, not model layers, because the 8B model fits on each machine.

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

- Python 3.14 in `~/envs/main`; lint `ruff check .` (line length 100); tests `pytest -m "not model"`;
  CI runs lint, the corpus build and the tests on every push.
- Every decision that changes the design is recorded in `docs/DECISIONS.md` with the options compared.
- Commits are authored by Muhammad Hamdan Ishfaq only; no AI co-author lines or "generated with" text.
- Work goes on `testing/*` branches and is combined into `merge-design-docs`; nothing is merged into
  `main` without the owner's say.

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

- **FST judgments** (2,176): the tribunal's judgments with record fields (case number, date, author,
  law references, outcome, headnote where one exists: 1,020 have headnotes).
- **Referred cases** (1,907): precedents the judgments cite.
- **Supreme Court judgments** (20,030): 20,044 saved pages, kept gzipped in the repository.
- **Statutes**: the Constitution of Pakistan (articles with titles and footnotes), the Service
  Tribunals Act 1973, the Civil Servants Act 1973 with its Appeal Rules 1977 and Appointment,
  Promotion and Transfer Rules 1973, the Efficiency and Discipline Rules 2020, and the federal
  service rules with their amendment history from ESTACODE: 473 statute units from 9 acts and
  rules, 453 recorded amendments.
- **Annotated entity data**: Zenodo record 21671415 (CC BY 4.0), 214 annotated Supreme Court
  judgments, used to train the entity model.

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

- **Free-form** (upstream scaffold with legal tools; `rlm/engine.py`): 0.106 correct provisions on long
  files with an 8B model; the community fine-tune collapsed after two turns (70 of 76 judgments
  ended with no answer).
- **Structured** (`rlm/structured.py`, D-012): fixed steps. Split the file into parts of 7,000
  characters with 300 overlap (at most 12 parts), read each part as its own job (finds issues and
  named provisions), search the graph for each of up to three issues, and write one cited brief. 0.631
  on long files against 0.547 for plain RAG and 0.642 for graph RAG with one call.
- Against plain RAG the structured RLM is better on 26 files and worse on 10; against graph RAG it
  ties, at about twice the time (95 s against 50 s), and it is slightly ahead on the longest files (0.619
  against 0.602, not significant). It reads the whole file, where the baseline sees only the first 9,000
  characters, so the router uses it for long files only.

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
- An **analysis document** is generated from the remarks: the system researches the points the bench
  raised and writes a cited document for the next hearing (`analysis.py`).
- **Reminders** appear only within a case's lead time.
- **Upload**: PDF, Word and text are read (`extract.py`, PyMuPDF and python-docx); other types, broken
  files and scans without text are refused with a message. OCR is not built.
- `scripts/demo_cases.py` creates three SAMPLE cases dated relative to today.

## 10. Cluster and high availability

### 10.1 Design (D-001, D-005)

One **hub** serves the web app and the job queue. **Workers** (laptops with their own model server)
connect out to the hub, claim jobs, run them on their own `llama-server` and return the result. A
worker needs no open port.

- **Queue** (`cluster/queue.py`): SQLite; a worker claims the highest-priority queued job and holds a
  lease (120 s) that heartbeats extend; if the lease runs out the job goes back to the queue; after
  three failures it is marked failed. Interactive jobs run before background ones.
- **Trusted devices** (`cluster/registry.py`): added with `hub add-device NAME --cidr RANGE`, which
  prints a token once; only its hash is stored; the token is valid only from the allowed address
  range; `revoke` stops trusting a device. Device names are unique, even when revoked.
- **Hub API** (`cluster/hub.py`): bearer-token calls: heartbeat, claim (long poll, 20 s), job heartbeat,
  complete, fail; `/nodes` with an admin token. A device silent for about 45 s loses its jobs to the queue.
- **Model check** (FR-22): the hub refuses (409) a device whose loaded model file name differs from
  its own, so answers come from one model. Every node runs the pinned llama.cpp b12588 and the same
  `Qwen3-8B-Q4_K_M.gguf` (`config/runtime.toml`).
- **Worker** (`cluster/remote_worker.py`): waits for its model server, joins, follows the master.

### 10.2 Master and standby failover (SRS FR-42, NFR-19; `docs/HA.md`)

Two laptops can both serve the app; etcd decides which does.

- **Election** (`cluster/coord.py`): the node that creates the key `/fstlegal/leader` with a 15 s lease
  is master and renews it every 3 s. If it cannot renew for 70% of the lease it stops serving by itself.
  etcd is reached through its JSON gateway with httpx, so no extra Python package.
- **Replication** (`cluster/replica.py`): the master serves a consistent copy of its case store and
  device list at `/replica/<name>` (admin token); the standby fetches it every 5 s and swaps it in only
  when it changed.
- **Supervisor** (`scripts/ha_node.py`, `scripts/ha.sh`): runs on every node; starts the app only while
  the node is master and stops it when the role is lost; the app exits when its supervisor dies
  (`die_with_supervisor`).
- **Safety rules found in the rehearsal:** a node may become master only after it has copied a master's
  state once (or is started with `--bootstrap`); a master address read from etcd is used only if its
  host is one of the cluster's own nodes; the standby prints why a copy failed.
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

- `pkill -f <pattern>` from a shell whose own command line contains the pattern kills that shell; use
  PIDs or a `[x]yz` pattern.
- One chat server with one slot: evaluation runs and live tests share it.
- The embedding server must run on the CPU next to the chat model on a 6 GB card.
- A hotspot can change address range when the phone changes; re-check `ip addr` and `ipconfig`, and
  re-issue device tokens for the new range.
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

1. **Provenance (decide before 18 December).** 45 FST pages fetched through rotating proxies versus the
   proposal's no-scraping statement and SRS constraint C5: exclude them from results or disclose.
2. **Revision-history dates.** The SRS and SDS list a first draft in "2026-09"; the repository's first
   SRS commit is 21 November 2026. Keep "2026-09" only if the proposal included an SRS draft.
3. **Nothing from 14 and 15 December is committed or pushed** (entities, failover, documents). The
   working branch is `testing/mideval-ui`; `main` holds only datasets and is 88 commits behind. The
   Windows laptop's clone shows about 162 modified files from line endings; do not merge from it.
4. **Secrets in chat.** Device tokens and the admin secret were shown in a chat session; revoke
   `laptop-2b` and choose a new admin secret after the demo.
5. **Windows clock** is not synchronised; run `Start-Service w32time; w32tm /resync` in an
   Administrator PowerShell before the demo.
6. **No lawyer has graded the answers**; the scores measure provisions cited, not usefulness.
7. **Entity accuracy** on tribunal text is unchecked; respondents and cited courts are weak.
8. **Two laptops** cannot prove fault tolerance; see 10.3.
9. **Mid-defence materials** were checked in LibreOffice, not PowerPoint; open the deck once on the
   presentation machine.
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

