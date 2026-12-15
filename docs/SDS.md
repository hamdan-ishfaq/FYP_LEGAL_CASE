# Software Design Specification

## Revision History

| Name | Date | Reason for changes | Version |
|---|---|---|---|
| Project team | 2026-09 | Target design | 1.0 |
| Project team | 2026-12-11 | Built design recorded | 1.1 |
| Project team | 2026-12-12 | Browser app | 1.2 |
| Project team | 2026-12-13 | Target deployment, failover, lawyer isolation, data classes | 1.3 |
| Project team | 2026-12-14 | Restructured to the SEECS template with design models and data dictionary; named-entity extraction and entity graph; points and principles; upload, reminders, claim check | 1.4 |
| Project team | 2026-12-15 | Master and standby failover on etcd, replication of the case store, workers that follow the master; rehearsed on two laptops | 1.5 |

## Application Evaluation History

| Comments (by committee) | Action taken |
|---|---|
| Who is this for? | Small law firms taking service appeals to the FST; see SRS 1.4 and 2.3 and the presentation. |
| Aren't these cases public anyway? | The judgment is published, the appeal file is not (Service Tribunals Act 1973 s.5(2); Procedure Rules 1974 r.21, r.27). The system reads the appeal file and the lawyer's notes, which stay on the firm's computers. |
| Why not upload the files to an online AI model? | Privilege (Qanun-e-Shahadat Order 1984, Art. 9), government data rules and the 2026 guidelines on AI in judicial institutions; the whole system runs offline. |
| Would this work on three PCs? | Job queue, trusted devices and reassignment built and tested. Run on two real laptops: a two-part question was split between them, and the standby took over as master 16 to 18 seconds after the master was killed (3.1, 4.6, docs/HA.md). The second laptop has a 4 GB card, so the run was slower, not faster; a third PC for etcd is the design target. |
| Why use an RLM, and where does it help? | Measured: it helps on long case files read in parts, not on short questions; a router uses it only for long files (4.5). |
| What security features does it have? | Hashed device tokens bound to an address range, job leases, local-only app with host and origin checks, strict content policy, citation check (4.7); logins, TLS and encryption listed as FYDP-II. |
| Objectives 2 and 3: named-entity extraction isn't mentioned anywhere in what you built. The graph is built from structured fields, not extracted entities. | A named-entity model was trained on annotated Pakistani judgments, run over the corpus and measured; its entities are nodes and edges in the knowledge graph, kept apart from the field edges, shown with each judgment, and tested as retrieval signals (4.3, 4.4, 5; SRS FR-48, FR-49). |

## 1. Introduction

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

## 2. Design Methodology and Software Process Model

**Methodology: object-oriented, with pipelines of plain functions for data.** The long-running parts have state and interchangeable implementations: a `Retriever`, a `Router`, a `JobQueue`, a `Worker` and its remote form, a `CaseStore`. These are classes. The corpus build and entity extraction are one-way transformations of records, written as functions over dataclasses, where a class would only add ceremony.

**Process model: incremental and iterative, measured.** Each increment (corpus, graph, retrieval, brief, router, RLM, workflow, cluster, entities) produces a working system and a measurement on the same test set; the next increment is chosen from the result. This suits a project whose main risk is whether a technique works on an 8-billion-parameter model on one laptop: the free-form RLM, for example, was built, measured below a single call, and replaced by the structured RLM. A waterfall plan would have fixed that choice before any evidence existed.

## 3. System Overview

The corpus and knowledge graph are built once, offline, from the collected judgments and official statute texts. At run time the lawyer's question, with any case papers, is routed to one of three paths; each retrieves from the graph, calls the local model and removes claims that cite nothing retrieved. Cases, hearings and the judge's remarks are stored on the hub, and independent model calls are queued so that trusted laptops can take them.

### 3.1 Architectural Design

**Pattern: layered architecture, with a broker (job queue) between the reasoning layer and the model workers.** Each layer calls only the one below. The broker lets the number of model machines change without changing any caller.

![Figure: Layered architecture](figures/architecture.png)

![Figure: Deployment as built](figures/deployment.png)

![Figure: Target deployment at the client (FYDP-II)](figures/target_deployment.png)

In the target deployment only the master runs retrieval, because retrieval needs the case store and applies the access rules; workers receive finished prompts and return text. Three nodes run etcd: the master holds a lease, and if it stops renewing it, the standby takes over with a continuously copied, encrypted case store (SRS FR-42, NFR-19).

**Failover as built (FYDP-I, docs/HA.md).** `fstlegal/cluster/coord.py` runs the election: the node that creates the key `/fstlegal/leader` with a 15-second lease is master and renews it every 3 seconds; if it cannot renew for 70% of the lease it stops serving by itself, and its app exits when its supervisor (`scripts/ha_node.py`) dies. `replica.py` copies the case store and device list from the master every 5 seconds through an admin-token route; a node may become master only after it has copied once (or is started with `--bootstrap`). Workers (`remote_worker --etcd`) follow the master and accept only an address belonging to a cluster node. With two laptops, three etcd members run, two of them on the standby laptop, so the master laptop can fail and the majority remains; if the standby laptop fails instead, the master gives up its role. The copy travels as plain HTTP and the case store is not yet encrypted.

## 4. Design Models

### 4.1 Use cases

![Figure: Use case diagram](figures/use_cases.png)

### 4.2 Data flow

![Figure: Context diagram (DFD level 0)](figures/context.png)

![Figure: Data flow diagram, level 1](figures/dfd1.png)

### 4.3 Corpus, structure and named entities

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

### 4.4 Knowledge graph and retrieval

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

### 4.5 Reasoning

![Figure: Activity diagram: routing and answering a question](figures/activity_route.png)

![Figure: Sequence diagram: a multi-part question](figures/seq_research.png)

- **One call:** 8 statute units and 4 judgments, labelled, and a JSON schema that forces a `sources` list on every claim. Claims citing no retrieved source are removed. Case papers are inside a block marked as data.
- **Split route:** up to 4 parts, one queued job each; a join call sees only the parts' claims; a part the join leaves out keeps its own.
- **Structured RLM:** papers in parts of 7,000 characters (at most 12), one job each returning facts, issues and provisions; the three most repeated issues are searched; one call writes the brief.
- **Claim check (optional):** each claim is sent with its cited sources to the model, which answers supported, partly or not; unsupported claims are removed.

### 4.6 Case workflow and cluster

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

### 4.7 Security design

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

### 4.8 Class diagram

![Figure: Class diagram](figures/classes.png)

### 4.9 Traceability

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

## 5. Data Design

Public data is in `data/build/`: `corpus.db` (judgments, statutes, chunks, field edges), `structure.db` and `entities.db`, the last two derived from the first and tied to its content hash. Private data is in `data/workflow/cases.db` and `data/cluster/registry.db` on the hub only. The job queue is in the hub's memory. Embedding vectors are cached in `.npz` files keyed by corpus hash and model.

![Figure: Entity-relationship diagram](figures/erd.png)

Model files are pinned by revision in `config/runtime.toml`: Qwen3-8B Q4_K_M (Apache-2.0) for answering, Qwen3-Embedding-0.6B for search, run by llama.cpp; the entity model is RoBERTa-base fine-tuned locally.

### 5.1 Data Dictionary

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

## 6. User Interface Design

One page with a side bar for its four parts: **Research** (question and case papers in, cited brief out, sources beside it), **My cases** (reminders, the week's hearings, each case with its hearings and remarks), **Cluster** (devices and which worker ran each job) and **Results** (the measured tables). A cited judgment opens in a side panel over any page. The design uses bundled fonts and plain JavaScript so that it works with no network.

### 6.1 Screen Images

![Figure: Research: a question and its cited brief](figures/screen_research.png)

![Figure: A cited judgment: provisions, points and principles](figures/screen_judgment.png)

![Figure: A cited judgment: named entities found in its text](figures/screen_entities.png)

![Figure: My cases: reminder, the week's hearings and every case](figures/screen_cases.png)

![Figure: A case: hearings, the judge's remarks and the generated analysis](figures/screen_case.png)

![Figure: Cluster: trusted devices and jobs by worker](figures/screen_cluster.png)

![Figure: Results: the measured tables, including entity scores](figures/screen_results.png)

### 6.2 Screen Objects and Actions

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
