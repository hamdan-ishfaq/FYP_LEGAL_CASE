import urllib.request, re

url = "https://pakistancaselaw.com/case/237298/"
req = urllib.request.Request(url, headers={
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
})

try:
    with urllib.request.urlopen(req, timeout=10) as r:
        html = r.read().decode("utf-8", errors="ignore")
        print("HTML length:", len(html))
        m = re.search(r'<section class="body"[^>]*>(.*?)</section>', html, re.DOTALL)
        if m:
            print("Judgment body found! Length:", len(m.group(1)))
            # Clean tags
            clean = re.sub(r'<[^>]+>', ' ', m.group(1))
            print("Preview:", clean[:300].strip())
        else:
            print("No <section class=body> found.")
            if "Bulk downloading" in html or "Bulk reading" in html:
                print("Ban detected in HTML!")
            else:
                print("HTML preview:", html[:300])
except Exception as e:
    print("Error:", e)
