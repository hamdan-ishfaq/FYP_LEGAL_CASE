# Corpus data-quality report

Corpus hash: `8e69c803cc4367abba1335f9197baade0f1eb59ed3ca04dff9297d4b5f08393f`

## Judgments

- Judgments: 24113
  - fst: 2176 (28 with summary, questions and keywords)
  - referred: 1907 (1586 with summary, questions and keywords)
  - sc: 20030 (20030 with summary, questions and keywords)
- Courts: 35; largest: Supreme Court of Pakistan 21186, Federal Service Tribunal 2198, Lahore High Court 179, Punjab Service Tribunal 151, Sindh High Court 90, Sindh Service Tribunal 77
- Law references from: full_text 1761, laws_json 16153, none 6199
- Outcome from: field 23139, none 333, text 641
- Citations (reported in): 24113
- Truncated texts: 1750
- Complete texts without a found ruling: 146
- Missing decision date: 3316
- Missing appeal number: 2803
- Outcomes: allowed 4366, dismissed 14176, disposed_of 2136, leave_granted 2462, partly_allowed 156, remanded 481, unknown 333, withdrawn 3

## Statutes

| Act | Units | Omitted | Edition |
|---|---|---|---|
| Constitution of the Islamic Republic of Pakistan, 1973 | 327 | 13 | As amended up to the Twenty-Seventh Amendment (2025) |
| Civil Servants (Appeal) Rules, 1977 | 10 | 0 | ESTACODE, Establishment Division, Edition 2021 |
| Civil Servants (Appointment, Promotion and Transfer) Rules, 1973 | 26 | 0 | ESTACODE, Establishment Division, Edition 2021 |
| Civil Servants (Seniority) Rules, 1993 | 8 | 0 | ESTACODE, Establishment Division, Edition 2021 |
| Civil Servants Act, 1973 | 32 | 2 | Pakistan Code, dated 26.10.2026 |
| Government Servants (Efficiency and Discipline) Rules, 1973 | 10 | 0 | Unofficial copy, amendment date not printed; repealed 11-12-2020 |
| Civil Servants (Efficiency and Discipline) Rules, 2020 | 21 | 0 | Gazette of Pakistan, Extraordinary, 11 December 2020 (S.R.O. 1331(I)/2020) |
| Service Tribunals Act, 1973 | 11 | 0 | Pakistan Code, updated till 3.8.2022 |
| Service Tribunals (Procedure) Rules, 1974 | 28 | 0 | ESTACODE, Establishment Division, Edition 2021 |

- Amendments recorded from footnotes: 453 (371 with a date or year, 6 not tied to a unit)

## Links

| Relation | From | Count |
|---|---|---|
| APPLIES | full_text | 4245 |
| APPLIES | laws_json | 41478 |
| CITES | cited_by_json | 138 |
| CITES | precedents_json | 30158 |
| CITES | referred_case_edges | 2 |
| DECIDED_BY | bench_members | 56954 |
| HAS_OUTCOME | outcome | 24113 |
| IN_COURT | court | 24113 |
| PART_OF | statute | 473 |
| TAGGED | keywords | 139482 |

- Law references pointing at a unit with text: 8925 of 45723
- References to acts or units without text: PPC-1860 11380, CRPC-1898 5199, CPC-1908 4121, CUSTOMS-1969 1269, LIM-1908 1103, DP-CR-1958 708, URRO-1959 638, ITA-1922 627, DP-LS-1958 600, IRO-1969 600, LAA-1894 588, ITO-1979 434, CONST-1962 429, STA-1973 403, SALES-TAX-1990 390, SRPO-1979 390, EVIDENCE-1872 386, RSO-2000 348, GCA-1897 337, ARB-1940 334, TPA-1882 306, SC-RULES-1980 296, WAPDA-1958 286, ZINA-1979 275, PB-CSA-1974 255, PB-ST-1974 245, PCA-1947 236, QSO-1984 229, SO-1968 227, COMPANIES-1984 222, SRA-1877 218, EVACUEE-1957 210, CONTRACT-1872 182, HADD-1979 178, WAPDA-ED-1978 176, PB-ED-1975 174, ARMS-1965 173, FR 160, ED-1973 155, NAO-1999 151, ATA-1997 145, CONST-INTERIM-1972 136, SD-CSA-1973 123, CONST-1973 121, REGISTRATION-1908 117, CSA-1973 112, PB-PREEMPT-1991 101, SD-ST-1973 96, CNSA-1997 94, PAA-1952 93, PB-APT-1974 93, CONST-1956 82, KPST-1974 72, CSR 67, PB-POLICE-ED-1975 67, KP-CSA-1973 64, SD-ED-1973 57, ROB-1973 46, FPSC-1977 42, WPRO-1959 38, BL-CSA-1974 37, ITO-2001 37, WP-ED-1960 34, COMPANIES-2017 32, CS-APT-1973 32, PB-RSO-2000 30, KP-ED-1973 29, PEEDA-2006 28, AJK-CONST-1974 25, AJK-CSA-1976 24, BL-ST-1974 23, FCO-1959 22, PSP-CCS-1985 19, CS-SEN-1993 9, CS-APPEAL-1977 7, STPR-1974 3, ED-2020 2, PN-WORKMEN-1965 1
- Citations between judgments in the corpus: 21322 of 30298
- Unresolved law references: 16683

## Chunks

- judgment: 134894 chunks, average 1537 characters
- statute: 544 chunks, average 942 characters

## Sources

| Source | Records | Kept | Dropped |
|---|---|---|---|
| fst | 2278 | 2176 | 102 |
| referred | 1909 | 1907 | 2 |
| sc | 20044 | 20030 | 14 |

Dropped from fst:
- no site ID (catalog-only record, no judgment page): 101
- judgment text under 200 characters (portal stub): 1

Repaired or filled in for fst:
- HTML tags removed from judgment text: 3
- author read from the opening line: 1844
- bench entries dropped (titles, fragments, OCR noise): 2
- bench taken from the author (record had none): 1839
- law references read from the judgment text (record had none): 1492
- outcome read from the ruling (record had none or unreadable): 52

Dropped from referred:
- no judgment text: 2

Repaired or filled in for referred:
- author read from the opening line: 129
- bench entries dropped (titles, fragments, OCR noise): 491
- bench taken from the author (record had none): 5
- law references read from the judgment text (record had none): 234
- outcome read from the ruling (record had none or unreadable): 28

Dropped from sc:
- judgment text under 200 characters (portal stub): 7
- no judgment text: 6
- no citation: 1

Repaired or filled in for sc:
- author read from the opening line: 1098
- bench entries dropped (titles, fragments, OCR noise): 3326
- bench taken from the author (record had none): 123
- decision date read from the appeal number: 1
- law references read from the judgment text (record had none): 35
- outcome read from the ruling (record had none or unreadable): 561

Referred-case link table:
- citation pairs read: 4362
