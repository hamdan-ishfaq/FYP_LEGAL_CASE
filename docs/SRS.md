# Software Requirements Specification

## Revision History

| Name | Date | Reason for changes | Version |
|---|---|---|---|
| Project team | 2026-09 | First draft | 1.0 |
| Project team | 2026-12-11 | Router revised, structured RLM, case workflow, judgment structure | 1.1 |
| Project team | 2026-12-12 | Browser app and its security requirements | 1.2 |
| Project team | 2026-12-13 | Target deployment, deep research mode and search plan | 1.3 |
| Project team | 2026-12-14 | Restructured to the SEECS template; named-entity extraction and entity links (FR-48, FR-49); points and principles; upload, reminders, claim check; status updated | 1.4 |
| Project team | 2026-12-15 | Master and standby failover built and rehearsed on two laptops (FR-42, NFR-19) | 1.5 |

## 1. Introduction

### 1.1 Purpose
This document states what the **FST Case-Preparation Assistant**, version 1.4 (mid-term), must do and how well. It covers the whole system: the corpus and knowledge graph, retrieval and reasoning, the case workflow, the worker cluster and the application. The design (SDS) and the tests (Test Plan) trace back to the requirement numbers given here.

### 1.2 Document Conventions
- Functional requirements are numbered **FR-n** and non-functional ones **NFR-n** (the template's REQ-n). Numbers are stable across versions, so a number is never reused.
- **Priority:** M must (the system does not meet its purpose without it), S should, C could. Each requirement carries its own priority.
- **Status:** *Done* (built and tested), *Partly* (the gap is stated), *FYDP-II* (designed, not built).
- D-n refers to an entry in the decision record (`docs/DECISIONS.md`).

### 1.3 Intended Audience and Reading Suggestions

| Reader | Read |
|---|---|
| Evaluation committee | Sections 1, 2, 4 and the status column; Appendix B |
| Advisors | All, especially 4 and 5 |
| Developers | 3, 4, 5, then the SDS |
| Lawyers | 2.2, 2.3 and the stimulus/response sequences in section 4 |

### 1.4 Product Scope
Lawyers preparing appeals before the Federal Service Tribunal (FST) of Pakistan spend much of their time finding the governing provisions, locating comparable judgments, anticipating the department's arguments and keeping track of what the bench asked at the last hearing. The system does this research for them on their own computers, with no internet, and ties every statement to a judgment or statute section they can open. It serves small firms first.

Out of scope: courts other than the FST (their judgments are used only as precedents), filing documents with the Tribunal, Urdu-language judgments, and any use of the internet while the system runs.

### 1.5 References
1. FYDP proposal, "Secure, Offline AI System for Legal Research & Workflow Support in Judicial Environments", SEECS, NUST.
2. A. Zhang, T. Kraska and O. Khattab, *Recursive Language Models*, arXiv:2512.24601, 2025.
3. D. Wang, *Reproducing Recursive Language Models*, arXiv:2603.02615, 2026.
4. *Annotated Pakistan Supreme Court Civil Appeal Judgments Dataset for Legal Named Entity Recognition*, Zenodo, record 21671415, CC BY 4.0.
5. Project documents: System Design Specification 1.4, Test Plan, Literature Review, Decisions (`docs/`).

## 2. Overall Description

### 2.1 Product Perspective
A new, self-contained system installed on the lawyers' own machines; it replaces manual search of law reports and notes kept in diaries. No cloud service is used. One laptop, the **hub**, runs the application and holds all case data. Other laptops, **workers**, only add model capacity.

![Figure: Context diagram](figures/context.png)

**Target deployment at a client** (FYDP-II): a small cluster on the office network with a master node that serves the app and holds the encrypted case store, a standby that takes over if it fails, workers that run the model on the public corpus only, and lawyers connecting by phone or browser over office Wi-Fi or VPN.

### 2.2 Product Functions
- Build a corpus of judgments and statutes and a knowledge graph linking them.
- Split each judgment into sections; find each side's arguments, the points for determination, the principles stated and how cited cases were treated.
- Extract named entities from the judgment text and link them into the graph.
- Answer a lawyer's question, with case papers, as a brief whose every claim cites a source.
- Track the lawyer's cases, hearings and the judge's remarks; remind them before a hearing; generate an analysis of the remarks.
- Share model calls among trusted laptops on the office network.

### 2.3 User Classes and Characteristics

| User class | Characteristics and needs | Importance |
|---|---|---|
| Lawyer | Daily user; knows service law, not computing. Asks questions, uploads papers, records hearings, checks sources. | Primary |
| Administrator (hub owner) | Occasional; sets up the hub, adds and removes worker laptops, rebuilds the corpus. In a small firm, one of the lawyers. | Secondary |
| Examiner / researcher | Reproduces the evaluation from the repository. | Secondary |

### 2.4 Operating Environment
- Hub and workers: laptops with Linux or Windows 11, Python 3.11 or later. Reference machine: Intel i5 (13th generation), 16 GB RAM, NVIDIA RTX 4050 with 6 GB.
- Model runtime: llama.cpp `llama-server`, a pinned build (D-002). Models: Qwen3-8B (4-bit) and Qwen3-Embedding-0.6B.
- Storage: SQLite files. Network: one LAN; no internet at run time.
- Client: a current web browser on the hub.

### 2.5 Design and Implementation Constraints
- C1: Fully offline at run time; no email, messaging or cloud APIs.
- C2: Statute text comes from official sources, with the edition recorded.
- C3: The same open-weight model on every node.
- C4: The chat model must fit a 6 GB GPU.
- C5: Judgments are collected only within the terms of their sources; client case files never enter the public corpus.

### 2.6 User Documentation
`README.md` (installation and commands), `docs/DEMO.md` (starting the whole system and a demonstration script), a recorded walk-through (`docs/demo/mvp_demo.mp4`), and hints in the application itself.

### 2.7 Assumptions and Dependencies
- Judgments are supplied by the project's collection step as SQLite databases.
- All nodes are on one local network, and the hub can open one inbound port.
- Named-entity extraction depends on the annotated dataset of reference 4 (Supreme Court judgments); its accuracy on other courts is assumed similar but measured only against structured record fields.
- The lawyer checks every brief against its sources; the system assists and does not decide.

## 3. External Interface Requirements

### 3.1 User Interfaces
A browser application with four pages, reached from a side bar: **Research**, **My cases**, **Cluster**, **Results**. A cited judgment opens in a side panel. Long model work runs in the background with its progress shown, and the page stays usable. Errors are shown next to the control that caused them, in plain words. The interface must work without any outside resource (fonts are bundled), be usable with the keyboard, and label every input. Screen images are in SDS section 6.

### 3.2 Hardware Interfaces
An NVIDIA GPU with at least 6 GB for the chat model on the hub (a 4 GB card can serve as a worker with partial offload); the CPU for embeddings; a wired or Wi-Fi network interface for workers. No other devices.

### 3.3 Software Interfaces

| Component | Version | Used for |
|---|---|---|
| llama.cpp `llama-server` | b12588 | Chat completions constrained to a JSON schema; embeddings (OpenAI-style HTTP) |
| SQLite with FTS5 | bundled | Corpus, entities, structure, cases, device registry |
| PyMuPDF | 1.24 or later | Reading statute PDFs and uploaded PDF papers |
| NetworkX | 3 or later | The knowledge graph in memory |
| PyTorch and Transformers | 2.9 / 4.50 or later | Training and running the entity model (build time only) |
| FastAPI and Uvicorn | current | Web application and hub API |

### 3.4 Communications Interfaces
- Browser to application: HTTP on 127.0.0.1:8501 only; JSON bodies; requests from other origins or host names are refused.
- Worker to hub: HTTP with JSON on one port (8000), each request carrying the device's token; the worker connects outwards. TLS is FYDP-II (NFR-17).
- Application to model server: HTTP on the same laptop (ports 8080 and 8081).

## 4. System Features

### 4.1 Corpus and knowledge graph

#### 4.1.1 Description and Priority
High. Turns the collected judgments and official statute texts into clean, linked records that everything else reads.

#### 4.1.2 Stimulus/Response Sequences
The administrator runs the build command → the system reads the case databases and statute PDFs, checks and repairs each record, writes the corpus and the graph edges, and prints a quality report of what was kept, dropped and repaired.

#### 4.1.3 Functional Requirements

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

### 4.2 Judgment structure and named entities

#### 4.2.1 Description and Priority
High (proposal objectives 2 and 3). Each judgment is split into parts, its arguments and treatment of earlier cases are labelled, and the people, organisations, places, numbers and legal references in its text are extracted by a model trained for Pakistani judgments.

#### 4.2.2 Stimulus/Response Sequences
The administrator runs the structure and entity commands after a build → the system writes, for every judgment, its sections, arguments, points, principles, treatments and entities, each with the sentence it came from. The lawyer opens a cited judgment → the panel shows them.

#### 4.2.3 Functional Requirements

| ID | Requirement | Pri. | Status |
|---|---|---|---|
| FR-38 | Record each judgment's sections (facts, arguments, reasons, decision), each side's arguments, the points for determination, the principles the court states, and for every case cited whether it was followed, distinguished, not followed or cited by counsel, keeping the sentence behind each label (D-013). | M | Done (rule-based) |
| FR-48 | Extract named entities (parties, respondents, people, organisations, places, case numbers, courts, legal references, cases cited, dates, amounts, FIR numbers) from every judgment with a trained model, keeping the context sentence, and report precision, recall and F1 on held-out annotated judgments (D-014). | M | Done: F1 0.80 on Supreme Court test judgments; not yet hand-checked on tribunal text |
| FR-49 | Add the entities to the knowledge graph as nodes and edges distinct from those of structured fields, show them with each judgment, and use them in ranking only as far as measurement shows a gain. | M | Done: nodes, edges and display; ranking does not use them, since measurement showed no gain |

### 4.3 Retrieval and cited answers

#### 4.3.1 Description and Priority
High. The lawyer's main function: a question, optionally with case papers, gives a brief with sources.

#### 4.3.2 Stimulus/Response Sequences
1. The lawyer types a question (numbering its parts if several), optionally pastes or uploads papers, and presses Research.
2. The system chooses a route, retrieves, calls the model and removes claims whose sources were not retrieved.
3. The brief appears with its sources; each cited judgment shows how later judgments treated it, and opens with its graph links, arguments and entities.
4. If nothing retrieved supports an answer, the system says so.

#### 4.3.3 Functional Requirements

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

### 4.4 Cases, hearings and reminders

#### 4.4.1 Description and Priority
High (proposal objective 5).

#### 4.4.2 Stimulus/Response Sequences
1. The lawyer adds a case, its papers (typed or uploaded) and the next hearing date.
2. From the chosen number of days before the hearing, the app shows a reminder.
3. After the hearing the lawyer enters the judge's remarks and the next date, then presses Generate analysis → the system researches the remarks and saves a cited document with the case.

#### 4.4.3 Functional Requirements

| ID | Requirement | Pri. | Status |
|---|---|---|---|
| FR-27 | Accept PDF, DOCX and text uploads of case papers and extract their text on the laptop, with OCR for scans. | M | Partly: no OCR; a scan is reported as having no text |
| FR-30 | Record for each hearing its date, the judge's remarks, the bench, the directions by type and the lawyer's assessment. | M | Partly: date and remarks |
| FR-31 | Let the lawyer set how many days before a hearing the reminder appears, per case. | M | Done |
| FR-32 | Run research for each research-type direction when the cluster is idle. | S | FYDP-II |
| FR-33 | Show the reminder in the app when due, with notes and finished research. | M | Partly: the reminder and a link to the case |
| FR-39 | Generate an analysis document from the judge's remarks: remarks verbatim, cited brief, next date, sources. | M | Done |

### 4.5 Shared model capacity (cluster)

#### 4.5.1 Description and Priority
High (proposal objective 4). Several laptops take independent model calls from one queue.

#### 4.5.2 Stimulus/Response Sequences
The administrator adds a device and gets a token → the laptop starts its worker with it → jobs run on it; if it goes silent or is revoked, its jobs return to the queue.

#### 4.5.3 Functional Requirements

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

### 4.6 Users and access

#### 4.6.1 Description and Priority
High for a shared office; FYDP-II. The mid-term system serves one user on the hub.

#### 4.6.2 Stimulus/Response Sequences
A lawyer signs in on a phone or browser → sees only their own cases and those shared with them.

#### 4.6.3 Functional Requirements

| ID | Requirement | Pri. | Status |
|---|---|---|---|
| FR-25 | Authenticate users with administrator and lawyer roles. | M | FYDP-II |
| FR-26 | Restrict every case, document and run to its owner and those it is shared with, in the data layer. | M | FYDP-II |
| FR-29 | Keep an audit log of sign-ins, uploads and runs. | S | FYDP-II |
| FR-40 | Provide a browser app with Research, Cases, Cluster and Results pages; long calls run as background tasks. | M | Done |
| FR-43 | Provide a mobile app for cases, hearings, analyses and research. | S | FYDP-II |
| FR-44 | Keep public data (judgments, statutes) apart from a case's internal data, which never answers another user's question. | M | Partly: separate stores |
| FR-45 | Let a user sign out a device, and the administrator disable a user at once. | M | FYDP-II |

## 5. Other Nonfunctional Requirements

### 5.1 Performance Requirements

| ID | Requirement | Measured on the reference laptop |
|---|---|---|
| NFR-3 | Graph-augmented retrieval beats keyword-only retrieval and a popularity control on the leave-one-out set. | Met: recall@10 0.677 to 0.685 against 0.239 |
| NFR-4 | Adding a worker reduces the mean time per long run. | To be measured on two laptops |
| NFR-6 | The default model is the best tested candidate that fits 6 GB. | Qwen3-8B Q4_K_M |

Correctness takes priority over speed. A single question takes about 50 to 60 seconds and a long case file about 95 to 140 seconds; there is no hard time limit beyond the run budget.

### 5.2 Safety Requirements
The output is research help, not legal advice. Every claim must show its source (NFR-1); unsupported claims are removed or marked; a changed law is flagged with its date; if nothing supports an answer the system must say so.

| ID | Requirement |
|---|---|
| NFR-1 | No citation in a brief points outside the corpus (target 100%). |
| NFR-2 | The share of claims not supported by their source is lower than for the model alone. |

### 5.3 Security Requirements

| ID | Requirement | Status |
|---|---|---|
| NFR-7 | No private data leaves the hub except the text of one job sent to a trusted worker, which stores none of it. | Done |
| NFR-8 | A user cannot reach another user's case through any endpoint. | FYDP-II |
| NFR-9 | Model-written code runs in a separate process without network or file access, with limits. | Done |
| NFR-10 | Text in uploaded papers cannot change which data the tools reach. | Done |
| NFR-16 | The app listens only on 127.0.0.1, checks host and origin, sends a strict Content-Security-Policy, loads nothing from outside and shows model output as text only. | Done |
| NFR-17 | Every connection between machines uses TLS from the organisation's own certificate authority. | FYDP-II |
| NFR-18 | The case store, its copy and backups are encrypted; workers hold no case data at rest. | FYDP-II |

### 5.4 Software Quality Attributes

| ID | Attribute | Requirement |
|---|---|---|
| NFR-5 | Modifiability | Changing the model changes only configuration. |
| NFR-11 | Reliability | Losing a worker does not lose the run. |
| NFR-12 | Reproducibility | Every reported figure is regenerated by one documented command. |
| NFR-13 | Usability | Adding a worker takes at most two steps. |
| NFR-14 | Portability | The system runs with no internet connection. |
| NFR-15 | Maintainability | Code passes lint and unit tests on every push. |
| NFR-19 | Availability | After the master fails, service resumes on the standby within 60 seconds. Measured on two laptops: 16 to 18 seconds after a crash, about 1 second after a clean stop; the demonstration is not yet repeated at client scale. |

### 5.5 Business Rules
- Only the lawyer who owns a case, and those it is shared with, may see it; the administrator has no access by default.
- Only devices added by the administrator may take jobs.
- A judgment's own text is never altered; labels and entities are stored apart with their evidence.
- A published judgment may enter the public corpus; a client's papers never do.

## 6. Other Requirements
- **Database:** SQLite; the corpus and derived stores are rebuilt by command and need no backup; the case store must be backed up.
- **Legal:** statutes keep their edition and source; the annotated entity dataset is used under CC BY 4.0 with attribution.
- **Internationalisation:** English only; Urdu is out of scope.

## Appendix A: Glossary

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

## Appendix B: To Be Determined List

| No. | Item | Needed for |
|---|---|---|
| TBD-1 | Speed-up measured on two laptops (NFR-4) | FYDP-II start |
| TBD-2 | A lawyer's review of briefs; a second reviewer of the structure labels | Objective 6 |
| TBD-3 | Entity accuracy on FST judgments by hand annotation (today: against record fields only) | FR-48 |
| TBD-4 | OCR engine for scanned papers | FR-27 |
| TBD-5 | Office authentication and certificate arrangement with the deploying office | FR-25, NFR-17 |
