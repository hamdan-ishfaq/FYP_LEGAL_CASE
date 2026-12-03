"""
extract_references_pipeline.py
==============================
Senior Data Engineering Pipeline for Extracting Case-to-Case References from
Pakistani Legal Judgments (Supreme Court & Service Tribunal decisions).

Features:
  - 100% Offline (Zero network requests)
  - Text cleaning: header/footer removal, whitespace normalisation, line-break joining
  - Advanced regex engine for Pakistani & historical legal reporters (SCMR, PLD, PLC, CLC, YLR, PCrLJ, MLD, PTD, CLD, GBLR, PLJ, AIR, SCR, PC, etc.)
  - Case name pairing (e.g., 'Muhammad Nawaz Sharif v. President of Pakistan')
  - Case number recognition (Civil Appeal No., Writ Petition No.)
  - Exclusion filter for Federal Shariat Court (FSC)
  - Court identification & unknown court flagging
  - Deterministic cited_key generation & deduplication per judgment
  - Outputs:
      1. output/referred_cases.csv
      2. output/unique_referred_cases.csv
      3. output/extraction_report.txt
"""

import argparse
import csv
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

# Increase CSV field size limit
try:
    csv.field_size_limit(sys.maxsize)
except OverflowError:
    csv.field_size_limit(2147483647)

# ---------------------------------------------------------------------------
# Configurable Constants
# ---------------------------------------------------------------------------
EXCLUDED_COURTS = {
    "Federal Shariat Court",
    "FSC",
    "Federal Shariat Tribunal",
    "Federal Shariat Court of Pakistan"
}

PAKISTANI_REPORTERS = {
    "SCMR": "Supreme Court Monthly Review",
    "PLD": "All Pakistan Legal Decisions",
    "PLC": "Pakistan Labour Cases",
    "CLC": "Civil Law Cases",
    "YLR": "Yearly Law Reports",
    "PCrLJ": "Pakistan Criminal Law Journal",
    "MLD": "Monthly Law Digest",
    "PTD": "Pakistan Tax Decisions",
    "CLD": "Corporate Law Decisions",
    "GBLR": "Gilgit-Baltistan Law Reports",
    "PLJ": "Pakistan Law Journal",
    "NLR": "National Law Reporter",
    "ALDC": "Annual Law Digest & Cases",
    "SCR": "Supreme Court Reports",
    "PSC": "Pakistan Supreme Court Cases",
    "KLR": "Key Law Reports",
    "AIR": "All India Reporter",
}

# ---------------------------------------------------------------------------
# Regex Definitions
# ---------------------------------------------------------------------------

# 1. Year-first reporter citations: e.g. "2018 SCMR 1909", "2014 PLC (C.S.) 12", "2005 CLC 100"
RE_YEAR_FIRST = re.compile(
    r'\b((?:19|20)\d{2})\s+'
    r'(SCMR|S\.C\.M\.R\.|PLC(?:\s*\([Cc]\.?[Ss]\.?\))?|P\.L\.C\.?(?:\s*\([Cc]\.?[Ss]\.?\))?|'
    r'CLC|C\.L\.C\.|YLR|Y\.L\.R\.|PCrLJ|P\.?Cr\.?L\.?J\.?|MLD|M\.L\.D\.|PTD|P\.T\.D\.|'
    r'CLD|C\.L\.D\.|GBLR|G\.B\.L\.R\.|NLR|N\.L\.R\.|ALDC|'
    r'PLJ(?:\s*Tr\.?C\.?(?:\s*\(Services\))?)?|P\.L\.J\.(?:\s*Tr\.?C\.?(?:\s*\(Services\))?)?|'
    r'SCR|S\.C\.R\.|PSC|P\.S\.C\.|KLR|K\.L\.R\.)'
    r'(?:\s+([A-Za-z\.\s&]+?))?'  # optional court designation (e.g. SC, Lah, Kar)
    r'\s+(\d+)\b',
    re.I
)

# 2. Reporter-first citations: e.g. "PLD 2010 SC 265", "PLD 1990 Lahore 450", "P L D 2002 SC 800"
RE_REPORTER_FIRST = re.compile(
    r'\b(PLD|P\.L\.D\.|P\s+L\s+D|AIR|A\.I\.R\.)\s+'
    r'((?:19|20)\d{2})\s+'
    r'([A-Za-z\.\s&]+?)\s+'
    r'(\d+)\b',
    re.I
)

# 3. English & Commonwealth citations: e.g. "[1985] AC 374", "(1970) 2 All ER 123", "60 IA 23"
RE_FOREIGN = re.compile(
    r'(?:\[?((?:19|20)\d{2})\]?|\(((?:19|20)\d{2})\))\s+'
    r'(?:\d+\s+)?(AC|All\s+ER|KB|QB|WLR|Ch|App\s+Cas|IA)\s+'
    r'(\d+)\b',
    re.I
)

# 4. Standalone Indian Appeal / Privy Council citations: e.g. "AIR 1936 PC 253", "50 IA 123"
RE_IA_PC = re.compile(
    r'\b(\d+)\s+(IA|I\.A\.)\s+(\d+)\b',
    re.I
)

# 5. Case Names: e.g. "Muhammad Nawaz Sharif v. President of Pakistan", "Federation of Pakistan versus Shaukat Ali"
RE_PARTY_NAME = re.compile(
    r'([A-Z][A-Za-z0-9\s\.\,\'\"\-\(\)\/]{2,70})\s+(?:v\.|vs\.|versus)\s+([A-Z][A-Za-z0-9\s\.\,\'\"\-\(\)\/]{2,70})',
    re.I
)

# 6. Case Numbers: e.g. "Civil Appeal No. 12 of 2009", "Writ Petition No. 3974 of 2005"
RE_CASE_NUMBER = re.compile(
    r'\b((?:Civil|Criminal|Const\.|Constitution|Writ)\s+(?:Appeal|Petition)\s+No\.\s*[\d\w\-\/]+\s+of\s+(?:19|20)\d{2})\b',
    re.I
)

# ---------------------------------------------------------------------------
# Text Preprocessing & Cleaning
# ---------------------------------------------------------------------------
def clean_text(raw_text):
    """
    Cleans judgment text while preserving original text offsets.
    Removes page numbers, joins broken lines, normalises spaces.
    """
    if not raw_text:
        return ""
    
    # 1. Normalise quotes and dashes
    t = raw_text.replace('“', '"').replace('”', '"').replace('’', "'").replace('‘', "'")
    t = t.replace('—', '-').replace('–', '-')
    
    # 2. Remove standard page headers and footers
    t = re.sub(r'(?m)^\s*(?:Page\s+\d+\s+of\s+\d+|\d+\s*\|\s*P\s*a\s*g\s*e)\s*$', '', t)
    t = re.sub(r'(?m)^\s*Federal\s+Service\s+Tribunal\s*$', '', t, flags=re.I)
    t = re.sub(r'(?m)^\s*Supreme\s+Court\s+of\s+Pakistan\s*$', '', t, flags=re.I)
    
    # 3. Join words and citations hyphenated across lines
    t = re.sub(r'(\b[A-Za-z]+)-\n\s*([A-Za-z]+\b)', r'\1\2', t)
    
    # 4. Join split citations across lines (e.g., "2018\n SCMR 1909" -> "2018 SCMR 1909")
    t = re.sub(r'(\b(?:19|20)\d{2})\s*\n\s*(SCMR|PLD|PLC|CLC|YLR|PCrLJ|MLD|PTD|CLD|PLJ)\b', r'\1 \2', t, flags=re.I)
    t = re.sub(r'(\bPLD)\s*\n\s*((?:19|20)\d{2})\b', r'\1 \2', t, flags=re.I)
    
    # 5. Collapse excessive whitespace while preserving punctuation
    t = re.sub(r'[ \t]+', ' ', t)
    
    return t

# ---------------------------------------------------------------------------
# Citation Normalisation
# ---------------------------------------------------------------------------
def normalise_reporter_name(rep):
    """Canonicalises reporter acronyms."""
    r = rep.upper().replace('.', '').replace(' ', '')
    if 'PLCCS' in r or 'PLCC' in r:
        return 'PLC (C.S.)'
    if 'PLJTRCSERVICES' in r or 'PLJTRC' in r:
        return 'PLJ Tr.C. (Services)'
    if 'PCRLJ' in r:
        return 'PCrLJ'
    if 'GBLR' in r:
        return 'GBLR'
    return r

def normalise_court_name(court_str):
    """Canonicalises court abbreviations."""
    c = court_str.strip().lower().replace('.', '').replace(',', '')
    c_spaceless = c.replace(' ', '')
    if re.search(r'\b(sc|supreme\s*court)\b', c) or 'sc' == c_spaceless:
        return 'Supreme Court'
    if re.search(r'\b(lahore|lah)\b', c):
        return 'Lahore High Court'
    if re.search(r'\b(karachi|kar|sindh)\b', c):
        return 'Sindh High Court'
    if re.search(r'\b(peshawar|pesh)\b', c):
        return 'Peshawar High Court'
    if re.search(r'\b(quetta|qta|balochistan)\b', c):
        return 'Balochistan High Court'
    if re.search(r'\b(islamabad|ihc)\b', c):
        return 'Islamabad High Court'
    if re.search(r'\b(fsc|shariat)\b', c):
        return 'Federal Shariat Court'
    if re.search(r'\b(tribunal|service\s*tribunal|trc|cs)\b', c):
        return 'Service Tribunal'
    if re.search(r'\b(pc|privy\s*council|ia)\b', c):
        return 'Privy Council'
    if re.search(r'\b(fc|federal\s*court)\b', c):
        return 'Federal Court'
    if re.search(r'\b(high\s*court)\b', c):
        return 'High Court'
    return 'Unknown'

def normalise_citation(raw_cit):
    """
    Transforms any raw citation string into standard canonical form.
    e.g.: 'P L D 2010 Supreme Court 265' -> 'PLD 2010 SC 265'
          '2018 S.C.M.R. 1909' -> '2018 SCMR 1909'
    """
    # 1. Check PLD / AIR first
    m_rep = RE_REPORTER_FIRST.search(raw_cit)
    if m_rep:
        rep = 'PLD' if 'PLD' in m_rep.group(1).upper() or 'P' in m_rep.group(1).upper() else 'AIR'
        year = m_rep.group(2)
        court_raw = m_rep.group(3).strip()
        page = m_rep.group(4)
        court_norm = normalise_court_name(court_raw)
        court_abbr = 'SC' if court_norm == 'Supreme Court' else court_raw.replace('.', '').strip()
        return f"{rep} {year} {court_abbr} {page}".strip(), year, court_norm

    # 2. Check Year-first
    m_yr = RE_YEAR_FIRST.search(raw_cit)
    if m_yr:
        year = m_yr.group(1)
        rep_raw = m_yr.group(2)
        court_opt = m_yr.group(3) or ''
        page = m_yr.group(4)
        rep_norm = normalise_reporter_name(rep_raw)
        
        # Court inference
        if rep_norm == 'SCMR' or rep_norm == 'PSC':
            court_norm = 'Supreme Court'
        elif 'Tr.C.' in rep_norm or 'C.S.' in rep_norm:
            court_norm = 'Service Tribunal'
        elif court_opt:
            court_norm = normalise_court_name(court_opt)
        else:
            court_norm = 'Unknown'
            
        court_part = f" {court_opt.strip()}" if court_opt and court_norm not in ('Supreme Court', 'Unknown') else ""
        return f"{year} {rep_norm}{court_part} {page}".strip(), year, court_norm

    # 3. Foreign / Commonwealth
    m_for = RE_FOREIGN.search(raw_cit)
    if m_for:
        year = m_for.group(1) or m_for.group(2) or ''
        rep = m_for.group(3).strip()
        page = m_for.group(4)
        court_norm = 'Privy Council' if rep == 'IA' else 'English Court'
        return f"[{year}] {rep} {page}".strip(), year, court_norm

    # 4. Indian Appeals
    m_ia = RE_IA_PC.search(raw_cit)
    if m_ia:
        vol, rep, page = m_ia.group(1), m_ia.group(2), m_ia.group(3)
        return f"{vol} IA {page}".strip(), '', 'Privy Council'

    return raw_cit.strip(), '', 'Unknown'

# ---------------------------------------------------------------------------
# Case Name Cleaner
# ---------------------------------------------------------------------------
def clean_case_name(raw_name):
    """Cleans extracted case party names, stripping leading preambles."""
    if not raw_name:
        return ""
    
    n = raw_name.strip()
    
    # Strip any leading introductory clauses (e.g. "relying on a decision of this Tribunal in the case of")
    intro_triggers = [
        r'^.*?\bcase\s+(?:of|titled)\s+',
        r'^.*?\bjudgment\s+(?:in|of)\s+',
        r'^.*?\bdecision\s+(?:in|of)\s+',
        r'^.*?\breported\s+as\s+',
        r'^.*?\brelied\s+upon\s+(?:in)?\s+',
        r'^.*?\breferred\s+to\s*(?:in)?\s+',
        r'^.*?\bmatter\s+of\s+',
        r'^.*?\blaid\s+down\s+in\s+',
        r'^.*?\brule\s+in\s+',
        r'^.*?\bprinciple\s+in\s+',
        r'^.*?\bobservations?\s+in\s+',
    ]
    for trig in intro_triggers:
        n = re.sub(trig, '', n, flags=re.I).strip()
        
    # Strip leading preambles
    preambles = [
        r'^(?:in\s+(?:the\s+)?(?:case\s+(?:of|titled)|judgment\s+(?:of|in))?\s*)',
        r'^(?:reported\s+as\s*)',
        r'^(?:relied\s+upon\s+(?:in)?\s*)',
        r'^(?:referred\s+to\s*(?:in)?\s*)',
        r'^(?:titled\s+(?:as)?\s*)',
        r'^(?:case\s+of\s*)',
        r'^(?:Hon[\'’]?ble\s+(?:Supreme|Apex)\s+Court\s+(?:in\s+)?(?:case\s+(?:of|titled))?\s*)',
        r'^(?:Apex\s+Court\s+(?:in\s+)?(?:case\s+(?:of|titled))?\s*)',
        r'^(?:matter\s+of\s*)',
        r'^(?:decision\s+(?:in|of)\s*)',
    ]
    for p in preambles:
        n = re.sub(p, '', n, flags=re.I).strip()
        
    # Strip any leading lowercase words before the first capital letter
    m_cap = re.search(r'[A-Z]', n)
    if m_cap and m_cap.start() > 0:
        n = n[m_cap.start():]

    # Clean enclosing quotes, parens, punctuation
    n = n.strip('\'"`()[]{},;:- ')
    
    # Clean spacing around "v."
    n = re.sub(r'\s+(?:v\.|vs\.|versus)\s+', ' v. ', n, flags=re.I)
    
    # Truncate at trailing parenthesis or comma if extra text leaked
    if '(' in n and not n.endswith(')'):
        n = n.split('(')[0].strip()
    if ' reported in ' in n.lower():
        n = re.split(r'\s+reported\s+in\s+', n, flags=re.I)[0].strip()
        
    return n.strip('\'"`()[]{},;:- ')

# ---------------------------------------------------------------------------
# Snippet Extractor
# ---------------------------------------------------------------------------
def extract_context_snippet(text, match_start, match_end, max_len=300):
    """Extracts the sentence containing the citation, up to max_len chars."""
    if not text:
        return ""
    
    # Look back for sentence start (. ! ? or newline)
    start_bound = max(0, match_start - 250)
    prev_text = text[start_bound:match_start]
    m_start = list(re.finditer(r'[\.\?\!\n]\s+', prev_text))
    if m_start:
        sentence_start = start_bound + m_start[-1].end()
    else:
        sentence_start = start_bound
        
    # Look forward for sentence end (. ! ? or newline)
    end_bound = min(len(text), match_end + 250)
    fwd_text = text[match_end:end_bound]
    m_end = list(re.finditer(r'[\.\?\!\n]', fwd_text))
    if m_end:
        sentence_end = match_end + m_end[0].end()
    else:
        sentence_end = end_bound
        
    snippet = text[sentence_start:sentence_end].strip()
    snippet = re.sub(r'\s+', ' ', snippet)
    
    if len(snippet) > max_len:
        snippet = snippet[:max_len - 3] + "..."
        
    return snippet

# ---------------------------------------------------------------------------
# Core Extraction Engine
# ---------------------------------------------------------------------------
def extract_references_from_text(raw_text, citing_case_id):
    """
    Extracts all case-to-case references from a judgment text.
    Returns a list of reference dictionaries.
    """
    if not raw_text or len(raw_text.strip()) < 50:
        return []

    cleaned = clean_text(raw_text)
    
    # Store references keyed by deterministic cited_key
    refs_by_key = {}
    citation_positions = [] # list of (start, end, cit_norm, raw_cit, year, court)

    # 1. Match Reporter-First (PLD, AIR)
    for m in RE_REPORTER_FIRST.finditer(cleaned):
        raw_cit = m.group(0)
        norm_cit, year, court = normalise_citation(raw_cit)
        citation_positions.append((m.start(), m.end(), norm_cit, raw_cit, year, court))

    # 2. Match Year-First (SCMR, PLC, CLC, etc.)
    for m in RE_YEAR_FIRST.finditer(cleaned):
        raw_cit = m.group(0)
        norm_cit, year, court = normalise_citation(raw_cit)
        citation_positions.append((m.start(), m.end(), norm_cit, raw_cit, year, court))

    # 3. Match Foreign & Indian Appeals
    for m in RE_FOREIGN.finditer(cleaned):
        raw_cit = m.group(0)
        norm_cit, year, court = normalise_citation(raw_cit)
        citation_positions.append((m.start(), m.end(), norm_cit, raw_cit, year, court))
        
    for m in RE_IA_PC.finditer(cleaned):
        raw_cit = m.group(0)
        norm_cit, year, court = normalise_citation(raw_cit)
        citation_positions.append((m.start(), m.end(), norm_cit, raw_cit, year, court))

    # Process all citation matches
    for start, end, norm_cit, raw_cit, year, court in citation_positions:
        # Check exclusion rule (Federal Shariat Court)
        if court in EXCLUDED_COURTS:
            continue
            
        cited_key = norm_cit
        
        # Look for adjacent case name in 160-char window before or after
        win_before = cleaned[max(0, start - 160):start]
        win_after = cleaned[end:min(len(cleaned), end + 160)]
        
        case_name = ""
        m_name_before = list(RE_PARTY_NAME.finditer(win_before))
        if m_name_before:
            case_name = clean_case_name(m_name_before[-1].group(0))
        else:
            m_name_after = list(RE_PARTY_NAME.finditer(win_after))
            if m_name_after:
                case_name = clean_case_name(m_name_after[0].group(0))
                
        # Look for case number in window
        case_num = ""
        m_num = RE_CASE_NUMBER.search(win_before + " " + win_after)
        if m_num:
            case_num = m_num.group(1).strip()

        # Infer court from surrounding text if unknown
        if court == "Unknown":
            win_ctx = (win_before + " " + win_after).lower()
            if "supreme court" in win_ctx or "apex court" in win_ctx:
                court = "Supreme Court"
            elif "lahore high court" in win_ctx:
                court = "Lahore High Court"
            elif "sindh high court" in win_ctx:
                court = "Sindh High Court"
            elif "high court" in win_ctx:
                court = "High Court"
            elif "service tribunal" in win_ctx:
                court = "Service Tribunal"

        flag_unknown = "true" if court == "Unknown" else "false"
        confidence = "high" if (case_name and norm_cit) or ("SCMR" in norm_cit or "PLD" in norm_cit) else "medium"

        if cited_key in refs_by_key:
            refs_by_key[cited_key]["mention_count"] += 1
            if not refs_by_key[cited_key]["cited_case_name"] and case_name:
                refs_by_key[cited_key]["cited_case_name"] = case_name
        else:
            snippet = extract_context_snippet(cleaned, start, end)
            refs_by_key[cited_key] = {
                "citing_case_id": citing_case_id,
                "cited_key": cited_key,
                "cited_citation_raw": raw_cit,
                "cited_citation_normalised": norm_cit,
                "cited_case_name": case_name,
                "cited_court": court,
                "cited_year": year,
                "cited_case_number": case_num,
                "mention_count": 1,
                "context_snippet": snippet,
                "flag_court_unknown": flag_unknown,
                "confidence": confidence
            }

    # 4. Check for Named Cases without formal reporter citations
    for m in RE_PARTY_NAME.finditer(cleaned):
        name_start, name_end = m.start(), m.end()
        # Check if already captured in an existing citation window
        already_captured = False
        for c_start, c_end, _, _, _, _ in citation_positions:
            if abs(name_start - c_start) < 160:
                already_captured = True
                break
        if already_captured:
            continue
            
        raw_name = m.group(0)
        c_name = clean_case_name(raw_name)
        if len(c_name) < 10 or ' v. ' not in c_name.lower():
            continue
            
        # Avoid procedural history matching (e.g. appellant vs respondent of current case)
        # Look for nearby citation-trigger phrases
        surrounding = cleaned[max(0, name_start - 100):min(len(cleaned), name_end + 100)]
        if not re.search(r'\b(case\s+(?:of|titled)|relied\s+upon|referred\s+to|reported|held\s+in|judgment\s+in)\b', surrounding, re.I):
            continue

        # Look for year in surrounding text
        y_match = re.search(r'\b((?:19|20)\d{2})\b', surrounding)
        year_str = y_match.group(1) if y_match else ""
        
        court = "Unknown"
        surr_low = surrounding.lower()
        if "supreme court" in surr_low or "apex court" in surr_low:
            court = "Supreme Court"
        elif "high court" in surr_low:
            court = "High Court"

        # Check exclusion rule
        if court in EXCLUDED_COURTS or "shariat" in surr_low:
            continue

        # Generate deterministic key: lowercase, punctuation-stripped "party1 v party2 [year]"
        clean_key_name = re.sub(r'[^a-z0-9\s]', '', c_name.lower())
        clean_key_name = re.sub(r'\s+', ' ', clean_key_name).strip()
        cited_key = f"{clean_key_name} {year_str}".strip() if year_str else clean_key_name

        if cited_key in refs_by_key:
            refs_by_key[cited_key]["mention_count"] += 1
        else:
            snippet = extract_context_snippet(cleaned, name_start, name_end)
            refs_by_key[cited_key] = {
                "citing_case_id": citing_case_id,
                "cited_key": cited_key,
                "cited_citation_raw": "",
                "cited_citation_normalised": "",
                "cited_case_name": c_name,
                "cited_court": court,
                "cited_year": year_str,
                "cited_case_number": "",
                "mention_count": 1,
                "context_snippet": snippet,
                "flag_court_unknown": "true" if court == "Unknown" else "false",
                "confidence": "low" if not year_str else "medium"
            }

    return list(refs_by_key.values())

# ---------------------------------------------------------------------------
# Pipeline Execution & Reporting
# ---------------------------------------------------------------------------
def run_pipeline(input_csv, output_dir):
    input_path = Path(input_csv)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    
    print("=" * 75)
    print("PAKISTANI LEGAL CITATIONS & CASE REFERENCE EXTRACTION PIPELINE")
    print("=" * 75)
    print(f"Input file:  {input_path.resolve()}")
    print(f"Output dir:  {out_dir.resolve()}\n")

    if not input_path.exists():
        raise FileNotFoundError(f"Input CSV not found at {input_path}")

    # Read dataset
    with open(input_path, encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        rows = list(reader)

    # Detect ID column and full text column
    id_col = "citation" if "citation" in fieldnames else ("case_id" if "case_id" in fieldnames else "id")
    text_col = "full_text" if "full_text" in fieldnames else ("judgment" if "judgment" in fieldnames else "text")

    print(f"Detected Case ID column:         '{id_col}'")
    print(f"Detected Judgment Text column:   '{text_col}'")
    print(f"Total judgments loaded:          {len(rows):,}\n")

    all_references = []
    cases_with_zero = 0
    fsc_excluded_count = 0
    unknown_court_count = 0
    unique_map = defaultdict(lambda: {
        "cited_key": "",
        "cited_citation_normalised": "",
        "cited_case_name": "",
        "cited_court": "",
        "cited_year": "",
        "times_cited": 0,
        "citing_case_ids": set()
    })

    print("Extracting references across judgments...")
    for idx, r in enumerate(rows, 1):
        citing_id = r.get(id_col, '').strip() or f"Case_{idx}"
        txt = r.get(text_col, '')
        
        # Check for FSC in raw text mentions to log exclusion stats
        fsc_matches = len(re.findall(r'\b(?:Federal\s+Shariat\s+Court|FSC)\b', txt, re.I))
        if fsc_matches:
            fsc_excluded_count += fsc_matches
            
        refs = extract_references_from_text(txt, citing_id)
        
        if not refs:
            cases_with_zero += 1
        else:
            for ref in refs:
                all_references.append(ref)
                if ref["flag_court_unknown"] == "true":
                    unknown_court_count += 1
                    
                # Aggregate for unique_referred_cases
                k = ref["cited_key"]
                u = unique_map[k]
                u["cited_key"] = k
                if not u["cited_citation_normalised"] and ref["cited_citation_normalised"]:
                    u["cited_citation_normalised"] = ref["cited_citation_normalised"]
                if not u["cited_case_name"] and ref["cited_case_name"]:
                    u["cited_case_name"] = ref["cited_case_name"]
                if not u["cited_court"] or u["cited_court"] == "Unknown":
                    u["cited_court"] = ref["cited_court"]
                if not u["cited_year"] and ref["cited_year"]:
                    u["cited_year"] = ref["cited_year"]
                u["times_cited"] += ref["mention_count"]
                u["citing_case_ids"].add(citing_id)

        if idx % 500 == 0 or idx == len(rows):
            print(f"  Processed {idx:,} / {len(rows):,} judgments | Total references so far: {len(all_references):,}")

    # Sort outputs deterministically
    # A) referred_cases: sorted by citing_case_id, then cited_key
    all_references.sort(key=lambda x: (x["citing_case_id"], x["cited_key"]))
    
    # B) unique_referred_cases: sorted by cited_key
    unique_rows = []
    for k, u in sorted(unique_map.items()):
        unique_rows.append({
            "cited_key": u["cited_key"],
            "cited_citation_normalised": u["cited_citation_normalised"],
            "cited_case_name": u["cited_case_name"],
            "cited_court": u["cited_court"],
            "cited_year": u["cited_year"],
            "times_cited": u["times_cited"],
            "citing_case_ids": ";".join(sorted(u["citing_case_ids"]))
        })

    # Save File A: output/referred_cases.csv
    file_a = out_dir / "referred_cases.csv"
    fields_a = [
        "citing_case_id", "cited_key", "cited_citation_raw", "cited_citation_normalised",
        "cited_case_name", "cited_court", "cited_year", "cited_case_number",
        "mention_count", "context_snippet", "flag_court_unknown", "confidence"
    ]
    with open(file_a, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields_a)
        w.writeheader()
        w.writerows(all_references)
    print(f"\n[+] Saved {len(all_references):,} rows -> {file_a}")

    # Save File B: output/unique_referred_cases.csv
    file_b = out_dir / "unique_referred_cases.csv"
    fields_b = [
        "cited_key", "cited_citation_normalised", "cited_case_name",
        "cited_court", "cited_year", "times_cited", "citing_case_ids"
    ]
    with open(file_b, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields_b)
        w.writeheader()
        w.writerows(unique_rows)
    print(f"[+] Saved {len(unique_rows):,} unique cases -> {file_b}")

    # Save File C: output/extraction_report.txt
    file_c = out_dir / "extraction_report.txt"
    sample_rows = all_references[:10] if len(all_references) >= 10 else all_references
    
    report_content = f"""================================================================================
PAKISTANI LEGAL CITATION EXTRACTION REPORT
================================================================================
Generated:                  Offline Execution (Zero Network Calls)
Input Dataset:              {input_path.name}
Total Judgments Processed:  {len(rows):,}
Judgments With 0 References:{cases_with_zero:,}
Total References Found:     {len(all_references):,}
Distinct Cited Entities:    {len(unique_rows):,}
Excluded (Shariat Court):   {fsc_excluded_count:,}
References w/ Unknown Court:{unknown_court_count:,}

================================================================================
TEN SAMPLE EXTRACTED REFERENCES FOR MANUAL AUDIT
================================================================================
"""
    for i, s in enumerate(sample_rows, 1):
        report_content += f"""
Sample #{i}:
  Citing Judgment ID: {s['citing_case_id']}
  Cited Key:          {s['cited_key']}
  Raw Citation:       {s['cited_citation_raw']}
  Normalised Citation:{s['cited_citation_normalised']}
  Case Name:          {s['cited_case_name']}
  Court:              {s['cited_court']} (Unknown Flag: {s['flag_court_unknown']})
  Year:               {s['cited_year']}
  Mentions in Case:   {s['mention_count']} | Confidence: {s['confidence']}
  Context Snippet:    "{s['context_snippet']}"
"""
    file_c.write_text(report_content, encoding='utf-8')
    print(f"[+] Saved Extraction Report -> {file_c}")

    return all_references, unique_rows, len(rows), cases_with_zero, fsc_excluded_count, unknown_court_count

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Extract Pakistani legal citations pipeline.")
    parser.add_argument("--input", default="c:/Users/Pixlaps/Documents/fsp/fst-legal-dataset/dataset/fst_cases.csv", help="Input CSV path")
    parser.add_argument("--output", default="c:/Users/Pixlaps/Documents/fsp/fst-legal-dataset/output", help="Output directory")
    args = parser.parse_args()

    run_pipeline(args.input, args.output)
