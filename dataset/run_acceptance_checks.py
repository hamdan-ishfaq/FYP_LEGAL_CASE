import csv
import random
import sys
from pathlib import Path

csv.field_size_limit(sys.maxsize)

INPUT_CSV = Path("c:/Users/Pixlaps/Documents/fsp/fst-legal-dataset/dataset/fst_cases.csv")
OUT_DIR = Path("c:/Users/Pixlaps/Documents/fsp/fst-legal-dataset/output")
FILE_REFERRED = OUT_DIR / "referred_cases.csv"
FILE_UNIQUE = OUT_DIR / "unique_referred_cases.csv"
FILE_CODE = Path("c:/Users/Pixlaps/Documents/fsp/fst-legal-dataset/dataset/extract_references_pipeline.py")

print("=" * 75)
print("SECTION 7: ACCEPTANCE CHECKS EXECUTION")
print("=" * 75)

# Load input dataset
with open(INPUT_CSV, encoding='utf-8') as f:
    in_reader = csv.DictReader(f)
    input_rows = list(in_reader)
    input_citations = set(r['citation'].strip() for r in input_rows if r.get('citation'))
    input_ids = set(r['id'].strip() for r in input_rows if r.get('id'))
    valid_citing_ids = input_citations | input_ids

# Load referred_cases.csv
with open(FILE_REFERRED, encoding='utf-8') as f:
    ref_rows = list(csv.DictReader(f))

# Load unique_referred_cases.csv
with open(FILE_UNIQUE, encoding='utf-8') as f:
    uniq_rows = list(csv.DictReader(f))

# Check 1: Every citing_case_id in referred_cases.csv exists in the input dataset
invalid_citing_ids = [r['citing_case_id'] for r in ref_rows if r['citing_case_id'] not in valid_citing_ids]
check1 = len(invalid_citing_ids) == 0
print(f"Check 1: Every citing_case_id exists in input dataset? -> {'PASS' if check1 else 'FAIL'} (Invalid: {len(invalid_citing_ids)})")

# Check 2: No row has cited_court equal to the Federal Shariat Court
fsc_courts = [r['cited_court'] for r in ref_rows if 'shariat' in r.get('cited_court', '').lower() or r.get('cited_court') == 'FSC']
check2 = len(fsc_courts) == 0
print(f"Check 2: No row has cited_court == Federal Shariat Court? -> {'PASS' if check2 else 'FAIL'} (Found: {len(fsc_courts)})")

# Check 3: No row has an empty cited_key
empty_keys = [r for r in ref_rows if not r.get('cited_key', '').strip()]
check3 = len(empty_keys) == 0
print(f"Check 3: No row has an empty cited_key? -> {'PASS' if check3 else 'FAIL'} (Empty: {len(empty_keys)})")

# Check 4: unique_referred_cases.csv contains no duplicate cited_key values
keys = [r['cited_key'] for r in uniq_rows]
dup_keys = len(keys) - len(set(keys))
check4 = dup_keys == 0
print(f"Check 4: unique_referred_cases.csv has no duplicate keys? -> {'PASS' if check4 else 'FAIL'} (Duplicates: {dup_keys})")

# Check 5: The code contains no network calls
code_text = FILE_CODE.read_text(encoding='utf-8')
net_keywords = ['urllib.request', 'requests.get', 'requests.post', 'httpx', 'aiohttp', 'socket', 'urllib3']
net_found = [kw for kw in net_keywords if kw in code_text]
check5 = len(net_found) == 0
print(f"Check 5: Code contains no network calls (100% offline)? -> {'PASS' if check5 else 'FAIL'} (Network libraries: {net_found})")

# Check 6: Print manual-review table of 20 random rows
print("\n" + "=" * 75)
print("CHECK 6: MANUAL-REVIEW TABLE OF 20 RANDOM EXTRACTED REFERENCES")
print("=" * 75)

random.seed(42)  # Deterministic seed for reproducible review
sample_20 = random.sample(ref_rows, 20) if len(ref_rows) >= 20 else ref_rows

for idx, r in enumerate(sample_20, 1):
    print(f"\n[Row {idx:02d}]")
    print(f"  Citing Case ID:    {r['citing_case_id']}")
    print(f"  Cited Key:         {r['cited_key']}")
    print(f"  Raw Citation:      {r['cited_citation_raw'] or '(Named Case)'}")
    print(f"  Normalised:        {r['cited_citation_normalised']}")
    print(f"  Case Name:         {r['cited_case_name'] or '(Not specified in text)'}")
    print(f"  Court:             {r['cited_court']} | Year: {r['cited_year']} | Mentions: {r['mention_count']} | Confidence: {r['confidence']}")
    print(f"  Context Snippet:   \"{r['context_snippet']}\"")
