import urllib.request, urllib.error, gzip, re

test_cases = [179998, 179649, 178684, 192791]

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

for sid in test_cases:
    url = f"https://pakistancaselaw.com/case/{sid}/"
    req = urllib.request.Request(url, headers=headers)
    print(f"\nFetching {url}...")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read()
            if resp.info().get('Content-Encoding') == 'gzip':
                content = gzip.decompress(raw).decode('utf-8', errors='ignore')
            else:
                content = raw.decode('utf-8', errors='ignore')
            m = re.search(r'<section class="body"[^>]*>(.*?)</section>', content, re.DOTALL)
            body_len = len(m.group(1)) if m else 0
            # Also extract citation
            cite_m = re.search(r'<div class="p-cite">([^<]+)</div>', content)
            cite = cite_m.group(1).strip() if cite_m else ""
            print(f"  -> HTTP {resp.getcode()} | Total len: {len(content)} | Citation: {cite} | Body len: {body_len}")
            if m:
                # clean text preview
                clean = re.sub(r'<[^>]+>', ' ', m.group(1))[:150].strip()
                print(f"     Preview: {clean}...")
            else:
                print(f"     Snippet: {content[:200]}")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="ignore")
        print(f"  -> HTTPError {e.code}: {body[:200]}")
    except Exception as e:
        print(f"  -> Error: {e}")
