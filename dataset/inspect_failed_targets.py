import re
from pathlib import Path

HERE = Path(".")
LOG_FILE = HERE / "regional_scrape_run.log"
log = LOG_FILE.read_text(encoding='utf-8', errors='ignore')

targets = ['163404', '122174', '122163', '122151', '122046', '121937', '121818']

for t in targets:
    pattern = rf'(\[\d+/\d+\]\s+.*site_id={t}.*?(?=\n\[\d+/\d+\]|\Z))'
    matches = re.findall(pattern, log, re.DOTALL)
    print(f"==================================================")
    print(f"CASE site_id={t} ({len(matches)} occurrences in log)")
    print(f"==================================================")
    for i, m in enumerate(matches, 1):
        print(f"--- Occurrence {i} ---")
        print(m.strip())
        print()
