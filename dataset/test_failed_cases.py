import urllib.request
import gzip
import re
import time
from html import unescape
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

sids = [122174, 122163, 122151, 122046, 121937, 121818, 163404]

print("Testing direct fetch with Chrome Client Hints on all 7 failed cases:\n")

for sid in sids:
    url = f"https://pakistancaselaw.com/case/{sid}/"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            raw = resp.read()
            enc = resp.info().get('Content-Encoding', '')
            html = gzip.decompress(raw).decode('utf-8', errors='ignore') if enc == 'gzip' else raw.decode('utf-8', errors='ignore')
            
            m = re.search(r'<section class="body"[^>]*>(.*?)</section>', html, re.DOTALL)
            body_len = len(m.group(1).strip()) if m else 0
            
            om = re.search(r'Result:\s*([^\n<]+)', html, re.I)
            outcome = om.group(1).strip() if om else "None"
            
            print(f"site_id {sid}: SUCCESS | HTTP {resp.status} | Body chars: {body_len:6d} | Outcome: {outcome}")
    except Exception as e:
        print(f"site_id {sid}: FAILED -> {e}")
    
    time.sleep(2)  # gentle 2s delay
