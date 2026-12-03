import urllib.request
import gzip
import re
import time
from pathlib import Path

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

# Fetch fresh elite proxies right now
print("Fetching fresh elite proxies from proxyscrape...")
proxies = []
for country in ["US", "DE", "GB", "FR", "NL", "CA", "SG"]:
    url = f"https://api.proxyscrape.com/v2/?request=displayproxies&protocol=http&timeout=5000&country={country}&ssl=yes&anonymity=elite&simplified=true"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            lines = resp.read().decode('utf-8', errors='ignore').strip().splitlines()
            clean = [l.strip() for l in lines if l.strip() and ":" in l]
            proxies.extend(clean)
    except:
        pass

print(f"Total fresh elite proxies fetched: {len(proxies)}")

sids = [122174, 122163, 122151, 122046, 121937, 121818, 163404]

results = {}

for sid in sids:
    url = f"https://pakistancaselaw.com/case/{sid}/"
    success = False
    
    # Try proxies
    for proxy in proxies:
        handlers = [urllib.request.ProxyHandler({'http': f'http://{proxy}', 'https': f'http://{proxy}'})]
        opener = urllib.request.build_opener(*handlers)
        req = urllib.request.Request(url, headers=headers)
        try:
            with opener.open(req, timeout=6) as resp:
                raw = resp.read()
                enc = resp.info().get('Content-Encoding', '')
                html = gzip.decompress(raw).decode('utf-8', errors='ignore') if enc == 'gzip' else raw.decode('utf-8', errors='ignore')
                
                if '<section class="body"' in html:
                    m = re.search(r'<section class="body"[^>]*>(.*?)</section>', html, re.DOTALL)
                    body_len = len(m.group(1).strip()) if m else 0
                    om = re.search(r'Result:\s*([^\n<]+)', html, re.I)
                    outcome = om.group(1).strip() if om else ""
                    print(f"site_id {sid}: SUCCESS via {proxy} | Body: {body_len} chars | Outcome: {outcome}")
                    results[sid] = (body_len, outcome)
                    success = True
                    break
        except Exception as e:
            continue
            
    if not success:
        print(f"site_id {sid}: Still failed after trying proxies")

print("\n=== FINAL TEST RESULTS ===")
print(f"Succeeded: {len(results)} / {len(sids)}")
