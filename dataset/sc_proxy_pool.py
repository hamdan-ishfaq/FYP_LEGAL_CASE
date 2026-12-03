"""
sc_proxy_pool.py
================
Hard-timeout thread-safe multi-protocol proxy manager & HTTP fetch helper for Supreme Court collection.

Key guarantees:
  - Uses ONLY the new high-frequency GitHub/CDN raw feeds, ProxyScrape v4 / CDN JSON, Geonode API,
    and expanded protocol feeds (HTTP, HTTPS-CONNECT, SOCKS4, SOCKS5).
  - Never reads any .log files and never loads legacy proxies.
  - Never falls back to direct local IP: every target request requires an explicit proxy via curl.exe -x.
  - Normalizes scheme prefixes (`line.split("://")[-1]`) before port filtering and sanitizes
    bogon/loopback/private/reserved IPs via `ipaddress.ip_address(ip).is_global`.
"""

import concurrent.futures
import ipaddress
import json
import random
import re
import subprocess
import threading
import time
import urllib.request
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).parent
VERIFIED_PROXIES_FILE = HERE / "sc_verified_proxies_v2.txt"
BASE_URL = "https://pakistancaselaw.com"
CURL_BIN = "curl.exe"

PREFERRED_PORTS = {
    "8888", "8011", "8003", "8009", "8081", "8017", "10084", "10372",
    "10611", "10000", "10333", "9443", "8080", "3128", "18080", "8089", "1081", "8049",
}

# (tier, default_scheme, url)
# Tier 1: pre-filtered / high-signal feeds; Tier 2: high-frequency & large protocol aggregators
TEXT_PROXY_FEEDS = [
    # ProxyScrape v4 live text endpoint (elite + SSL)
    (1, "http", "https://api.proxyscrape.com/v4/free-proxy-list/get?request=display_proxies&proxy_format=ipport&format=text&protocol=http&anonymity=elite&ssl=yes"),
    # monosans/proxy-list (all protocol files)
    (1, "http", "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt"),
    (1, "socks5", "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/socks5.txt"),
    (1, "socks4", "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/socks4.txt"),
    (1, "http", "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies_anonymous/http.txt"),
    (1, "http", "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies_geolocation/http.txt"),
    # zloi-user/hideip.me
    (1, "http", "https://raw.githubusercontent.com/zloi-user/hideip.me/main/https.txt"),
    (1, "http", "https://raw.githubusercontent.com/zloi-user/hideip.me/main/http.txt"),
    (1, "socks5", "https://raw.githubusercontent.com/zloi-user/hideip.me/main/socks5.txt"),
    # vakhov/fresh-proxy-list
    (1, "http", "https://raw.githubusercontent.com/vakhov/fresh-proxy-list/master/https.txt"),
    (1, "http", "https://raw.githubusercontent.com/vakhov/fresh-proxy-list/master/http.txt"),
    (1, "socks5", "https://raw.githubusercontent.com/vakhov/fresh-proxy-list/master/socks5.txt"),
    # IPLocate (validated every 30 minutes)
    (1, None, "https://raw.githubusercontent.com/iplocate/free-proxy-list/main/all-proxies.txt"),
    (1, "socks5", "https://raw.githubusercontent.com/iplocate/free-proxy-list/main/protocols/socks5.txt"),
    # roosterkid/openproxylist (all protocol files)
    (1, "http", "https://raw.githubusercontent.com/roosterkid/openproxylist/main/HTTPS_RAW.txt"),
    (1, "socks5", "https://raw.githubusercontent.com/roosterkid/openproxylist/main/SOCKS5_RAW.txt"),
    (1, "socks4", "https://raw.githubusercontent.com/roosterkid/openproxylist/main/SOCKS4_RAW.txt"),
    # Proxifly (refreshed every 5 minutes via jsDelivr CDN)
    (2, "http", "https://cdn.jsdelivr.net/gh/proxifly/free-proxy-list@main/proxies/protocols/http/data.txt"),
    (2, "http", "https://cdn.jsdelivr.net/gh/proxifly/free-proxy-list@main/proxies/protocols/https/data.txt"),
    (2, "socks5", "https://cdn.jsdelivr.net/gh/proxifly/free-proxy-list@main/proxies/protocols/socks5/data.txt"),
    (2, None, "https://cdn.jsdelivr.net/gh/proxifly/free-proxy-list@main/proxies/countries/US/data.txt"),
    # ErcinDedeoglu/proxies (hourly checked)
    (2, "http", "https://raw.githubusercontent.com/ErcinDedeoglu/proxies/main/proxies/http.txt"),
    (2, "http", "https://raw.githubusercontent.com/ErcinDedeoglu/proxies/main/proxies/https.txt"),
    (2, "socks5", "https://raw.githubusercontent.com/ErcinDedeoglu/proxies/main/proxies/socks5.txt"),
    # Other aggregators
    (2, "http", "https://raw.githubusercontent.com/zevtyardt/proxy-list/main/http.txt"),
    (2, "http", "https://raw.githubusercontent.com/ArrayIterator/proxy-lists/main/proxies/https.txt"),
    # TheSpeedX/PROXY-List (all protocol files)
    (2, "http", "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt"),
    (2, "socks5", "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/socks5.txt"),
    (2, "socks4", "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/socks4.txt"),
    # sunny9577/proxy-scraper (all protocol files)
    (2, "http", "https://raw.githubusercontent.com/sunny9577/proxy-scraper/master/generated/http_proxies.txt"),
    (2, "socks5", "https://raw.githubusercontent.com/sunny9577/proxy-scraper/master/generated/socks5_proxies.txt"),
    (2, "socks4", "https://raw.githubusercontent.com/sunny9577/proxy-scraper/master/generated/socks4_proxies.txt"),
]

PROXYSCRAPE_CDN_JSON = "https://cdn.jsdelivr.net/gh/proxyscrape/free-proxy-list@main/proxies/all/data.json"
GEONODE_API_URL = "https://proxylist.geonode.com/api/proxy-list?limit=500&page=1&sort_by=lastChecked&sort_type=desc&protocols=http%2Chttps%2Csocks5"

PROFILES = [
    {
        "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "sec_ch_ua": '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
        "platform": '"Windows"',
    },
    {
        "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
        "sec_ch_ua": '"Chromium";v="125", "Google Chrome";v="125", "Not-A.Brand";v="99"',
        "platform": '"Windows"',
    },
    {
        "ua": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "sec_ch_ua": '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
        "platform": '"macOS"',
    },
    {
        "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 Edg/124.0.0.0",
        "sec_ch_ua": '"Chromium";v="124", "Microsoft Edge";v="124", "Not-A.Brand";v="99"',
        "platform": '"Windows"',
    },
]

_IP_PORT_RE = re.compile(r"^(\d{1,3}(?:\.\d{1,3}){3}):(\d{1,5})(?:[:/].*)?$")


def _map_curl_scheme(raw_scheme, default_scheme="http"):
    """Maps proxy list protocol labels to curl.exe proxy URL schemes."""
    s = (raw_scheme or default_scheme or "http").lower().strip()
    if s in ("socks5", "socks5h"):
        return "socks5h"
    if s in ("socks4", "socks4a"):
        return "socks4a"
    return "http"


def normalize_proxy_line(raw_line, default_scheme="http", force_scheme=False):
    """
    Normalizes a raw proxy entry (`ip:port`, `scheme://ip:port`, or `ip:port:Country`)
    into `curl_scheme://ip:port`, stripping prefixes before port filtering and dropping
    non-global/bogon/loopback IPs via `ipaddress.ip_address(ip).is_global`.
    """
    line = (raw_line or "").strip()
    if not line or line.startswith("#"):
        return None

    raw_scheme = None
    if "://" in line:
        raw_scheme = line.split("://", 1)[0].lower().strip()
    # Integration note: strip scheme prefix before running port-exclusion filter
    host_part = line.split("://")[-1].strip()
    if not host_part:
        return None
    host_token = host_part.split()[0]

    m = _IP_PORT_RE.match(host_token)
    if not m:
        return None
    ip_str, port_str = m.group(1), m.group(2)

    try:
        addr = ipaddress.ip_address(ip_str)
        if addr.version != 4 or not addr.is_global:
            return None
        port = int(port_str)
        if port <= 0 or port > 65535:
            return None
    except ValueError:
        return None

    if port_str not in PREFERRED_PORTS and (port == 80 or port <= 1000):
        return None

    chosen_scheme = default_scheme if (force_scheme and default_scheme) else (raw_scheme or default_scheme or "http")
    curl_scheme = _map_curl_scheme(chosen_scheme, default_scheme)
    return f"{curl_scheme}://{ip_str}:{port}"


def _fetch_url_text(url, timeout=10):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def harvest_proxy_candidates(exclude=None):
    """
    Concurrently harvests and prioritizes proxy candidates from all configured
    JSON APIs and high-frequency GitHub/CDN raw feeds.
    """
    seen = set(exclude or ())
    tier1_high = []
    tier1_rest = []
    tier2_pref = []
    tier2_other = []

    def add_candidate(bucket, normalized):
        if normalized and normalized not in seen:
            seen.add(normalized)
            bucket.append(normalized)

    def fetch_json_feeds():
        t1_json = []
        t2_json = []
        # 1. ProxyScrape CDN JSON mirror
        try:
            items = json.loads(_fetch_url_text(PROXYSCRAPE_CDN_JSON, timeout=12))
            items.sort(key=lambda x: (-(x.get("uptime_percent") or 0), x.get("latency_ms") or 99999))
            for item in items:
                up = item.get("uptime_percent") or 0
                if up < 40:
                    continue
                ip = str(item.get("ip", "")).strip()
                port = str(item.get("port", "")).strip()
                proto = str(item.get("protocol", "http")).lower()
                norm = normalize_proxy_line(f"{proto}://{ip}:{port}")
                if norm:
                    (t1_json if up >= 65 else t2_json).append(norm)
        except Exception:
            pass

        # 2. Geonode Free Proxy API
        try:
            payload = json.loads(_fetch_url_text(GEONODE_API_URL, timeout=12))
            rows = payload.get("data", [])
            rows.sort(key=lambda x: (-(x.get("upTime") or 0), x.get("latency") or 99999))
            for item in rows:
                up = item.get("upTime") or 0
                if up < 40:
                    continue
                ip = str(item.get("ip", "")).strip()
                port = str(item.get("port", "")).strip()
                protos = [str(p).lower() for p in (item.get("protocols") or ["http"])]
                proto = "socks5" if "socks5" in protos else ("http" if ("http" in protos or "https" in protos) else protos[0])
                norm = normalize_proxy_line(f"{proto}://{ip}:{port}")
                if norm:
                    (t1_json if up >= 75 else t2_json).append(norm)
        except Exception:
            pass
        return t1_json, t2_json

    def fetch_text_feed(spec):
        tier, default_scheme, url = spec
        items = []
        force_scheme = default_scheme == "http" and (
            "https.txt" in url or "HTTPS_RAW.txt" in url or "/protocols/https/" in url
        )
        try:
            raw = _fetch_url_text(url, timeout=10)
            for line in raw.splitlines():
                norm = normalize_proxy_line(line, default_scheme=default_scheme or "http", force_scheme=force_scheme)
                if norm:
                    items.append(norm)
        except Exception:
            pass
        return tier, url, items

    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        json_fut = ex.submit(fetch_json_feeds)
        text_futs = [ex.submit(fetch_text_feed, spec) for spec in TEXT_PROXY_FEEDS]

        t1_json, t2_json = json_fut.result()
        for norm in t1_json:
            add_candidate(tier1_high, norm)

        tier1_feeds = []
        tier2_feeds = []
        for fut in text_futs:
            tier, url, items = fut.result()
            if "api.proxyscrape.com/v4/" in url:
                for norm in items:
                    add_candidate(tier1_high, norm)
            elif tier == 1:
                tier1_feeds.append(items)
            else:
                tier2_feeds.append(items)

        # Interleave Tier 1 feeds round-robin so one large file does not starve others
        max_len = max((len(lst) for lst in tier1_feeds), default=0)
        for idx in range(max_len):
            for lst in tier1_feeds:
                if idx < len(lst):
                    add_candidate(tier1_rest, lst[idx])

        for norm in t2_json:
            add_candidate(tier2_pref, norm)

        for lst in tier2_feeds:
            for norm in lst:
                port_s = norm.rsplit(":", 1)[1]
                bucket = tier2_pref if port_s in PREFERRED_PORTS else tier2_other
                add_candidate(bucket, norm)

    random.shuffle(tier2_pref)
    random.shuffle(tier2_other)
    ordered = tier1_high + tier1_rest + tier2_pref + tier2_other
    return ordered


def _curl_fetch(url, proxy, timeout=9):
    """Hard-deadline proxy fetch via curl.exe. Never runs without an explicit proxy."""
    if not proxy:
        return 0, ""
    proxy_arg = proxy if "://" in proxy else f"http://{proxy}"
    p = random.choice(PROFILES)
    cmd = [
        CURL_BIN,
        "-s", "-L", "--compressed",
        "--connect-timeout", "4",
        "--max-time", str(timeout),
        "-x", proxy_arg,
        "-A", p["ua"],
        "-H", "Accept: text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "-H", random.choice(["Accept-Language: en-US,en;q=0.9", "Accept-Language: en-GB,en;q=0.9"]),
        "-H", "Upgrade-Insecure-Requests: 1",
        "-H", "Sec-Fetch-Dest: document",
        "-H", "Sec-Fetch-Mode: navigate",
        "-H", "Sec-Fetch-Site: none",
        "-H", "Sec-Fetch-User: ?1",
        "-H", f"sec-ch-ua: {p['sec_ch_ua']}",
        "-H", "sec-ch-ua-mobile: ?0",
        "-H", f"sec-ch-ua-platform: {p['platform']}",
        "-w", "\n__CURL_CODE__:%{http_code}",
        url,
    ]
    startupinfo = None
    if hasattr(subprocess, "STARTUPINFO"):
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            timeout=timeout + 2,
            startupinfo=startupinfo,
        )
        out = proc.stdout or b""
        if b"__CURL_CODE__:" in out:
            body_b, code_b = out.rsplit(b"\n__CURL_CODE__:", 1)
            code_str = code_b.decode("ascii", errors="ignore").strip()
            code = int(code_str) if code_str.isdigit() else 0
            return code, body_b.decode("utf-8", errors="ignore")
        return 0, ""
    except subprocess.TimeoutExpired:
        return 0, ""
    except Exception:
        return 0, ""


class ConcurrentProxyManager:
    """Thread-safe scoring multi-protocol proxy pool with non-blocking feed replenishment."""

    def __init__(self, per_proxy_cooldown=1.6, min_proven=16, probe_url=None):
        self.lock = threading.Lock()
        self.per_proxy_cooldown = per_proxy_cooldown
        self.min_proven = min_proven
        self.probe_url = probe_url or f"{BASE_URL}/case/104436/"
        self.proxies = []
        self.scores = defaultdict(int)
        self.dead = set()
        self.in_use = set()
        self.cooldown_until = defaultdict(float)
        self.refreshing = False
        self.mirror_cursor = 0
        self.mirror_candidates = []
        self.mirror_fetched_at = 0.0
        self._load_initial()

    def _load_initial(self):
        # Load only previously verified v2 proxies (never legacy proxies.txt or .log files)
        if VERIFIED_PROXIES_FILE.exists():
            for line in VERIFIED_PROXIES_FILE.read_text(encoding="utf-8", errors="ignore").splitlines():
                norm = normalize_proxy_line(line)
                if norm and norm not in self.scores:
                    self.proxies.append(norm)
                    self.scores[norm] = 5

        proven_c = sum(1 for p in self.proxies if self.scores[p] >= 1)
        print(f"[ProxyManager] Loaded {len(self.proxies)} v2 candidates ({proven_c} pre-verified).", flush=True)

    def _save_verified_cache(self):
        with self.lock:
            proven = [p for p in self.proxies if p not in self.dead and self.scores[p] >= 1]
            proven.sort(key=lambda p: self.scores[p], reverse=True)
        try:
            lines = ["# Verified live v2 proxies (multi-protocol)"] + proven
            VERIFIED_PROXIES_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
        except Exception:
            pass

    def _fetch_mirrors(self):
        with self.lock:
            known = {p for p in self.proxies if p not in self.dead}
        self.mirror_candidates = harvest_proxy_candidates(exclude=known)
        self.mirror_cursor = 0
        self.mirror_fetched_at = time.time()
        print(f"[ProxyManager] Harvested {len(self.mirror_candidates):,} fresh v2 candidates.", flush=True)

    def _probe_one(self, proxy):
        code, html = _curl_fetch(self.probe_url, proxy, timeout=6)
        if code == 200 and '<section class="body"' in html:
            return proxy
        return None

    def replenish(self, batch_size=350, desired_new=35):
        with self.lock:
            if self.refreshing:
                return
            self.refreshing = True

        try:
            verified = []
            for _attempt in range(2):
                with self.lock:
                    untested = [p for p in self.proxies if p not in self.dead and self.scores[p] == 0][:batch_size]
                    for p in untested:
                        self.dead.add(p)

                if len(untested) < 150:
                    if (
                        not self.mirror_candidates
                        or self.mirror_cursor >= len(self.mirror_candidates)
                        or (time.time() - self.mirror_fetched_at) > 600
                    ):
                        self._fetch_mirrors()
                    slice_end = self.mirror_cursor + batch_size
                    untested.extend(self.mirror_candidates[self.mirror_cursor:slice_end])
                    self.mirror_cursor = slice_end

                if not untested:
                    break

                print(f"[ProxyManager] Probing {len(untested)} candidates concurrently...", flush=True)
                ex = concurrent.futures.ThreadPoolExecutor(max_workers=60)
                try:
                    futs = {ex.submit(self._probe_one, p): p for p in untested}
                    for fut in concurrent.futures.as_completed(futs, timeout=22):
                        try:
                            res = fut.result()
                            if res:
                                verified.append(res)
                                if len(verified) >= desired_new:
                                    break
                        except Exception:
                            pass
                except concurrent.futures.TimeoutError:
                    pass
                finally:
                    ex.shutdown(wait=False, cancel_futures=True)

                if len(verified) >= desired_new:
                    break

            if not verified and not self.mirror_candidates:
                with self.lock:
                    self.dead.clear()
                    for p in self.proxies:
                        self.scores[p] = max(self.scores[p], 0)
                return

            with self.lock:
                for p in verified:
                    if p not in self.scores:
                        self.proxies.append(p)
                    self.dead.discard(p)
                    self.scores[p] = 6
                    self.cooldown_until[p] = 0.0
            if verified:
                self._save_verified_cache()
            print(f"[ProxyManager] Promoted {len(verified)} verified live proxies!", flush=True)
        finally:
            with self.lock:
                self.refreshing = False

    def acquire_proxy(self, exclude=None):
        exclude = exclude or set()
        deadline = time.time() + 75.0
        while time.time() < deadline:
            need_replenish = False
            is_refreshing = False
            with self.lock:
                now = time.time()
                live_proven = [p for p in self.proxies if p not in self.dead and self.scores[p] >= 1]
                ready_non_cooled = [p for p in live_proven if self.cooldown_until[p] <= now]

                if (len(live_proven) < self.min_proven or len(ready_non_cooled) < 6) and not self.refreshing:
                    need_replenish = True
                is_refreshing = self.refreshing

                candidates = [
                    p for p in ready_non_cooled
                    if p not in exclude and p not in self.in_use
                ]
                if candidates:
                    candidates.sort(key=lambda p: self.scores[p] + random.uniform(0, 0.35), reverse=True)
                    chosen = candidates[0]
                    self.in_use.add(chosen)
                    if need_replenish:
                        threading.Thread(target=self.replenish, daemon=True).start()
                    return chosen

            if need_replenish:
                self.replenish()
            elif is_refreshing:
                time.sleep(0.5)
            else:
                time.sleep(0.3)
        return None

    def release_proxy(self, proxy, success, penalty=1, cooldown_override=None):
        if not proxy:
            return
        with self.lock:
            self.in_use.discard(proxy)
            now = time.time()
            if success:
                self.scores[proxy] = min(self.scores[proxy] + 2, 30)
                self.dead.discard(proxy)
                self.cooldown_until[proxy] = now + self.per_proxy_cooldown
            else:
                self.scores[proxy] -= penalty
                if self.scores[proxy] <= 0:
                    self.dead.add(proxy)
                self.cooldown_until[proxy] = now + (cooldown_override or 2.0)

    def stats(self):
        with self.lock:
            now = time.time()
            live = [p for p in self.proxies if p not in self.dead]
            proven = [p for p in live if self.scores[p] >= 1]
            ready = sum(1 for p in proven if self.cooldown_until[p] <= now)
            top = sorted(proven, key=lambda p: self.scores[p], reverse=True)[:3]
            top_str = ", ".join(f"{p}(s={self.scores[p]})" for p in top)
            return len(live), len(proven), ready, top_str


def fetch_url_via_proxy(url, pm, marker='<section class="body"', max_retries=6, timeout=9):
    """Fetches a URL using pm with hard-timeout curl.exe across distinct proxies."""
    tried = set()
    for _ in range(max_retries):
        proxy = pm.acquire_proxy(exclude=tried)
        if not proxy:
            break
        tried.add(proxy)
        code, html = _curl_fetch(url, proxy, timeout=timeout)
        if code == 200 and marker in html:
            pm.release_proxy(proxy, success=True)
            return html, proxy, 200
        elif code == 404:
            pm.release_proxy(proxy, success=True)
            return None, proxy, 404
        elif code == 429:
            pm.release_proxy(proxy, success=False, penalty=3, cooldown_override=180.0)
        elif code == 403:
            pm.release_proxy(proxy, success=False, penalty=10)
        else:
            pm.release_proxy(proxy, success=False, penalty=4)
    return None, None, 0
