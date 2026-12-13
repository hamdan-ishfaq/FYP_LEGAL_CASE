# Software Requirements Specification

**System:** FST Case-Preparation Assistant: an on-premise legal analysis tool for Federal Service Tribunal practice, using a knowledge graph and distributed recursive language models.
**Version:** 1.3 · 2026-12-13 (deep research mode and search plan, FR-46, FR-47; target deployment at the client: master and worker nodes with failover, mobile app, lawyer isolation, data classes, encryption; 1.2: browser app and its security requirements added; 1.1, 2026-12-11: router revised, structured RLM, Layer 2 MVP, judgment structure)

Related: [Literature Review](LITERATURE_REVIEW.md) · [System Design](SDS.md) · [Test Plan](TEST_PLAN.md) · [Decisions](DECISIONS.md) · [Implementation Plan](IMPLEMENTATION_PLAN.md)

---

## 1. Introduction

### 1.1 Purpose
This document states what the system must do and how well. It is the reference for the design (SDS) and for the tests (Test Plan), which trace back to the requirement IDs below.

### 1.2 Scope
Lawyers preparing Federal Service Tribunal (FST) appeals spend much of their time finding the governing provisions, locating comparable judgments, anticipating the department's arguments and tracking what the bench directed at each hearing. The system does this research for them, offline, with every statement tied to a judgment or statute section they can check. Its parts are:

- a corpus of FST judgments, the Constitution of Pakistan and the service statutes, linked into a knowledge graph;
- a question-answering pipeline that routes simple questions to a single model call and complex ones to a recursive language model (RLM);
- a job queue that spreads RLM sub-calls across laptops on the office network;
- a multi-user web application with private matters, uploaded case papers, hearing notes and reminders.

Out of scope: courts other than the FST, filing documents with the Tribunal, Urdu-language judgments, and any use of the internet at runtime.

### 1.3 Definitions

| Term | Meaning |
|---|---|
| FST | Federal Service Tribunal, established under Article 212 of the Constitution and the Service Tribunals Act 1973 |
| Judgment | A reported FST decision in the corpus |
| Statute unit | One Article, section or rule of a statute |
| Matter | A lawyer's own case being prepared |
| Brief | The system's answer: relevant law, similar cases, likely opposing arguments, arguments in favour, preparation checklist |
| RLM | Recursive Language Model (Zhang, Kraska, Khattab, 2025): a root model that works through a REPL and issues sub-calls to the model |
| Hub | The laptop running the web app, database, queue and scheduler |
| Worker | A laptop that runs the model and takes sub-calls from the hub's queue |
| Master | In the target deployment, the node that currently acts as the hub: serves the app, holds the case store, runs retrieval and routing. Any master-eligible node can take this role |
| Split route | Divides the *question*: a question with several parts is answered part by part (one job per part), then the parts are joined into one brief |
| Structured RLM | Divides the *case file*: a file too long for one call is read part by part (one job per part of the file), the issues found are searched, then one brief is written. Both create parallel jobs, but on different inputs; they can be used together |
| Public data | Published judgments and statute text: usable in every user's research |
| Internal data | A matter's papers, notes, hearing remarks and analyses: visible only to the matter's owner and those it is shared with |

### 1.4 References
Zhang et al., *Recursive Language Models*, arXiv:2512.24601; Wang, *Reproducing Recursive Language Models*, arXiv:2603.02615; full list in the Literature Review.

---

## 2. Overall description

### 2.1 Product perspective
A self-contained system installed on the lawyers' own machines. No cloud service is used. The hub laptop holds all private data. Worker laptops only add model capacity.

**Target deployment at the client (for example, the National Savings legal wing).** The organisation runs a small cluster on its office network:
- **Master node:** serves the app, holds the encrypted case store, runs graph RAG retrieval and the router, and puts model calls on the queue.
- **Worker nodes:** run the model and take jobs from the queue. They keep a copy of the public corpus but no case data.
- **Standby master:** a worker that also holds an encrypted, continuously updated copy of the case store and takes over if the master fails.
- **Lawyers:** use a mobile app (or a browser) on the office Wi-Fi or through the office VPN; phones hold no case files.

### 2.2 Users

| User | Needs |
|---|---|
| Lawyer | Ask questions about a matter, upload case papers, record hearings, receive reminders, read and check the sources behind every answer; from a phone or a browser; see only their own matters and those shared with them |
| Administrator | Create and disable user accounts, add and remove nodes, update the corpus, back up data; does not see matter content unless a matter is shared with them |
| Examiner / researcher | Reproduce the evaluation results from the repository |

### 2.3 Operating environment
- Hub and workers: Windows 11 laptops. Reference hardware: Intel i5 13th gen, 16 GB RAM, NVIDIA RTX 4050 with 6 GB VRAM.
- Lawyers use a current web browser on any machine on the same local network, or (target) the mobile app on the office Wi-Fi or office VPN.
- Model runtime: llama.cpp `llama-server` (D-002).

### 2.4 Constraints
- C1: Fully offline at runtime; no email, messaging or cloud APIs.
- C2: Only FST judgments; statute text from official sources, with the edition recorded.
- C3: One open-weight model family on every node, pinned by file hash.
- C4: The model must fit a 6 GB GPU with partial CPU offload.

### 2.5 Assumptions
- Judgments are supplied by the project's scraping and enrichment step in the existing CSV/SQLite format.
- All nodes are on one local network, and the hub can open one inbound port.

---

## 3. Functional requirements

Priority: **M** must (needed for the system to meet its purpose), **S** should, **C** could. "Phase" refers to the Implementation Plan.

### 3.1 Corpus and knowledge graph

| ID | Requirement | Priority | Phase |
|---|---|---|---|
| FR-1 | Import judgments from the cleaned dataset, keeping only those with judgment text and enrichment fields, and report rows dropped with reasons. | M | 1 |
| FR-2 | Group the different citations of one judgment into a single judgment record. | M | 1 |
| FR-3 | Detect judgments whose text is truncated, and exclude them from any statement about outcomes. | M | 1 |
| FR-4 | Extract the operative order (ruling) of each complete judgment. | M | 1 |
| FR-5 | Parse the Constitution and each service statute into units (Article, section, rule) with number, title and amendment footnotes, and record the edition used. | M | 1 |
| FR-6 | Map every free-text law reference in a judgment to a canonical act and unit, and list any that cannot be mapped. | M | 1 |
| FR-7 | Build a graph whose edges (applies, cites, decided by, has outcome, tagged, part of) each record the source field they came from. | M | 2 |
| FR-8 | Rebuild the corpus deterministically: the same sources produce the same content hash. | M | 1 |
| FR-9 | Produce a data-quality report on every build. | S | 1 |

### 3.2 Retrieval and answering

| ID | Requirement | Priority | Phase |
|---|---|---|---|
| FR-10 | Retrieve statute units and judgment passages for a question by keyword, embedding and graph search, alone or combined. | M | 2 |
| FR-11 | Produce a brief with six sections, where every claim lists the sources it rests on. | M | 4 |
| FR-12 | Remove any claim whose cited sources were not retrieved, or do not exist in the corpus. | M | 4, 6 |
| FR-13 | Check that each cited passage supports its claim; remove unsupported claims and mark partly supported ones. | M | 6 |
| FR-14 | Say so when nothing relevant is found, instead of answering from general knowledge. | M | 6 |
| FR-15 | Route each question to the pipeline measured best for it: a single call for single questions, the split route for multi-part questions, the RLM only where it has been shown to beat the single call (D-006, revised by D-010). | M | 5 |
| FR-16 | Run the RLM root model with the question and case papers held as REPL variables, with retrieval tools and sub-calls available (D-007). | M | 5 |
| FR-17 | Store the full trace of each run: route, root turns, executed code, tool calls, sub-call prompts and answers. | M | 5 |
| FR-18 | Stop a run that exceeds its step, sub-call, token or time budget, and mark the partial brief as incomplete. | S | 5 |
| FR-34 | Record the amendment history of every statute unit (what changed, by which instrument, on which date) and which sets of rules replaced others, from the official texts. | M | 1 |
| FR-35 | For each judgment cited in a brief, state which version of each provision it applied (by decision date), every later change with its date, and the later judgments that applied the new wording, or that none has; the model's view of whether the change would alter the result is shown labelled as opinion, not authority. | M | 4 |
| FR-36 | Answer a multi-part question part by part: retrieve and answer each part as its own queued job, then join the answers in one call whose claims are checked against every part's sources, and keep any part the join leaves out (D-010). | M | 5 |
| FR-37 | For long case papers, read every part of the papers in queued sub-calls, search for each issue they raise, and write the brief from the digest and the sources found (structured RLM, D-012). | S | 5 |
| FR-38 | For every judgment, record its sections (facts, arguments, reasons, decision), each side's arguments, and for every case it cites whether the court followed, distinguished or did not follow it, or which side's counsel cited it, keeping the sentence each label comes from (D-013). | M | 2 |
| FR-39 | Generate a case analysis document from the judge's remarks at a hearing: the remarks verbatim, a cited brief on the points raised, the next hearing date, and the list of sources. | M | 9 |
| FR-40 | Provide a browser app on the lawyer's laptop with four pages: Research (question, optional case papers, route, cited brief with its sources and each cited judgment's graph links, arguments and treatment), Cases (hearings, remarks, analysis), Cluster (devices and jobs by worker) and Results. Long model calls run as background tasks the page polls. | M | 8 |
| FR-46 | Offer a deep research mode for questions that can wait (hours, not seconds): read the whole case file, screen a wide pool of candidate sources, reason before writing, check every claim against its source, and repeat screening to keep only stable choices. Each step can be switched on alone, and every model call is a queued job shared by all connected workers. | S | FYDP-II |
| FR-47 | Improve search for provisions the question does not name: rerank candidates with a small local reranker model, add provisions that tribunal judgments of the same kind cite together (from the graph), and adapt the embedding model to FST judgments, all offline. | S | FYDP-II |

### 3.3 Distributed execution

| ID | Requirement | Priority | Phase |
|---|---|---|---|
| FR-19 | Queue every sub-call as a job that any connected node can claim. | M | 7 |
| FR-20 | Return a job to the queue when its node stops sending heartbeats, and fail it after a set number of attempts. | M | 7 |
| FR-21 | Add a worker laptop from the web interface with a one-time pairing code, with no command-line steps. | M | 7 |
| FR-22 | Refuse jobs on a worker whose model hash or corpus version differs from the hub's, and update its corpus copy from the hub. | M | 7 |
| FR-23 | Show each worker's status, current job and throughput on a cluster page. | S | 7 |
| FR-24 | Run interactive questions before background research jobs. | S | 7 |
| FR-41 | Give each node one role: the master serves the app, holds the case store, runs retrieval and routing; workers run model jobs only. Every node keeps a copy of the public corpus at the same version. | M | 7 |
| FR-42 | Elect one master among the master-eligible nodes over the office network, with no internet. If the master stops responding, a standby with a current copy of the case store takes over, and clients and workers reconnect to it without being reconfigured. | S | 7 |

### 3.4 Users, matters and documents

| ID | Requirement | Priority | Phase |
|---|---|---|---|
| FR-25 | Authenticate users, with administrator and lawyer roles. | M | 8 |
| FR-26 | Restrict every matter, document, note, run and reminder to its owner (and anyone the owner shares it with), enforced in the data-access layer. | M | 8 |
| FR-27 | Accept PDF, DOCX and image uploads of case papers, and extract their text offline (with OCR for scans). | M | 8 |
| FR-28 | Show the brief with each source openable at the cited paragraph or section. | M | 8 |
| FR-29 | Keep an audit log of logins, uploads and runs. | S | 8 |
| FR-43 | Provide a mobile app in which a lawyer signs in, sees their own matters, hearings and analysis documents, runs research and records hearing remarks. | S | 8 |
| FR-44 | Keep two classes of data apart. Public data (published judgments, statutes) is used in everyone's research. Internal data of a matter (papers, notes, remarks, analyses, research runs) is used only in that matter, for its owner and those it is shared with, and never to answer another user's question. When a matter ends, its internal data stays internal; only the judgment, once published, enters the public corpus. | M | 8 |
| FR-45 | Let a user see and sign out their active devices, and let the administrator disable a user or a device at once. | M | 8 |

### 3.5 Hearing notes and reminders

| ID | Requirement | Priority | Phase |
|---|---|---|---|
| FR-30 | Record, for each hearing, the date, next date, bench, the directions given (with a type), the judge's remarks, and the lawyer's own assessment. | M | 9 |
| FR-31 | Let the lawyer set how many days before a hearing the reminder appears, per matter. | M | 9 |
| FR-32 | Turn each research-type direction into a background run that executes when the cluster is idle. | M | 9 |
| FR-33 | Show the reminder in the app on the due day, with the directions, the lawyer's notes and the finished research attached; raise unfinished research to normal priority. | M | 9 |

---

## 4. Non-functional requirements

| ID | Category | Requirement | How it is measured |
|---|---|---|---|
| NFR-1 | Correctness | No citation in a brief points at a judgment or statute unit outside the corpus. | Citation existence rate on the gold sets: target 100% |
| NFR-2 | Correctness | The share of claims not supported by their cited source is lower for the full system than for the baseline. | Unsupported-claim rate, baseline vs RLM + verification (H1) |
| NFR-3 | Retrieval | Graph-augmented retrieval beats keyword-only retrieval and a popularity control on the leave-one-out set at full corpus size. | Recall@k, nDCG@10 (H1) |
| NFR-4 | Scalability | Adding a worker laptop reduces mean time per RLM run on the same question set. | Speed-up from 1 to 2 nodes, with a one-node two-slot control (H2) |
| NFR-5 | Portability of the model | Swapping the model for a larger one changes only configuration. | Same pipeline run with a larger model (H3) |
| NFR-6 | Model choice | The default model is the best of the tested candidates that fit 6 GB VRAM. | Model and quantization sweep (H4) |
| NFR-7 | Privacy | No private data leaves the hub except the text of a single job sent to a worker; workers store none of it. | Inspection test of worker storage after jobs |
| NFR-8 | Isolation | A user cannot read, search or run against another user's matter through any endpoint. | Automated access tests on every endpoint |
| NFR-9 | Security | Model-written REPL code runs in a separate process with no network or file access and with time and output limits. | Sandbox escape tests |
| NFR-10 | Robustness | Uploaded text cannot change which data the tools can reach. | Prompt-injection test documents |
| NFR-11 | Reliability | Losing a worker mid-run does not lose the run. | Disconnect test during a run |
| NFR-12 | Reproducibility | Every reported metric can be regenerated with one documented command from the repository. | Commands listed in each report |
| NFR-13 | Usability | Adding a worker takes at most two steps in the interface. | Usability walkthrough |
| NFR-14 | Offline | The system runs with the network cable unplugged from the internet (LAN only). | Offline end-to-end test |
| NFR-15 | Maintainability | Code passes lint and unit tests on every push. | CI status |
| NFR-16 | Security | The browser app listens only on 127.0.0.1, answers only to its own host name (no DNS rebinding), accepts state-changing requests only as JSON from its own origin, sends a strict Content-Security-Policy with frame and sniffing protections, loads no outside resources, and shows model output only as text. | `tests/test_webapp.py`; header review |
| NFR-17 | Encryption in transit | Every connection (app, mobile app, master to worker, replication) uses TLS with a certificate from the organisation's own offline certificate authority. | Packet capture shows no plain-text traffic |
| NFR-18 | Encryption at rest | The case store, its standby copy and every backup are encrypted; nodes that are not master-eligible hold no case data at rest; phones keep no case files after sign-out. | Inspection of each node's disk and of the phone after sign-out |
| NFR-19 | Availability | After the master fails, service resumes on the standby within 60 seconds and loses at most the last few seconds of edits. | Failover test: power off the master during use |

Latency is not a requirement beyond completing within the run budget: correctness takes priority over speed (C4).

---

## 5. Use cases

**UC-1 Ask about a matter.** The lawyer opens a matter, types a question and submits. The system routes the question, runs retrieval and the model, verifies the citations and shows the brief with sources and the run trace. *Covers FR-10 to FR-18, FR-28.*

**UC-2 Upload case papers.** The lawyer uploads the appeal, the impugned order and the inquiry report. The system extracts the text and makes it available to questions on that matter only. *FR-26, FR-27.*

**UC-3 Record a hearing.** After a hearing, the lawyer fills the hearing form, including the bench's directions and their own assessment, and sets the reminder lead time. The system queues background research for research-type directions. *FR-30 to FR-32.*

**UC-4 Receive a reminder.** On the due day, the reminder appears with the directions and finished research. *FR-33.*

**UC-5 Add a worker.** The administrator opens Cluster → Add worker and gets a pairing code. On the new laptop, the installer asks for the hub address and code. The worker checks its model and corpus versions and starts taking jobs. *FR-21 to FR-23.*

**UC-6 Update the corpus.** The administrator imports a new batch of judgments and rebuilds the corpus. Workers update automatically before taking new jobs. *FR-1 to FR-9, FR-22.*

---

## 6. Requirement status at mid-term (2026-12-11)

Measured results are in `reports/mideval_status.md`; each report gives the command that reproduces it.

| Requirement | Status |
|---|---|
| FR-1 to FR-9, FR-34 | Implemented and tested: 24,113 judgments (FST 2,176, referred 1,907, Supreme Court 20,030), 473 statute units, 453 amendments; quality report on every build |
| FR-10 | Implemented and measured: BM25, dense (Qwen3-Embedding-0.6B), fusion and graph; 2,000-query leave-one-out evaluation (`reports/retrieval_tuning.md`) |
| FR-11, FR-12, FR-35 | Implemented; measured live on 100 random FST judgments and 100 long case files |
| FR-13, FR-14 | Not yet: the passage-level support check (verifier) is FYDP-II work; FR-12's source check is in place |
| FR-15, FR-36 | Implemented and tested (router, split route); measured on multi-part questions from FST headnotes |
| FR-16 to FR-18 | Implemented (free-form RLM); kept behind a flag after measuring below the single call (D-010) |
| FR-37 | Implemented and measured on 100 long case files (D-012) |
| FR-38 | Implemented (rule-based, D-013): 98% of FST citations located; arguments found in 1,665 of 2,176 FST judgments |
| FR-19, FR-20, FR-24 | Implemented and tested: job queue with leases, retries, priorities; hub over HTTP with trusted devices; reassignment when a device leaves |
| FR-21, FR-23 | Partly: devices are added with a token from the command line (not yet a pairing code in the interface); the app's Cluster tab lists devices and which worker ran each job |
| FR-22 | Not yet: workers are expected to run the same model files (fetched from the same pinned list) |
| FR-25, FR-26, FR-29 | Not yet: the app runs for one user on the hub (`127.0.0.1`); designed in SDS 1.4, 2.5 and 5 |
| FR-46, FR-47 | FYDP-II. Deep research mode built as an experiment (`fstlegal/rlm/deep.py`) and measured step by step on 30 long case files: more model time on the 8B model did not raise recall (`reports/deep_research.md`), so better search (FR-47) comes first; search ceiling measured: the top 48 candidates hold 0.79 of the correct provisions |
| FR-41 to FR-45, NFR-17 to NFR-19 | Designed (SDS 1.4, 2.5, 5); FYDP-II. Today the hub already plays the master role and workers run model jobs only |
| FR-27 | Partly: case papers as pasted text or .txt upload; PDF/DOCX/OCR not yet |
| FR-28 | Implemented in the app: each source opens with its text; a cited judgment shows its graph links, arguments and later treatment |
| FR-30, FR-39 | MVP implemented: hearings with dates and the judge's remarks, next and previous hearing per case, 7-day view, analysis document from the remarks (bench, directions types and lawyer's assessment fields not yet) |
| FR-31 to FR-33 | Not yet: reminders and background research |
| NFR-1, NFR-12, NFR-15 | In place (citation existence 100% in every run, documented commands, CI) |
| NFR-3 | Met: graph-augmented retrieval beats keyword-only retrieval and the popularity control at full corpus size |
| NFR-4, NFR-11 | Reassignment tested in code and in a one-laptop rehearsal through the hub; two-laptop measurement pending |
