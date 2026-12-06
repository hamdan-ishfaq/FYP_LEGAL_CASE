# FST coverage of the knowledge base

Corpus: `/home/hamdan/Desktop/my-projects/FYP_LEGAL_CASE/data/build/corpus.db`

## FST judgments

- FST records scraped: 2278
- In the knowledge base: 2176
- Missing: 102 (`fst_cases_missing.csv`)
  - no site ID: listed in the FST index but no judgment page was found: 101
  - judgment text too short (the site shows no text): 1

## Cases cited in FST judgments

- Distinct cited cases: 2342
- In the knowledge base: 1774 (referred 1565, fst 204, sc 5)
- Missing: 568 (`fst_referred_missing.csv`)
  - citation only: no site ID found for it: 558
  - site ID known, in the Supreme Court scrape list but not yet downloaded: 6
  - site ID known, not in any scrape list: 4

Missing cited cases by where to look:
- Supreme Court: not in the SC scrape list; search the site by citation: 198
- PLC service/labour report, court not stated: search the site by citation: 155
- Supreme Court before 1970: older than the SC scrape (1970 onwards): 77
- High Court: High Courts were not scraped except as FST references: 62
- Indian, Federal Court or East Pakistan report: probably not on the site: 47
- search the site by citation: 19
- open the link: 10

By where the reference was found (in knowledge base / all):
- citation in the judgment text; precedent list on the page: 1595 / 1597
- citation in the judgment text: 12 / 578
- precedent list on the page: 167 / 167

- References giving only a case name: 360 (`fst_referred_name_only.csv`)
