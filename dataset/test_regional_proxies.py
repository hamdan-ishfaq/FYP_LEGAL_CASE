"""
test_regional_proxies.py
Fetch free HTTPS proxies from specific different regions/countries and test them with full browser headers.
"""
import urllib.request, json, gzip, re, time

REGIONS = ["US", "DE", "GB", "FR", "NL", "SG", "JP", "IN", "BR", "CA"]

def fetch_regional_proxies():
    proxies_by_region = {}
    for country in REGIONS:
        url = f"https://api.proxyscrape.com/v2/?request=displayproxies&protocol=http&timeout=5000&country={country}&ssl=yes&anonymity=elite&simplified=true"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                lines = resp.read().decode('utf-8', errors='ignore').strip().splitlines()
                clean = [l.strip() for l in lines if l.strip() and ":" in l]
                if clean:
                    proxies_by_region[country] = clean
                    print(f"Region {country}: found {len(clean)} proxies")
        except Exception as e:
            print(f"Region {country} fetch error: {e}")
    return proxies_by_region

if __name__ == "__main__":
    pools = fetch_regional_proxies()
    print("Total regions with proxies:", len(pools))
