import urllib.request
import gzip
import re
import sqlite3
import json
import time
from html import unescape
from pathlib import Path

HERE = Path(".")
DB_FILE = HERE / "fst.db"
SNAP_DIR = HERE / "snapshots"

# 1. Fetch live elite proxies
print("1. Fetching fresh elite proxies from Proxyscrape...", flush=True)
candidate_proxies = []
for country in ["US", "DE", "GB", "FR", "NL", "CA", "SG", "JP"]:
    url = f"https://api.proxyscrape.com/v2/?request=displayproxies&protocol=http&timeout=4000&country={country}&ssl=yes&anonymity=elite&simplified=true"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            lines = r.read().decode('utf-8', errors='ignore').strip().splitlines()
            for l in lines:
                p = l.strip()
                if p and ":" in p and p not in candidate_proxies:
                    candidate_proxies.append(p)
    except:
        pass

print(f"Total candidate proxies: {len(candidate_proxies)}", flush=True)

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

TAG_RE = re.compile(r'<[^>]+>')
def strip_tags(s):
    return re.sub(r'\s+', ' ', TAG_RE.sub(' ', unescape(s))).strip()

# Target failed cases
target_sids = [122174, 122163, 122151, 122046, 121937, 121818]
print(f"\n2. Testing Adaptive Strategy on {len(target_sids)} failed cases...", flush=True)

conn = sqlite3.connect(DB_FILE)
cur = conn.cursor()

working_pool = []
proxy_idx = 0
recovered = []

for sid in target_sids:
    url = f"https://pakistancaselaw.com/case/{sid}/"
    case_success = False
    print(f"\nProcessing failed case site_id={sid} ...", flush=True)
    
    # Try working pool first
    for wp in list(working_pool):
        handlers = [urllib.request.ProxyHandler({'http': f'http://{wp}', 'https': f'http://{wp}'})]
        opener = urllib.request.build_opener(*handlers)
        req = urllib.request.Request(url, headers=headers)
        try:
            with opener.open(req, timeout=6) as resp:
                raw = resp.read()
                enc = resp.info().get('Content-Encoding', '')
                html = gzip.decompress(raw).decode('utf-8', errors='ignore') if enc == 'gzip' else raw.decode('utf-8', errors='ignore')
                if '<section class="body"' in html:
                    m = re.search(r'<section class="body"[^>]*>(.*?)</section>', html, re.DOTALL)
                    ft = strip_tags(m.group(1)) if m else ""
                    if len(ft) > 30:
                        om = re.search(r'Result:\s*([^\n<]+)', html, re.I)
                        out = om.group(1).strip() if om else ""
                        (SNAP_DIR / f"{sid}.html").write_text(html, encoding='utf-8', errors='replace')
                        cur.execute("UPDATE cases SET full_text=?, outcome=?, enriched=1, updated_at=datetime('now') WHERE site_id=?", (ft, out, sid))
                        conn.commit()
                        print(f"  -> SUCCESS via cached proxy {wp}: {len(ft)} chars, outcome={out!r}", flush=True)
                        recovered.append(sid)
                        case_success = True
                        break
        except Exception:
            working_pool.remove(wp)
            
    if case_success:
        continue
        
    # Explore candidate proxies until one works
    attempts = 0
    while proxy_idx < len(candidate_proxies) and attempts < 25:
        p = candidate_proxies[proxy_idx]
        proxy_idx += 1
        attempts += 1
        
        handlers = [urllib.request.ProxyHandler({'http': f'http://{p}', 'https': f'http://{p}'})]
        opener = urllib.request.build_opener(*handlers)
        req = urllib.request.Request(url, headers=headers)
        try:
            with opener.open(req, timeout=5) as resp:
                raw = resp.read()
                enc = resp.info().get('Content-Encoding', '')
                html = gzip.decompress(raw).decode('utf-8', errors='ignore') if enc == 'gzip' else raw.decode('utf-8', errors='ignore')
                if '<section class="body"' in html:
                    m = re.search(r'<section class="body"[^>]*>(.*?)</section>', html, re.DOTALL)
                    ft = strip_tags(m.group(1)) if m else ""
                    if len(ft) > 30:
                        om = re.search(r'Result:\s*([^\n<]+)', html, re.I)
                        out = om.group(1).strip() if om else ""
                        (SNAP_DIR / f"{sid}.html").write_text(html, encoding='utf-8', errors='replace')
                        cur.execute("UPDATE cases SET full_text=?, outcome=?, enriched=1, updated_at=datetime('now') WHERE site_id=?", (ft, out, sid))
                        conn.commit()
                        print(f"  -> SUCCESS via fresh proxy {p}: {len(ft)} chars, outcome={out!r}", flush=True)
                        if p not in working_pool:
                            working_pool.insert(0, p)
                        recovered.append(sid)
                        case_success = True
                        break
        except Exception:
            pass

print(f"\n=== TEST RESULTS ON FAILED CASES ===", flush=True)
print(f"Successfully recovered: {len(recovered)} / {len(target_sids)}", flush=True)
print(f"Recovered site_ids: {recovered}", flush=True)
print(f"Active working proxies found: {working_pool}", flush=True)
