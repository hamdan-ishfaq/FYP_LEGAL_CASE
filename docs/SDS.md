# System Design Specification

**System:** FST Case-Preparation Assistant
**Version:** 1.3 · 2026-12-13 (target deployment at the client with failover, mobile app, lawyer isolation and data classes; 1.2: browser app recorded; 1.1, 2026-12-11: built design recorded; the rest of the document is the target design)

Requirements are in the [SRS](SRS.md). Design choices and the options compared are in [DECISIONS.md](DECISIONS.md) (D-001 to D-007).

---

## 1. Architecture

### 1.1 Deployment view (D-001)

```
                Lawyer browsers (LAN)
                        │ HTTPS
┌───────────────────────▼──────────────────────────────────────────┐
│ HUB                                                              │
│  Web API (FastAPI) ── Auth/tenancy ── Scheduler (reminders)      │
│  Router ── Baseline pipeline ── RLM orchestrator ── Verifier     │
│  Job queue + leases (SQLite) ── Worker registry ── Pairing       │
│  private.db (users, matters, papers, notes, runs, jobs)          │
│  corpus.db (judgments, statutes, chunks, edges, FTS5)            │
│  Local worker ── llama-server (chat model) + llama-server (embed)│
└────────────▲─────────────────────────────▲───────────────────────┘
             │ outbound HTTP (claim/heartbeat/result)
     ┌───────┴────────┐            ┌───────┴────────┐
     │ WORKER         │    ...     │ WORKER         │
     │ worker agent   │            │ worker agent   │
     │ corpus.db copy │            │ corpus.db copy │
     │ llama-server   │            │ llama-server   │
     └────────────────┘            └────────────────┘
```

- The hub is the only process that writes to either database.
- Workers make outbound connections only. The hub needs one inbound port.
- `corpus.db` is public data and is copied to workers. `private.db` never leaves the hub.

### 1.1a Target deployment at the client (FYDP-II)

```
      Lawyers' phones (mobile app) / browsers
                 │  office Wi-Fi or office VPN (WireGuard), TLS
                 ▼
   ┌─────────────────────────────┐   replication (TLS, encrypted)   ┌──────────────────────────┐
   │ MASTER                      │ ───────────────────────────────▶ │ STANDBY MASTER (worker)  │
   │ app API + login + access    │                                  │ copy of case store       │
   │ router, graph RAG retrieval │                                  │ public corpus copy       │
   │ job queue                   │                                  │ llama-server             │
   │ case store (encrypted)      │                                  └──────────────────────────┘
   │ public corpus copy          │◀── jobs over TLS ──┐
   └─────────────────────────────┘                    │
          ▲ coordination: etcd on 3 nodes             │
          │ (master lease, office network only) ┌─────┴────────┐ ┌──────────────┐
          └─────────────────────────────────────│ WORKER       │ │ WORKER ...   │
                                                │ corpus copy  │ │ corpus copy  │
                                                │ llama-server │ │ llama-server │
                                                └──────────────┘ └──────────────┘
```

| Node | Holds | Runs |
|---|---|---|
| Master | Case store (encrypted), public corpus | App API, login and access checks, router, graph RAG, job queue, local model worker |
| Standby master | Encrypted copy of the case store, public corpus | Model worker; takes over as master on failure |
| Worker | Public corpus only | Model jobs; keeps nothing after returning a result |
| Phone | Session token only | Mobile app; shows data, stores no case files |

**Why only the master runs graph RAG.** Retrieval needs the case store (a matter's own papers) and must apply the access rules, so it runs where those rules are enforced. Workers receive finished prompts and return text. The corpus copy on each node is there so any eligible node can become master without copying 24,000 judgments first.

**Failover (the ZooKeeper role).** Three nodes run etcd, a small coordination service that works on the office network with no internet (Raft consensus, like ZooKeeper). The master holds a lease key in etcd and renews it every few seconds. If it stops renewing, the lease expires and the standby takes the key, opens its copy of the case store and starts serving. The case store is copied continuously from the master to the standby (SQLite with Litestream over SFTP, encrypted replicas), so at most a few seconds of edits can be lost (NFR-19). Workers and the mobile app hold the list of eligible nodes and ask any of them which node is master. Three etcd members mean one node can fail without losing the vote. If the firm outgrows SQLite, PostgreSQL with Patroni (also etcd-based) is the drop-in alternative.

**Two ways work is divided (they are different).**

| | Split route | Structured RLM |
|---|---|---|
| What is divided | The question (several parts) | The case file (too long for one call) |
| One job per | Part of the question | Part of the file (7,000 characters) |
| Then | Join the part answers into one brief | Search the issues found, write one brief |
| Used when | The lawyer asks several things at once | The papers are longer than about 27,000 characters |

Both put their jobs on the same queue, so both use the workers. They can be combined: a multi-part question about a long file.

### 1.2 Request flow

**As built (2026-12-13, browser app `fstlegal/webapp.py` with `app/web/static/`, services in `fstlegal/service.py`; the earlier Streamlit app `app/streamlit_app.py` still runs):**

1. The lawyer asks a question (and pastes or uploads case papers) on the Research tab, or presses "Generate analysis" on a hearing in My cases.
2. The **router** (`fstlegal/pipeline/router.py`, D-010) picks a route: single question → baseline; numbered or several questions → split; very long papers → structured RLM when enabled (D-012).
3. **Single route:** retrieve (graph RAG), one model call, citation check.
   **Split route:** each part is retrieved and answered as a job on the queue; any worker takes it (the hub's own, or a trusted laptop through the hub); one call joins the parts; the joined brief is checked against every part's sources, and a part it leaves out keeps its own findings.
   **Structured RLM:** the papers are read part by part in queued sub-calls; graph RAG runs for the question and each issue found; one call writes the brief from the digest.
4. The brief is shown with its sources; a cited judgment shows its graph links, each side's arguments and how later judgments treated it (D-013). An analysis document is saved with the hearing.

**Target (FYDP-II):** the same flow behind authenticated users and matters (`private.db`, 2.5), with the verifier (3.6) after the citation check.

### 1.3 Module view (repository layout)

| Package | Responsibility | Status |
|---|---|---|
| `dataset/` | Scraping and enrichment; the FST, referred-case and Supreme Court databases | Built |
| `fstlegal/corpus/` | Ingesting the case databases (`cases.py`, the gate from scraped data to clean records); parsing the Constitution and statutes; law and citation normalization; chunking; building `corpus.db` | Built |
| `fstlegal/retrieval/` | Corpus access, BM25, embeddings, graph, rank fusion (`Retriever`) | Built |
| `fstlegal/llm/` | Client for `llama-server` with call logging | Built |
| `fstlegal/corpus/structure.py` | Sections, arguments by side, treatment of cited cases (D-013) → `data/build/structure.db` | Built |
| `fstlegal/pipeline/` | Baseline pipeline; router with single and split routes (D-010) | Built |
| `fstlegal/rlm/` | Free-form RLM (D-007, D-009; behind a flag) and structured RLM (D-012) | Built |
| `fstlegal/verify/` | Citation support checks (existence is checked in the pipeline) | FYDP-II |
| `fstlegal/cluster/` | Queue, leases, trusted-device registry, hub HTTP API, local and remote workers | Built |
| `fstlegal/workflow/` | Layer 2: cases, hearings, judge's remarks, analysis documents (D-011) | MVP built |
| `fstlegal/webapp.py`, `app/web/static/` | Browser app (FastAPI and one page of plain JavaScript, fonts bundled): Research, Cases, Cluster, Results; model calls run as background tasks the page polls | MVP built |
| `app/streamlit_app.py` | Earlier Streamlit app with the same four tabs | Kept |
| `fstlegal/eval/` | Retrieval evaluation, brief check (baseline, closed book, vanilla, RLMs), multi-part check | Built |

---

## 2. Data design

### 2.1 Ingestion pipeline

```
dataset/fst.db ─────────────┐
dataset/referred_cases.db ──┼──corpus/cases.py──▶ clean Judgment records ──┐
dataset/parts/*.gz.part_* ──┘  (restores supreme_court.db,                 │
                                checks, normalizes, deduplicates)          ▼
data/sources/*.pdf ──constitution.py / statutes.py / estacode.py──▶ fstlegal.corpus.build
                                                                           │
                                                   corpus.db + quality_report.md
```

`python -m fstlegal.corpus.build` is the only command; `--sources` builds from
a subset of `fst`, `referred`, `sc`.

**Checks in `cases.py`.** The three databases share most columns but not all
(only the referred and Supreme Court ones have `authored_by` and
`cited_by_json`). Each source has one SQL query that returns the same columns,
and a database without them stops the build with the source named. Then every
record is checked the same way:

| Problem | Handling |
|---|---|
| No site ID (catalog-only record), no text, text under 200 characters, no citation | Record dropped |
| Site ID already loaded from another source | Record dropped; first source in `CASE_SOURCES` wins |
| JSON field that is not a list, list entries that are not objects | Read as empty / entry skipped |
| HTML tags or entities in the text | Removed |
| Bench entries that are titles or OCR fragments ("C. J.", "Actg.", "lJ .") | Dropped; "A and B" split |
| No bench | Author from the record, or from the judgment's opening line ("X, CHAIRMAN. ---") |
| No law list | Provisions named in the text (`laws.mentions`), edges marked `full_text` |
| Outcome missing or unreadable | Read from an explicit disposal in the last sentences, marked `text`; otherwise `unknown` |
| Dates in several formats | ISO date, or empty; "decided on ..." in the appeal number is used when the date field is empty |

Every drop and repair is counted per source and appended to
`quality_report.md`, so the report states what the corpus is missing.

**Law references across jurisdictions.** The referred and Supreme Court
judgments cite provincial acts with the same names as federal ones (Punjab
Civil Servants Act, 1974; Sindh Service Tribunals Act, 1973) and older
constitutions (1956, 1962, Interim 1972). `laws.resolve_act` rules out a federal
act when a province is named next to it, and any act when the year next to its
name differs from its own, so these become their own act nodes instead of links
to the federal text.

### 2.2 `corpus.db` schema (implemented)

| Table | Key | Contents |
|---|---|---|
| `acts` | `id` (e.g. `CSA-1973`) | Title, unit kind, whether text is ingested, edition, notification that made it, the rules that replaced it and the date (D-008) |
| `amendments` | — | Per unit (or per act when the footnote marker was lost): kind, instrument, date made, date effective, year, footnote text (D-008) |
| `statute_units` | `id` (e.g. `CSA-1973:s-13`) | Act, number, title, Part, Chapter, text, footnotes (JSON), omitted flag |
| `judgments` | `id` = `J-<site_id>` | Parties, year, date, appeal number, bench, outcome, summary, questions, keywords, operative order, truncated flag, source URL, full text; court; source collection (`fst`, `referred`, `sc`); author; where the law references and the outcome came from |
| `citations` | (`key`, `judgment_id`) | Every reported citation of a judgment and its normalized key |
| `chunks` | `id` (e.g. `J-237298#p4-6`, `CONST-1973:art-199#2`) | Retrieval units with paragraph range |
| `chunks_fts` | — | FTS5 index over chunk text (BM25) |
| `edges` | (`src`, `rel`, `dst`) | Graph edges with `source_field` (provenance) and detail |
| `unresolved_refs` | — | Law references that could not be mapped |
| `meta` | `key` | `content_hash`, `case_sources` |

### 2.3 Identifiers

| Node | ID format | Example |
|---|---|---|
| Judgment | `J-<site id>` | `J-237298` |
| Statute unit | `<ACT>:<kind>-<number>` | `CONST-1973:art-10A`, `STA-1973:s-4`, `ED-2020:r-5` |
| Act | registry ID | `STA-1973` |
| External precedent | `EXT:<citation key>` | `EXT:2005 SCMR 890` |
| Judge | `JUDGE:<normalized name>` | `JUDGE:rooh-ul-amin-khan` |

Acts are defined once in `fstlegal/corpus/laws.py`, with patterns that map the many spellings found in judgments to one ID.

### 2.4 Graph (D-003)

| Edge | From → To | Source field |
|---|---|---|
| `APPLIES` | Judgment → statute unit or act | `laws_json` |
| `CITES` | Judgment → judgment or external case | `precedents_json` |
| `DECIDED_BY` | Judgment → judge | `bench_members` |
| `HAS_OUTCOME` | Judgment → outcome | `outcome` |
| `TAGGED` | Judgment → keyword | `keywords` |
| `PART_OF` | Statute unit → act | statute parse |

The graph is loaded into NetworkX at startup (`CorpusGraph`). Edges are never generated by the model.

### 2.5a Built stores (2026-12-11)

| File | Tables |
|---|---|
| `data/workflow/cases.db` (D-011) | `cases` (title, number, court, client, papers, closed), `hearings` (case, date, remarks), `documents` (case, hearing, route, Markdown) |
| `data/cluster/registry.db` (D-005) | `devices` (name, SHA-256 of the token, allowed address range, revoked, last seen, address, info) |
| `data/build/structure.db` (D-013) | `sections` (facts, arguments, reasons, decision), `arguments` (judgment, order, side, sentence), `treatments` (citing judgment, cited judgment, citation, treatment, by, sentence) |

The job queue is held in memory by the hub process; jobs are short-lived and re-queued by lease expiry.

### 2.5 `private.db` schema (designed, Phase 7–9)

| Table | Contents |
|---|---|
| `users` | id, name, role (`admin`/`lawyer`), Argon2 password hash |
| `matters` | id, owner, client, appeal number, department, stage; `matter_shares` for sharing |
| `documents` | id, matter, file name, extracted text, OCR flag |
| `doc_chunks` | private chunks and FTS index, scoped by matter |
| `hearings` | matter, date, next date, bench, remarks, own assessment, reminder lead days |
| `directions` | hearing, type (`produce_document`, `address_argument`, `cite_authority`, `file_reply`, `other`), text, research run |
| `runs` | id, matter, owner, question, route, status, brief (JSON), trace (JSON), timings |
| `jobs` | id, run, kind, payload, priority, state, attempts, lease owner, lease expiry, result, timings |
| `workers` | id, name, token hash, model hash, corpus hash, last heartbeat, status |
| `reminders` | matter, hearing, due date, state |
| `audit_log` | time, user, action, object |
| `sessions` | id, user, device name, token hash, created, last seen, expiry, revoked (FR-45) |

**Access rule (FR-26, FR-44).** Every matter has one owner and a share list (`matter_shares`: matter, user, granted by, date). A user may read or act on a matter only as its owner or a sharee; every query on `documents`, `doc_chunks`, `hearings`, `directions`, `runs` and `reminders` is joined to `matters` and filtered by this rule in one data-access function, so no endpoint can skip it. The administrator manages users and nodes but is not a sharee by default. Retrieval searches the public corpus plus the private chunks of the *current* matter only, so one lawyer's papers can never appear in another lawyer's answer. Closing a matter (`stage = closed`) keeps its data internal; only the published judgment, when it is added to the corpus, becomes public.

Every query on a private table goes through a data-access function that takes the current user and adds the ownership condition (FR-26).

---

## 3. Component design

### 3.1 Corpus build (`fstlegal/corpus/`)
- `judgments.py`: groups rows by site ID, splits paragraphs by following the judgment's own numbering (a marker starts a paragraph only if it continues the sequence), detects truncation from missing closing phrases, and extracts the operative order from the closing sentences.
- `constitution.py`: reads the PDF line by line. Margin titles (right on odd pages, left on even), the body column and footnotes are told apart by position. Footnote markers printed before an Article number are resolved by which reading continues the sequence.
- `statutes.py`: parses Pakistan Code PDFs into sections, joins headings wrapped across lines, and for scanned Gazette text recovers lost rule numbers from headings.
- `estacode.py`: cuts each set of rules out of ESTACODE 2021 by page range and its closing `[Authority: ...]` line, and ties each amendment footnote to its rule through the page's symbol markers (`*`, `**`, `@`).
- `amendments.py`: reads kind, instrument, date and effective date from a footnote (D-008).
- `laws.py`: act registry and reference resolver; the act decides the unit kind, so a judgment's "Rule 4" of an Act still maps to section 4.
- `chunking.py`: judgment chunks follow paragraph boundaries (up to 350 words); statute chunks are one unit each, split at sub-sections if long, each starting with the unit header.
- `build.py`: writes all tables, then the FTS index, then a content hash over all rows in a fixed order (FR-8), then the quality report.

### 3.2 Retrieval (`fstlegal/retrieval/`)
- **BM25** (`lexical.py`): user text becomes a quoted OR-query of non-stopword terms, so it can never be read as FTS5 syntax.
- **Dense** (`dense.py`): embeddings from `llama-server --embedding` (Qwen3-Embedding-0.6B), exact cosine search, vectors cached per corpus hash and model.
- **Graph** (`graph.py`): related judgments score shared provisions and precedents, weighted by `1 / number of judgments` sharing them, so near-universal provisions count little.
- **Fusion** (`hybrid.py`): reciprocal rank fusion (k = 60). In graph modes, judgments linked to the top text hits are fused into case search, and the provisions applied by the top cases are fused into statute search. Modes: `bm25`, `dense`, `hybrid`, `bm25+graph`, `hybrid+graph`.

- **Versions** (`versions.py`, D-008): for a judgment, the changes to each provision it applied that came after its decision date (amendments) or at any time (repeal of the rules), each with the later judgments that applied the new wording.

### 3.3 Baseline pipeline (`fstlegal/pipeline/baseline.py`)
Retrieves 8 statute units (those the case papers name, then the top retrieved, then those the similar cases applied; the last only in graph modes) and 4 judgments, labels them `[S1]…`, `[C1]…`, adds a `LAW SINCE` note to each judgment whose law has changed, and calls the model once with a JSON schema that forces the six-section brief with a `sources` list on every claim (`llama-server` constrains generation to the schema). Claims citing no retrieved source are removed. Case papers are passed inside a block marked as data.

### 3.4 Router (D-006, revised by D-010)
- `split_question`: numbered or lettered items ("1.", "(a)", "ii)"), else sentences ending in "?"; a lead-in ("Please advise on:") is dropped; at most 4 parts.
- Route: one part → single; several → split; papers over 27,000 characters → structured RLM when enabled.
- Split route: parts' sources are merged and relabelled (`merge_sources`); the join call sees only the parts' claims and labels (3,500-token reply); a part none of whose sources the join cites gets its own claims back, marked "Point N"; if the join is cut off, the parts' claims are kept as they are. The route and any such note are stored with the answer.

### 3.5 RLM orchestrator (Phase 5, D-007)
- Built on the upstream RLM code and its system prompt, which RLM-Qwen3-8B was trained with.
- REPL variables: `question`, `case_papers` (dict of document → text), `matter_id`.
- REPL functions: `search_statutes`, `search_cases`, `get_unit`, `get_judgment`, `neighbors`, `llm_query(prompt)`, and a batched `llm_query_batch(prompts)`.
- `llm_query` writes a job and waits. A batch writes all its jobs at once, which is what lets several nodes work in parallel; the paper's own implementation ran these calls one at a time.
- Depth 1: sub-calls are plain model calls (Wang 2026 found depth 2 degrades results).
- Sandbox: the REPL runs in a child process with a wall-clock limit, an output-size limit, a module whitelist and no file or network access. Tool calls go to the parent over a pipe, and the parent applies the user and matter scope.
- Budgets per run: root turns, sub-calls, tokens, wall clock (FR-18).
- Built as `fstlegal/rlm/` (D-009): `context` is preloaded with the case papers and the provisions and full judgments retrieved for the question, each headed by its id; the root model thinks before each turn; older turns are dropped when the history would overflow the 8k window; a claim may cite only ids a tool returned during the run.
- The sandbox blocks `open` and every module outside a whitelist, and the parent serves only scoped data. It stops a confused model, not deliberately hostile Python (introspection can reach builtins), so the parent never gives the child data it may not see.

### 3.5a Structured RLM (D-012)
- Papers split into parts of 7,000 characters (300 overlap; at most 12, evenly spread).
- Map: each part is a queued job returning JSON facts, issues and named provisions.
- Issues ranked by how many parts raise them; the top three are each searched with graph RAG (3 statutes, 1 case each) on top of the question's 8 statutes and 4 cases.
- Reduce: one call (3,000-token reply) over the digest of every part and the merged sources; the brief is checked like any other.

### 3.5b Deep research mode and better search (FYDP-II, FR-46, FR-47)
A lawyer preparing a hearing can wait; deep mode spends more calls for a checked brief (`fstlegal/rlm/deep.py`). Options, each switchable and measured alone: `whole` (every part of the file, up to six issues searched), `wide` (about 30 candidates screened in batches of six, rated 0–3, the relevant ones kept), `think` (one reasoning call before writing), `verify` (each claim checked against its cited sources, unsupported claims removed), `vote` (screening three times, kept by two of three). All calls, the final one included, are queue jobs, so every worker shares one question's work.

Measured on 30 long files (`reports/deep_research.md`): no option raised recall on the 8B model (0.63 as built; 0.61 whole file; 0.59 with additive screening; 0.54 with a reasoning step), while time per file rose from 88 to 148 s. Screening that replaced the retrieved sources fell to 0.39, so screening may only add. The brief cites about five provisions whatever it is given.

Measured limit: today's retrieval puts 0.70 of the correct provisions in the 8 sources the brief sees and 0.79 in the top 48, so deep mode alone can gain at most about ten points; the rest needs better search. Of the provisions missed, a third are routine ones the question never names (Art. 212, procedural rules) and half are the right act but the wrong section. Planned: a local reranker (Qwen3-Reranker-0.6B in llama.cpp) over the top 30–50; a co-citation signal from the graph (provisions tribunal judgments of the same kind cite together); fine-tuning the embedding model on judgment–provision pairs with test judgments held out; weights for the signals learned on a training split. Recall on substantive provisions is reported apart from routine ones.

### 3.6 Verifier (Phase 6)
1. **Existence:** every source label resolves to a statute unit or judgment in `corpus.db` (or a private document of the same matter).
2. **Support:** for each claim, a sub-call receives the claim and the cited passage and answers `supported` / `partly` / `not_supported` in a JSON schema.
3. **Outcome guard:** claims about what a judgment decided must cite a judgment whose text is not truncated, and are checked against its operative order.
4. Not-supported claims are removed; partly-supported ones are marked; if nothing survives, the brief says no supported answer was found (FR-14).

### 3.7 Job queue and workers (Phase 7, D-005)

**Job states:** `queued → leased → done`, or `leased → queued` when the lease expires, or `failed` after N attempts.

**Worker API (hub):**

| Endpoint | Purpose |
|---|---|
| `POST /cluster/pair` | Exchange a one-time pairing code for a worker token |
| `POST /cluster/jobs/claim` | Long-poll; atomically lease the highest-priority queued job |
| `POST /cluster/jobs/{id}/heartbeat` | Extend the lease |
| `POST /cluster/jobs/{id}/result` | Store the result; wake the waiting run |
| `GET /cluster/corpus` | Download the current `corpus.db` (when the worker's hash differs) |

Built so far (`fstlegal/cluster/`): the `jobs` table with atomic claims, leases, heartbeats, retries and priorities, and a worker that runs chat jobs against a llama-server. Local workers use the queue directly; the HTTP endpoints above come with remote workers in Phase 7.

A worker sends its model hash and corpus hash with every claim; the hub refuses mismatches (FR-22). The hub's own local worker uses the same API, so one node and many nodes follow the same code path.

**Job payload:** `{kind: "chat", messages, json_schema?, max_tokens, temperature}`. Private context is included in the messages; workers keep nothing after posting the result (NFR-7).

### 3.7a Hub as built (D-005)
Endpoints: `POST /nodes/heartbeat`, `POST /jobs/claim` (long poll), `POST /jobs/{id}/heartbeat|complete|fail`, `GET /nodes` (admin token). Devices are added on the hub with `python -m fstlegal.cluster.hub add-device NAME [--cidr]`; the token is shown once and only its hash is kept. A remote device's leases are held as `remote:<name>`, apart from the hub's own `local-N` workers. A device silent for 45 s, or revoked, has its jobs returned to the queue at once; lease expiry is the second safety net. Pairing codes in the interface and model/corpus hash checks (FR-21, FR-22) are FYDP-II.

### 3.8 Reminders (Phase 9)
- The scheduler checks daily for hearings whose `next_date - lead_days` is today and creates a reminder.
- Saving a hearing note creates a background run (low priority) for each research-type direction.
- Delivery is offline: the in-app notification centre, plus a browser notification while the app is open. An optional tray program on the lawyer's machine polls the hub for pop-ups.

---

## 4. Model serving (D-002)

| Role | Model | Runtime |
|---|---|---|
| Root and sub-calls | RLM-Qwen3-8B, 4-bit GGUF converted locally from the official weights (`mit-oasys/rlm-qwen3-8b-v0.1`, MIT) | `llama-server`, partial GPU offload |
| Fallback and comparison | Qwen3-8B Q4_K_M (official GGUF, Apache-2.0) | same |
| Embeddings | Qwen3-Embedding-0.6B Q8_0 (official GGUF) | `llama-server --embedding` |

Versions are pinned in `config/runtime.toml` (llama.cpp build tag, model repository revisions); `scripts/fetch_runtime.py` downloads them. Each node runs the same files.

---

## 5. Security and privacy

| Threat | Control |
|---|---|
| A user reads another user's matter | Ownership condition in every data-access function; tests on every endpoint (NFR-8) |
| Model-written code misbehaves | Process sandbox with limits; tools scoped by the parent (NFR-9) |
| Instructions hidden in uploaded papers | Papers are only REPL data or marked data blocks; tool scope does not depend on prompts (NFR-10) |
| A rogue machine joins as a worker | Pairing code issued by an administrator; per-worker token; tokens revocable |
| Eavesdropping on the LAN | HTTPS with a certificate generated at install |
| Private data left on workers | Jobs carry only the text they need; workers keep no job data after the result is posted |

**Built at mid-term (2026-12-13).** Each control has a test or can be checked in the code.

| Threat | Control as built | Where |
|---|---|---|
| A rogue machine joins as a worker | One random token per device, shown once and stored only as its SHA-256 hash; each device bound to an allowed address range (CIDR); revocation takes effect on the next request; administrator token for device management | `fstlegal/cluster/registry.py`, `hub.py`; `test_hub.py` |
| A device completes or steals another's job | A result is accepted only from the device holding the job's lease; leases expire and the job returns to the queue | `fstlegal/cluster/queue.py`; `test_queue.py` |
| Another website drives the app in the lawyer's browser | App bound to 127.0.0.1; requests whose Host is not the app's own are refused (DNS rebinding); state-changing requests must be JSON with the app's own Origin (no form posts, no cross-site requests) | `fstlegal/webapp.py`; `test_webapp.py` |
| Script injection through model output or papers | All model output inserted as text, never as HTML; strict Content-Security-Policy (`default-src 'self'`, no inline script, no framing), `nosniff`, no-referrer, `no-store` | `app/web/static/app.js`, `fstlegal/webapp.py` |
| Instructions hidden in case papers | Papers passed to the model in a block marked as data, not instructions | `fstlegal/pipeline/baseline.py` |
| Invented law reaches the lawyer | Claims citing a source that was not retrieved are removed before display | `check_citations` in `baseline.py` |
| Case data leaks through the repository | Case and hearing stores live under `data/` and are excluded from git | `.gitignore` |

**Target controls for the client deployment (FYDP-II).** Kept to standard, well-understood pieces:

| Threat | Control |
|---|---|
| Someone signs in as a lawyer | Passwords stored as Argon2 hashes; lockout after repeated failures; optional one-time codes (TOTP) for admins |
| A lawyer opens another lawyer's case | Owner and share list checked in the data-access layer on every query; tests on every endpoint (NFR-8); retrieval limited to the current matter's private chunks |
| The administrator reads case content | Admin role manages users and nodes only; a matter is visible to the admin only if shared |
| A phone is lost | Short-lived session tokens (stored hashed on the master); the user or admin signs the device out at once (FR-45); the app stores no case files and clears its cache on sign-out |
| Eavesdropping on Wi-Fi or the LAN | TLS everywhere from the organisation's own offline certificate authority; the app trusts only that authority; outside the office only through the office VPN |
| A server disk is stolen | Full-disk encryption on master and standby; replicas and backups encrypted; workers hold no case data |
| The master fails | etcd lease election; standby with a continuous encrypted copy takes over within 60 s (NFR-19) |
| Who did what | Audit log of sign-ins, matter access, uploads, research runs and shares (FR-29) |

Not built yet (FYDP-II): TLS on the hub (tokens currently travel in clear over the LAN), user logins and per-matter access (FR-25, FR-26, NFR-8), encryption of the case store at rest, the audit log (FR-29).

---

## 6. Requirement traceability (design → requirements)

| Component | Requirements |
|---|---|
| `corpus/cases.py`, `corpus/judgments.py` | FR-1, FR-2, FR-3, FR-4 |
| `corpus/constitution.py`, `corpus/statutes.py` | FR-5 |
| `corpus/laws.py`, `corpus/citations.py` | FR-6 |
| `corpus/build.py` | FR-7, FR-8, FR-9 |
| `retrieval/` | FR-10, NFR-3 |
| `pipeline/baseline.py` | FR-11, FR-12, FR-35, NFR-1 |
| `corpus/estacode.py`, `corpus/amendments.py`, `retrieval/versions.py` | FR-34, FR-35 |
| `pipeline/router.py` | FR-15, FR-36 |
| `rlm/engine.py` (free-form), `rlm/structured.py` | FR-16 to FR-18, FR-37, NFR-9, NFR-10 |
| `corpus/structure.py` | FR-38 |
| `workflow/`, `app/` | FR-28, FR-30, FR-39 |
| Verifier | FR-12, FR-13, FR-14, NFR-2 |
| Cluster | FR-19 to FR-24, NFR-4, NFR-7, NFR-11, NFR-13 |
| Web app | FR-25 to FR-29, NFR-8, NFR-14 |
| Target deployment (1.1a): roles, etcd failover, replication | FR-41, FR-42, NFR-18, NFR-19 |
| Mobile app, sessions, access rule (2.5) | FR-26, FR-43, FR-44, FR-45, NFR-8, NFR-17 |
| Scheduler, notes | FR-30 to FR-33 |
| `eval/`, `config/runtime.toml` | NFR-5, NFR-6, NFR-12 |
