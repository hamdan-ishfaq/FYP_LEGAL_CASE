import csv
import re
import sys

csv.field_size_limit(sys.maxsize)

rows = list(csv.DictReader(open('c:/Users/Pixlaps/Documents/fsp/fst-legal-dataset/dataset/fst_cases.csv', encoding='utf-8')))

# Comprehensive Pakistani citation regex patterns
# 1. Standard YEAR REPORTER PAGE: e.g. 2018 SCMR 1909, 2014 PLC (C.S.) 12, 2005 CLC 100
# 2. PLD YEAR COURT PAGE: e.g. PLD 2010 SC 265, PLD 1990 Lahore 450
# 3. YEAR PLD COURT PAGE: e.g. 2010 PLD SC 265
# 4. PLJ YEAR COURT PAGE / YEAR PLJ PAGE
# 5. AIR YEAR COURT PAGE / YEAR AIR COURT PAGE
# 6. Case number: Civil Appeal No. X of YYYY, Writ Petition No. X of YYYY

regex_year_first = re.compile(
    r'\b((?:19|20)\d{2})\s+'
    r'(SCMR|S\.C\.M\.R\.|PLC(?:\s*\([Cc]\.?[Ss]\.?\))?|P\.L\.C\.?(?:\s*\([Cc]\.?[Ss]\.?\))?|'
    r'CLC|C\.L\.C\.|YLR|Y\.L\.R\.|PCrLJ|P\.?Cr\.?L\.?J\.?|MLD|M\.L\.D\.|PTD|P\.T\.D\.|'
    r'CLD|C\.L\.D\.|GBLR|G\.B\.L\.R\.|NLR|N\.L\.R\.|ALDC|PLJ(?:\s*Tr\.?C\.?(?:\s*\(Services\))?)?|'
    r'P\.L\.J\.(?:\s*Tr\.?C\.?(?:\s*\(Services\))?)?|SCR|S\.C\.R\.|PSC|P\.S\.C\.|KLR|K\.L\.R\.)'
    r'(?:\s+([A-Za-z\.\s&]+?))?'  # optional court or section
    r'\s+(\d+)\b',
    re.I
)

regex_pld_first = re.compile(
    r'\b(PLD|P\.L\.D\.|P\s+L\s+D)\s+'
    r'((?:19|20)\d{2})\s+'
    r'([A-Za-z\.\s&]+?)\s+'
    r'(\d+)\b',
    re.I
)

regex_air = re.compile(
    r'\b(AIR|A\.I\.R\.)\s+'
    r'((?:19|20)\d{2})\s+'
    r'([A-Za-z\.\s&]+?)\s+'
    r'(\d+)\b',
    re.I
)

regex_appeal_no = re.compile(
    r'\b((?:Civil|Criminal|Const\.|Constitution|Writ)\s+(?:Appeal|Petition)\s+No\.\s*[\d\w\-\/]+\s+of\s+(?:19|20)\d{2})\b',
    re.I
)

found_citations = []
for r in rows[:100]:
    txt = r.get('full_text', '')
    if not txt:
        continue
    for m in regex_year_first.finditer(txt):
        found_citations.append(m.group(0))
    for m in regex_pld_first.finditer(txt):
        found_citations.append(m.group(0))
    for m in regex_air.finditer(txt):
        found_citations.append(m.group(0))

print(f"Total citations found in first 100 cases: {len(found_citations)}")
print("Sample citations:")
for c in found_citations[:20]:
    print("  *", c)
