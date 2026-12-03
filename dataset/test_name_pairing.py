import csv
import re
import sys

csv.field_size_limit(sys.maxsize)

rows = list(csv.DictReader(open('c:/Users/Pixlaps/Documents/fsp/fst-legal-dataset/dataset/fst_cases.csv', encoding='utf-8')))

VS_RE = re.compile(
    r'([A-Z][A-Za-z0-9\s\.\,\'\"\-\(\)\/]{2,60})\s+(?:v\.|vs\.|versus)\s+([A-Z][A-Za-z0-9\s\.\,\'\"\-\(\)\/]{2,60})',
    re.I
)

# Look for cases where citation and case name appear near each other
samples = []
for r in rows[:100]:
    txt = r.get('full_text', '')
    if not txt:
        continue
    # Find citations
    for m in re.finditer(r'\b(?:19|20)\d{2}\s+SCMR\s+\d+\b|\bPLD\s+(?:19|20)\d{2}\s+[A-Za-z\.\s]+\d+\b', txt):
        c_start, c_end = m.start(), m.end()
        cit = m.group(0)
        
        # Look backwards ~150 chars
        window_before = txt[max(0, c_start - 150):c_start]
        # Look forwards ~150 chars
        window_after = txt[c_end:min(len(txt), c_end + 150)]
        
        # Check window_before for party names
        name_match = list(VS_RE.finditer(window_before))
        name = ""
        if name_match:
            # Take the closest match before the citation
            last_m = name_match[-1]
            name = f"{last_m.group(1).strip()} v. {last_m.group(2).strip()}"
        else:
            name_match_after = list(VS_RE.finditer(window_after))
            if name_match_after:
                first_m = name_match_after[0]
                name = f"{first_m.group(1).strip()} v. {first_m.group(2).strip()}"
                
        if name:
            samples.append((cit, name))
            if len(samples) >= 15:
                break
    if len(samples) >= 15:
        break

print(f"Extracted {len(samples)} combined (Citation, Name) pairs:")
for c, n in samples:
    print(f"  Citation: {c:25} | Name: {n}")
