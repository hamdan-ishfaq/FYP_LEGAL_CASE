import urllib.request, urllib.parse, re

queries = [
    '"2021 PLJ Tr.C. (Services) 32"',
    '"Ijaz Ahmed Bajwa" "Federal Service Tribunal"',
    '2021 PLJ Tr.C. Services 32 Ijaz Ahmed Bajwa'
]

for query in queries:
    url = 'https://html.duckduckgo.com/html/?q=' + urllib.parse.quote(query)
    req = urllib.request.Request(url, headers={
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
    })

    print(f"\nQuery: {query}")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            html = resp.read().decode('utf-8', errors='ignore')
            results = re.findall(r'<a class="result__snippet"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html, re.DOTALL)
            print(f"Results: {len(results)}")
            for href, desc in results[:4]:
                m = re.search(r'uddg=([^&]+)', href)
                clean_url = urllib.parse.unquote(m.group(1)) if m else href
                print("  URL :", clean_url)
                print("  Desc:", desc.strip()[:100])
    except Exception as e:
        print("  Error:", e)
