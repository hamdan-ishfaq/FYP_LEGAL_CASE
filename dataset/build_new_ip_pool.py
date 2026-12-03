import urllib.request
import re
import concurrent.futures
import time
from pathlib import Path

HERE = Path(__file__).parent
PROXIES_TXT = HERE / "proxies.txt"

# Preferred ports based on our analysis (8888, 8080, 8081, 8000-8025, 10000-11000, 3128, etc.)
PREFERRED_PORTS = {"8888", "8011", "8003", "8009", "8081", "8017", "10084", "10372", "10611", "10000", "10333", "9443", "8080", "3128", "18080"}

SOURCES = [
    "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt",
    "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt",
    "https://raw.githubusercontent.com/roosterkid/openproxylist/main/HTTPS_RAW.txt",
    "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=http&timeout=3000&country=US,GB,CA,DE,FR,NL&ssl=yes&anonymity=elite&simplified=true"
]

all_candidates = []
seen = set()

print("1. Fetching candidate proxies from open mirrors...", flush=True)

for url in SOURCES:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            lines = resp.read().decode('utf-8', errors='ignore').splitlines()
            count = 0
            for l in lines:
                p = l.strip()
                if p and ":" in p and p not in seen:
                    ip, port = p.split(":")
                    seen.add(p)
                    if port in PREFERRED_PORTS or (port != "80" and int(port) > 1000):
                        all_candidates.append(p)
                        count += 1
            print(f"  {url[:55]}... -> {count} proxies", flush=True)
    except Exception as e:
        print(f"  {url[:45]} failed: {e}", flush=True)

print(f"\nTotal curated candidate proxies: {len(all_candidates)}", flush=True)

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Connection": "close"
}

target_url = "https://pakistancaselaw.com/robots.txt"

def test_proxy(proxy):
    handlers = [urllib.request.ProxyHandler({'http': f'http://{proxy}', 'https': f'http://{proxy}'})]
    opener = urllib.request.build_opener(*handlers)
    req = urllib.request.Request(target_url, headers=headers)
    t0 = time.time()
    try:
        with opener.open(req, timeout=4) as resp:
            data = resp.read(150)
            elapsed = time.time() - t0
            # Check for valid HTTP 200 response from pakistancaselaw.com
            if resp.status == 200 and len(data) > 10:
                return (proxy, elapsed)
    except Exception:
        pass
    return None

print(f"\n2. Testing top 500 candidates concurrently against target site...", flush=True)
verified_live = []

test_batch = all_candidates[:500]

with concurrent.futures.ThreadPoolExecutor(max_workers=60) as executor:
    futures = {executor.submit(test_proxy, p): p for p in test_batch}
    for f in concurrent.futures.as_completed(futures):
        res = f.result()
        if res:
            proxy, latency = res
            verified_live.append((proxy, latency))
            print(f"  [LIVE] {proxy:22s} -> {latency:.2f}s latency", flush=True)
            if len(verified_live) >= 40:
                break

verified_live.sort(key=lambda x: x[1])
print(f"\n3. Total Verified Working Proxies: {len(verified_live)}", flush=True)

# Write to dataset/proxies.txt
with open(PROXIES_TXT, "w", encoding="utf-8") as f:
    f.write("# Verified live working proxies\n")
    for p, lat in verified_live:
        f.write(f"{p}\n")
    f.write("\n# Backup pool\n")
    for p in all_candidates[500:1500]:
        f.write(f"{p}\n")

print(f"Saved {len(verified_live)} verified proxies and 1000 backups to: {PROXIES_TXT.resolve()}", flush=True)
