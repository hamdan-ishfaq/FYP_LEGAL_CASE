import urllib.request
import gzip
import re
import json
import sqlite3
import time
from html import unescape
from pathlib import Path

HERE = Path(".")
DB_FILE = HERE / "fst.db"
SNAP_DIR = HERE / "snapshots"

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "sec-ch-ua": '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
    "Connection": "keep-alive"
}

# The 7 failed cases
sids = [122174, 122163, 122151, 122046, 121937, 121818, 163404]

# Proxy pool to try
working_proxies = [
    "159.65.27.1:10000",
    "2.28.105.45:8888",
    "174.75.34.109:80"
]

TAG_RE = re.compile(r'<[^>]+>')
def strip_tags(s):
    return re.sub(r'\s+', ' ', TAG_RE.sub(' ', unescape(s))).strip()

conn = sqlite3.connect(DB_FILE)
cur = conn.cursor()

print("=== RECOVERING FAILED CASES WITH NEW PROXY STRATEGY ===")
recovered = 0

for sid in sids:
    url = f"https://pakistancaselaw.com/case/{sid}/"
    success = False
    
    for proxy in working_proxies:
        handlers = [urllib.request.ProxyHandler({'http': f'http://{proxy}', 'https': f'http://{proxy}'})]
        opener = urllib.request.build_opener(*handlers)
        req = urllib.request.Request(url, headers=headers)
        
        try:
            with opener.open(req, timeout=8) as resp:
                raw = resp.read()
                enc = resp.info().get('Content-Encoding', '')
                html = gzip.decompress(raw).decode('utf-8', errors='ignore') if enc == 'gzip' else raw.decode('utf-8', errors='ignore')
                
                m = re.search(r'<section class="body"[^>]*>(.*?)</section>', html, re.DOTALL)
                if m:
                    ft = strip_tags(m.group(1))
                    if len(ft) > 30:
                        om = re.search(r'Result:\s*([^\n<]+)', html, re.I)
                        out = ""
                        if om:
                            r = om.group(1).strip().lower()
                            out = 'allowed' if 'allow' in r else 'dismissed' if 'dismiss' in r else om.group(1).strip()
                        
                        # Save snapshot
                        (SNAP_DIR / f"{sid}.html").write_text(html, encoding='utf-8', errors='replace')
                        
                        # Save to DB
                        cur.execute("UPDATE cases SET full_text=?, outcome=?, enriched=1, updated_at=datetime('now') WHERE site_id=?", (ft, out, sid))
                        conn.commit()
                        
                        print(f"  site_id {sid}: RECOVERED via {proxy}! Text len: {len(ft)} chars | Outcome: {out!r}")
                        recovered += 1
                        success = True
                        break
                    else:
                        print(f"  site_id {sid}: Body too short ({len(ft)} chars) via {proxy}")
                        # Could be stub case
                        success = True
                        break
        except Exception as e:
            # Try next proxy
            continue
        
        time.sleep(1.5)
        
    if not success:
        print(f"  site_id {sid}: Could not recover on this pass")
    time.sleep(2)

print(f"\nTotal Recovered: {recovered} / {len(sids)}")
