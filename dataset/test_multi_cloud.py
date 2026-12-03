import urllib.request
import gzip
import re
import sys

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

test_proxies = [
    "20.98.234.24:8080",
    "20.33.10.79:9443",
    "51.81.22.6:18080",
    "159.65.27.1:10000",
    "174.75.34.109:80",
    "2.28.105.45:8888"
]

url = "https://pakistancaselaw.com/case/122174/"

for proxy in test_proxies:
    print(f"Testing {proxy} ...", end=" ", flush=True)
    handlers = [urllib.request.ProxyHandler({'http': f'http://{proxy}', 'https': f'http://{proxy}'})]
    opener = urllib.request.build_opener(*handlers)
    req = urllib.request.Request(url, headers=headers)
    try:
        with opener.open(req, timeout=5) as resp:
            raw = resp.read()
            enc = resp.info().get('Content-Encoding', '')
            html = gzip.decompress(raw).decode('utf-8', errors='ignore') if enc == 'gzip' else raw.decode('utf-8', errors='ignore')
            m = re.search(r'<section class="body"[^>]*>(.*?)</section>', html, re.DOTALL)
            body_len = len(m.group(1).strip()) if m else 0
            om = re.search(r'Result:\s*([^\n<]+)', html, re.I)
            outcome = om.group(1).strip() if om else ""
            print(f"SUCCESS! Status: {resp.status} | Body: {body_len} chars | Outcome: {outcome}", flush=True)
            break
    except Exception as e:
        print(f"FAILED ({type(e).__name__})", flush=True)
