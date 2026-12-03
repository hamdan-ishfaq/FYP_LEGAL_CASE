"""
refresh_verified_proxies.py
===========================
Refreshes dataset/sc_verified_proxies_v2.txt by harvesting candidates from the
new high-frequency GitHub/CDN raw feeds, ProxyScrape v4 / CDN JSON, Geonode API,
and expanded protocol repos (with scheme prefix stripping & ipaddress.is_global
bogon sanitization), and probing them via curl.exe against pakistancaselaw.com.
Never uses direct IP and never reads any .log files.
"""

import concurrent.futures
import time
from pathlib import Path

from sc_proxy_pool import (
    BASE_URL,
    VERIFIED_PROXIES_FILE,
    _curl_fetch,
    harvest_proxy_candidates,
)

HERE = Path(__file__).parent


def test_proxy_case(proxy):
    t0 = time.time()
    code, html = _curl_fetch(f"{BASE_URL}/case/104436/", proxy, timeout=6)
    dt = time.time() - t0
    if code == 200 and '<section class="body"' in html:
        return (proxy, dt)
    return None


def refresh(max_test=800, target_live=45):
    print("1. Harvesting candidates from new proxy feeds (prefix-stripped + global-IP sanitized)...", flush=True)
    ordered = harvest_proxy_candidates()
    print(f"Total sanitized candidates harvested: {len(ordered):,}", flush=True)

    batch = ordered[:max_test]
    print(f"\n2. Testing up to {len(batch)} proxies concurrently via curl.exe against /case/104436/ ...", flush=True)
    verified = []
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=60)
    try:
        futs = {ex.submit(test_proxy_case, p): p for p in batch}
        for fut in concurrent.futures.as_completed(futs, timeout=45):
            res = fut.result()
            if res:
                verified.append(res)
                print(f"   [VERIFIED {len(verified):2d}] {res[0]:28s} ({res[1]:.2f}s)", flush=True)
                if len(verified) >= target_live:
                    break
    except concurrent.futures.TimeoutError:
        pass
    finally:
        ex.shutdown(wait=False, cancel_futures=True)

    verified.sort(key=lambda x: x[1])
    lines = ["# Verified live v2 proxies (multi-protocol)"] + [p for p, _ in verified]
    VERIFIED_PROXIES_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"\nSaved {len(verified)} verified /case/-tested proxies to {VERIFIED_PROXIES_FILE}", flush=True)
    return [p for p, _ in verified]


if __name__ == "__main__":
    refresh()
