# Pakistani Legal Cases Dataset (FST, Referred Precedents & Supreme Court)

A structured, multi-court Pakistani legal judgment corpus and citation graph sourced from [pakistancaselaw.com](https://pakistancaselaw.com), exported across **SQLite WAL databases**, **CSV**, **chunked JSON**, and **raw HTML provenance snapshots**.

> **Repository**: `hamdan-ishfaq/FYP_LEGAL_CASE`  
> **Total Case Records**: **24,231** cases across **3 isolated collections** (zero cross-dataset overlap)  
> **Total Raw Provenance Snapshots**: **24,083** HTML / gzipped HTML files + **395** Supreme Court year index pages  
> **Offline Extracted FST Citation Edges**: **4,895** citation occurrences (**2,525** distinct cited entities)

---

## 1. Executive Summary & Corpus Breakdown by Case Type

The dataset is partitioned into three strictly isolated, deduplicated collections so downstream GraphRAG, retrieval, and LLM fine-tuning pipelines can query any single court layer or traverse the full multi-court precedent graph without duplicate rows.

| Dataset / Case Type | Scope & Years | Total Cases | Enriched Full-Text | Empty Web Stubs | Catalog-Only (No Web ID) | Raw Snapshots | Storage Formats |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| **1. Federal Service Tribunal (FST)** | FST judgments (`1975–2026`) | **2,278** | 2,176 | 1 (`site_id=163404`) | 101 (`site_id=NULL`) | 2,130 `.html` (104.44 MB) | `fst.db`, `fst_cases.csv`, `json/fst_cases.json` |
| **2. Referred External Precedents** | 35 courts cited by / citing FST (`1970–2026`) | **1,909** | 1,907 | 2 | 0 | 1,909 `.html` (114.88 MB) | `referred_cases.db`, `referred_cases.csv`, `json/referred_cases_part_*.json` |
| **3. Supreme Court of Pakistan** | Net-new SC corpus (`1970–2024`, `case_id` `2–109549`) | **20,044** | 20,038 | 6 | 0 | 20,044 `.html.gz` (283.63 MB) | `parts/supreme_court.db.gz.part_*`, `parts/supreme_court_cases.csv.gz.part_*`, `json/supreme_court_cases_part_*.json` |
| **Total Across All 3 Collections** | **1970–2026** | **24,231** | **24,121** | **9** | **101** | **24,083** | SQLite + CSV + JSON + HTML |

*Note on Supreme Court progress*: Out of **35,354** net-new Supreme Court targets cataloged in `dataset/sc_targets_manifest.json` (after deduplicating against FST and Referred Cases), **20,044** cases (`56.69%`) are collected, verified, and included in this release.

---

## 2. Repository & Document Structure

All files are kept strictly under GitHub's per-file limit (`<= 41.21 MB`) without Git LFS. The two files exceeding 100 MB (`dataset/supreme_court.db` at `229.00 MB` and `dataset/supreme_court_cases.csv` at `204.57 MB`) are stored as gzip-compressed `< 40 MB` chunks in `dataset/parts/` with SHA-256 verification and restored with a single command (`python reassemble_dataset.py`).

```text
FYP_LEGAL_CASE/
├── README.md                                  # Master documentation, counts, schemas, and validation reports
├── DATASET_INFO.md                            # Detailed FST-specific technical reference
├── reassemble_dataset.py                      # One-command SHA-256 verified DB/CSV reassembly (+ JSON merge)
├── .gitignore                                 # Excludes transient WAL/SHM, runtime logs, proxy lists, >100MB outputs
├── New Text Document.txt                      # Original FST 23-page index listing text
├── body.txt                                   # Raw HTML of FST listing pages
├── new.txt                                    # Concatenated HTML of initial FST judgment batch
│
├── output/                                    # Offline regex citation extraction outputs & audit report
│   ├── extraction_report.txt                  # Human-readable summary + 10-sample manual audit
│   ├── referred_cases.csv                     # 4,895 extracted FST citation edges (12 columns, 1.42 MB)
│   └── unique_referred_cases.csv              # 2,525 deduplicated cited entities (7 columns, 0.32 MB)
│
└── dataset/
    ├── fst.db                                 # FST SQLite WAL database (26.48 MB, 6 tables)
    ├── fst_cases.csv                          # FST tabular CSV export (24.46 MB, 2,278 rows × 24 cols)
    ├── referred_cases.db                      # Referred precedents SQLite WAL DB (41.21 MB, 2 tables)
    ├── referred_cases.csv                     # Referred precedents CSV export (40.07 MB, 1,909 rows × 30 cols)
    ├── referred_targets_manifest.json         # Manifest of 1,909 external referred case targets (1.03 MB)
    ├── sc_targets_manifest.json               # Manifest of 35,354 deduplicated Supreme Court targets (11.03 MB)
    ├── scrape_progress.json                   # FST scrape checkpoint state
    ├── scrape_errors.csv                      # FST scrape retry error log
    │
    ├── parts/                                 # Split gzip chunks for >100 MB Supreme Court DB & CSV
    │   ├── manifest.json                      # Raw, gzip, and per-part SHA-256 checksums & byte sizes
    │   ├── supreme_court.db.gz.part_01        # 38.00 MB (restores to 229.00 MB supreme_court.db)
    │   ├── supreme_court.db.gz.part_02        # 31.40 MB
    │   ├── supreme_court_cases.csv.gz.part_01 # 38.00 MB (restores to 204.57 MB supreme_court_cases.csv)
    │   └── supreme_court_cases.csv.gz.part_02 # 19.28 MB
    │
    ├── json/                                  # Clean UTF-8 JSON exports (all files <= 34 MB)
    │   ├── manifest.json                      # JSON chunk index, record counts, and byte sizes
    │   ├── fst_cases.json                     # 2,278 FST cases (25.09 MB)
    │   ├── referred_cases_part_01.json        # 1,607 referred cases (33.91 MB)
    │   ├── referred_cases_part_02.json        #   302 referred cases (6.37 MB)
    │   ├── supreme_court_cases_part_01.json   # 3,019 SC cases (34.00 MB)
    │   ├── supreme_court_cases_part_02.json   # 2,733 SC cases (34.00 MB)
    │   ├── supreme_court_cases_part_03.json   # 2,978 SC cases (34.00 MB)
    │   ├── supreme_court_cases_part_04.json   # 3,719 SC cases (34.00 MB)
    │   ├── supreme_court_cases_part_05.json   # 3,989 SC cases (33.99 MB)
    │   ├── supreme_court_cases_part_06.json   # 3,131 SC cases (33.99 MB)
    │   ├── supreme_court_cases_part_07.json   #   475 SC cases (3.84 MB)
    │   ├── extraction_referred_cases.json     # 4,895 offline FST citation edges (2.52 MB)
    │   └── extraction_unique_referred_cases.json # 2,525 deduplicated cited entities (0.64 MB)
    │
    ├── snapshots/                             # 2,130 raw FST judgment HTML snapshots (104.44 MB)
    ├── referred_snapshots/                    # 1,909 raw Referred judgment HTML snapshots (114.88 MB)
    ├── sc_snapshots/                          # 20,044 gzipped Supreme Court judgment HTMLs (283.63 MB)
    ├── sc_index_pages/                        # 395 gzipped SC year-facet listing pages (3.65 MB)
    │
    └── [Pipeline, Packaging & Test Scripts]   # Scrapers, parsers, DB builders, and validation suites
        ├── build_db.py, parse_html_pages.py, parse_case_html.py, enrich_case.py, export_csv.py
        ├── extract_references_pipeline.py, run_acceptance_checks.py
        ├── build_referred_manifest.py, referred_cases_scraper.py, verify_referred_csv.py
        ├── sc_build_manifest.py, sc_proxy_pool.py, sc_scraper.py, refresh_verified_proxies.py
        ├── package_for_github.py
        ├── test_architecture_compliance.py    # 28-point FST validation suite
        ├── test_referred_architecture.py      # 21-point Referred Cases validation suite
        └── test_sc_architecture.py            # 13-point Supreme Court validation & isolation suite
```

---

## 3. Detailed Description & Case Counts by Collection

### 3.1 Collection 1: Federal Service Tribunal (`fst.db`, `fst_cases.csv`, `fst_cases.json`)
- **Total Records**: **2,278** (`100%` `Federal Service Tribunal`, years **1975–2026**)
- **Composition**:
  - **2,176** enriched judgments with clean plain-text bodies (`24,197,338` total characters; average `11,115` chars; max `140,217` chars)
  - **1** verified empty web stub (`site_id=163404`, `2017 PLJ Tr.C. (Services) 144`, portal displays `<p>No judgment text available.</p>`)
  - **101** historical catalog-only records from the 1980s–1990s tribunal index (`site_id=NULL`, `enriched=0`)
- **Normalized GraphRAG Tables in `fst.db`**:
  - `cases`: `2,278` rows (`27` DB columns; `24` exported CSV/JSON columns)
  - `judges`: `13` rows | `case_judges`: `55` edges
  - `laws`: `96` rows | `case_laws`: `116` edges
  - `precedents`: `4,310` inter-case citation edges
- **Reporter Distribution**:
  - `PLC(CS)`: **1,790** | `PLJ(Services)`: **295** | `KLR`: **161** | `PLC(CST)`: **12** | `CLR`: **8** | `PLJ`: **6** | Other/Specialized: **6**
- **Top Tribunal Outcomes**:
  - `dismissed`: **727** | `Appeal accepted.`: **483** | `allowed`: **370** | `Order accordingly.`: **288** | `Appeals accepted.`: **43** | `Case remanded.`: **35** | `Appeal disposed of.`: **19** | `partly allowed`: **17** | Unspecified/`None`/Other: **296**

---

### 3.2 Collection 2: Referred External Precedents (`referred_cases.db`, `referred_cases.csv`, `referred_cases_part_*.json`)
External cases directly referenced by—or citing—cases in `fst_cases.csv`, collected via foreign-key-linked bidirectional citation discovery.
- **Total Records**: **1,909** unique external cases across **35 courts & tribunals** (years **1970–2026**)
- **Composition & Links**:
  - **1,907** enriched full-text judgments (`32,653,752` total characters; average `17,123` chars; max `504,412` chars) + **2** verified portal empty stubs (`enriched=0`)
  - **4,362** directional foreign-key links (`referred_case_edges` table) mapping back to `fst_cases.csv(id)`:
    - `cited_by_fst`: **1,542** cases
    - `cites_fst`: **343** cases
    - `both`: **24** cases
- **Complete Breakdown by Court Type (All 35 Courts, 1,909 Cases)**:

| Court / Tribunal | Cases | Court / Tribunal | Cases |
| :--- | ---: | :--- | ---: |
| Supreme Court of Pakistan | **1,157** | Customs Appellate Tribunal | **7** |
| Lahore High Court | **179** | National Industrial Relations Commission | **6** |
| Punjab Service Tribunal | **151** | Federal Shariat Court | **3** |
| Sindh High Court | **91** | Service Tribunal | **2** |
| Sindh Service Tribunal | **77** | Federal Land Commission | **2** |
| Supreme Court of Azad Jammu and Kashmir | **32** | Azad Jammu and Kashmir Subordinate Service Tribunal | **2** |
| Labour Appellate Tribunal | **32** | Supreme Court of India | **1** |
| Peshawar High Court | **31** | Supreme Appellate Court Northern Areas | **1** |
| Federal Service Tribunal | **22** | Sindh Labour Court | **1** |
| Azad Jammu and Kashmir Service Tribunal | **21** | Service Appellate Tribunal | **1** |
| Sindh Labour Appellate Tribunal | **14** | Northern Areas Chief Court | **1** |
| Khyber Pakhtunkhwa Service Tribunal | **12** | Khyber Pakhtunkhwa Subordinate Judiciary Service Tribunal | **1** |
| Islamabad High Court | **12** | Gilgit Baltistan Service Tribunal | **1** |
| Balochistan High Court | **10** | Federal Labour Court | **1** |
| Subordinate Judiciary Service Tribunal | **8** | Bahawalpur | **1** |
| Punjab Labour Appellate Tribunal | **7** | Appellate Tribunal Inland Revenue | **1** |
| Labour Court | **7** | Balochistan Service Tribunal | **7** |
| High Court of Azad Jammu and Kashmir | **7** | **Total Across 35 Courts** | **1,909** |

- **Top Reporters**: `SCMR` (**719**), `PLC (C.S.)` (**465**), `PLD Supreme Court` (**151**), `PLC(CS)` (**143**), `PLD` (**75**), `PLC` (**62**), `PLD Lahore` (**33**), `PLC (C. S.)` (**30**), `CLC` (**21**), `PLD Karachi` (**17**), `MLD` (**15**), `PLC(CS)N` (**9**)
- **Top Outcomes**: `dismissed` (**679**), `allowed` (**326**), `Order accordingly.` (**234**), `Appeal accepted.` (**231**), `Leave refused.` (**125**), `Case remanded.` (**62**), `Petition accepted.` (**58**), `Leave granted.` (**33**), `Appeals accepted.` (**22**), `partly allowed` (**10**)

---

### 3.3 Collection 3: Supreme Court of Pakistan (`supreme_court.db`, `supreme_court_cases.csv`, `supreme_court_cases_part_*.json`)
Net-new Supreme Court of Pakistan judgments strictly deduplicated against `fst_cases.csv` and `referred_cases.csv` (`0` overlap).
- **Total Records Collected**: **20,044** cases (`case_id` `2–109549`, years **1970–2024**; `35,354` total manifest targets in `sc_targets_manifest.json`)
- **Composition**:
  - **20,038** enriched full-text judgments (`150,593,447` total characters; average `7,515` chars; max `439,725` chars)
  - **6** verified empty portal stubs (`enriched=0`)
- **Normalized GraphRAG Tables in `supreme_court.db`**:
  - `cases`: `20,044` rows (`24` columns)
  - `judges`: `1,963` unique judge nodes | `case_judges`: `53,728` edges
  - `laws`: `20,696` unique statutory provision nodes | `case_laws`: `52,708` edges
  - `precedents`: `17,559` outgoing precedent citation edges
  - `cited_by_edges`: `113,726` incoming citation edges
- **Top Reporters**: `SCMR` (**15,387**), `PLD Supreme Court` (**1,968**), `PLC (C.S.)` (**788**), `C.L.R` (**246**), `PLJ SC` (**239**), `PTD` (**202**), `P.C.T.L.R` (**95**), `PLC` (**91**), `(K.L.R. 2000 S.C` (**57**), `K.L.R. 2001 S.C` (**47**), `K.L.R. 2003 S.C` (**45**), `CLD` (**44**)
- **Top Outcomes**: `dismissed` (**8,952**), `Leave refused.` (**2,996**), `Leave granted.` (**2,278**), `allowed` (**1,413**), `Order accordingly.` (**1,381**), `Appeal accepted.` (**871**), `Case remanded.` (**346**), `Leave to appeal refused.` (**106**), `Appeals accepted.` (**103**), `Bail granted.` (**72**), `partly allowed` (**70**)

---

## 4. Citation Extraction & Validation Reports

### 4.1 Offline Regex Citation Extraction Report (`output/extraction_report.txt`)
Executed 100% offline over `dataset/fst_cases.csv` using `dataset/extract_references_pipeline.py`:
- **Input Dataset**: `dataset/fst_cases.csv` (**2,278** judgments processed)
- **Judgments with 0 References**: **1,277** (judgments with >=1 extracted reference: **1,001**)
- **Total References Found**: **4,895** (stored in `output/referred_cases.csv` & `dataset/json/extraction_referred_cases.json`)
- **Distinct Cited Entities**: **2,525** (stored in `output/unique_referred_cases.csv` & `dataset/json/extraction_unique_referred_cases.json`)
- **Excluded (Federal Shariat Court)**: **67**
- **References with Unknown Court Flag**: **1,598**

| Cited Court Classification | Total Citation Mentions (`output/referred_cases.csv`) | Distinct Cited Entities (`output/unique_referred_cases.csv`) |
| :--- | ---: | ---: |
| Supreme Court | 2,951 | 1,395 |
| Unknown | 1,598 | 842 |
| Lahore High Court | 153 | 117 |
| Service Tribunal | 64 | 56 |
| High Court | 50 | 45 |
| Sindh High Court | 42 | 40 |
| Peshawar High Court | 23 | 16 |
| Balochistan High Court | 6 | 6 |
| Federal Court | 4 | 4 |
| Privy Council | 2 | 2 |
| English Court | 1 | 1 |
| Islamabad High Court | 1 | 1 |
| **Total** | **4,895** | **2,525** |

**Acceptance Checks (`dataset/run_acceptance_checks.py`)**:
- Check 1 (`citing_case_id` exists in `fst_cases.csv`): **PASS** (Invalid: `0`)
- Check 2 (No row has `cited_court == Federal Shariat Court`): **PASS** (Found: `0`)
- Check 3 (No row has empty `cited_key`): **PASS** (Empty: `0`)
- Check 4 (`unique_referred_cases.csv` has zero duplicate `cited_key`): **PASS** (Duplicates: `0`)
- Check 5 (Pipeline contains zero network calls / 100% offline): **PASS** (Network libraries: `[]`)

### 4.2 Automated Architecture & Integrity Test Suites (`62 / 62` Passed)
All three validation suites were executed after the final WAL checkpoint and export sync:

| Test Suite | Target Dataset | Result | Key Guarantees Verified |
| :--- | :--- | :---: | :--- |
| `dataset/test_architecture_compliance.py` | FST (`fst.db` / `fst_cases.csv`) | **28 / 28 PASSED** | `PRAGMA integrity_check` OK, `0` FK errors, 6 GraphRAG tables, `0` HTML leaks, valid JSON columns, `1:1` SQLite/CSV parity, `2,130` HTML snapshots |
| `dataset/test_referred_architecture.py` | Referred (`referred_cases.db` / `.csv`) | **21 / 21 PASSED** | All `1,909` rows & `30` columns present, `4,362` FK links valid against FST, `1,909` snapshots, `0` `J/JJ` noise in `bench_members`, `1:1` DB/CSV parity |
| `dataset/test_sc_architecture.py` | Supreme Court (`supreme_court.db` / `.csv`) | **13 / 13 PASSED** | Unique PKs, `0` overlap with `referred_cases.csv` or `fst_cases.csv`, all `20,044` `.html.gz` snapshots present, `0` HTML leaks, `0` FK errors, `1:1` DB/CSV parity |

---

## 5. Reassembling Large Files & Quickstart Usage

### Step 1: Reassemble `supreme_court.db` & `supreme_court_cases.csv`
After cloning this repository, run the included helper to reconstruct `dataset/supreme_court.db` (`229.00 MB`) and `dataset/supreme_court_cases.csv` (`204.57 MB`) from `dataset/parts/` with full SHA-256 verification:

```bash
python reassemble_dataset.py
```

Optional flags:
- `python reassemble_dataset.py --merge-json` — also merges `dataset/json/referred_cases_part_*.json` and `dataset/json/supreme_court_cases_part_*.json` into single `.json` files.
- `python reassemble_dataset.py --verify-only` — checks SHA-256 checksums without writing files.

### Step 2: Run Validation Suites
```bash
cd dataset
python test_architecture_compliance.py
python test_referred_architecture.py
python test_sc_architecture.py
```

### Step 3: Querying SQLite, CSV, and JSON in Python

```python
import json
import sqlite3
from pathlib import Path

# 1. Query Supreme Court SQLite GraphRAG database (after running reassemble_dataset.py)
con = sqlite3.connect("dataset/supreme_court.db")
print("SC total:", con.execute("SELECT COUNT(*) FROM cases").fetchone()[0])
print("Top judges:", con.execute("""
    SELECT j.name, COUNT(*) AS n
    FROM case_judges cj JOIN judges j ON cj.judge_id = j.id
    GROUP BY j.id ORDER BY n DESC LIMIT 5
""").fetchall())
con.close()

# 2. Load JSON directly without reassembly (FST or chunked SC/Referred JSON)
fst_records = json.loads(Path("dataset/json/fst_cases.json").read_text(encoding="utf-8"))
print("FST JSON count:", len(fst_records))
```

---

## 6. Database & Export Schemas

- **`fst.db` / `fst_cases.csv` (`24` exported fields)**: `id`, `year`, `reporter`, `page`, `citation`, `case_name_full`, `case_name`, `petitioner`, `respondent`, `court`, `appeal_number`, `decision_date`, `bench_members`, `outcome`, `summary`, `questions_json`, `laws_json`, `keywords`, `precedents_json`, `full_text`, `notes`, `site_id`, `source_url`, `enriched` (plus `connected_appeals`, `created_at`, `updated_at` in `fst.db`, and normalized tables `judges`, `case_judges`, `laws`, `case_laws`, `precedents`).
- **`referred_cases.db` / `referred_cases.csv` (`30` fields)**: `case_id`, `referred_from_case_ids`, `reference_direction`, `cited_by_fst_case_ids`, `cites_fst_case_ids`, `referred_from_site_ids`, `referred_from_citations`, `site_id`, `citation`, `year`, `reporter`, `page`, `court`, `case_name_full`, `petitioner`, `respondent`, `appeal_number`, `decision_date`, `bench_members`, `outcome`, `authored_by`, `summary`, `questions_json`, `laws_json`, `keywords`, `precedents_json`, `cited_by_json`, `full_text`, `source_url`, `enriched` (plus `referred_case_edges` edge table in `referred_cases.db`).
- **`supreme_court.db` / `supreme_court_cases.csv` (`24` fields)**: `case_id`, `site_id`, `citation`, `year`, `reporter`, `page`, `court`, `case_name_full`, `petitioner`, `respondent`, `appeal_number`, `decision_date`, `bench_members`, `outcome`, `authored_by`, `summary`, `questions_json`, `laws_json`, `keywords`, `precedents_json`, `cited_by_json`, `full_text`, `source_url`, `enriched` (plus normalized tables `judges`, `case_judges`, `laws`, `case_laws`, `precedents`, `cited_by_edges`).
