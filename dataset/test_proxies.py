"""Quick proxy validation test — runs independently."""
import asyncio, random, re, urllib.request
from playwright.async_api import async_playwright

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
]

BAN_MSGS = [
    "Bulk downloading is not permitted",
    "Bulk reading of judgments by scripts is not permitted",
]

PROXY_SOURCES = [
    "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=http&timeout=5000&country=all&ssl=yes&anonymity=elite&simplified=true",
    "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=http&timeout=5000&country=all&ssl=yes&anonymity=anonymous&simplified=true",
    "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt",
    "https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/https.txt",
    "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt",
    "https://raw.githubusercontent.com/clarketm/proxy-list/master/proxy-list-raw.txt",
]

def fetch_all():
    seen, result = set(), []
    for src in PROXY_SOURCES:
        try:
            req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0"})
            data = urllib.request.urlopen(req, timeout=12).read().decode("utf-8", errors="ignore")
            for m in re.finditer(r'(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}:\d{2,5})', data):
                px = m.group(1)
                if px not in seen:
                    seen.add(px); result.append(px)
            print(f"  {src[:55]}... total={len(result)}")
        except Exception as e:
            print(f"  FAILED {src[:55]}: {e}")
    return result

async def test_proxy(browser, px):
    # Step 1: httpbin connectivity
    try:
        ctx = await browser.new_context(proxy={"server": f"http://{px}"},
            user_agent=random.choice(USER_AGENTS), ignore_https_errors=True)
        page = await ctx.new_page()
        await page.goto("http://httpbin.org/ip", wait_until="domcontentloaded", timeout=12000)
        h1 = await page.content()
        await ctx.close()
        if '"origin"' not in h1 and 'ip' not in h1.lower():
            return px, "step1_fail"
    except Exception as e:
        return px, f"step1_err:{type(e).__name__}"

    # Step 2: target site
    try:
        ctx = await browser.new_context(proxy={"server": f"http://{px}"},
            user_agent=random.choice(USER_AGENTS), ignore_https_errors=True)
        page = await ctx.new_page()
        await page.goto("https://pakistancaselaw.com/case/237298/",
                        wait_until="domcontentloaded", timeout=14000)
        h2 = await page.content()
        await ctx.close()
        if any(b in h2 for b in BAN_MSGS):
            return px, "banned"
        if len(h2) < 3000:
            return px, f"short:{len(h2)}"
        return px, "OK"
    except Exception as e:
        return px, f"step2_err:{type(e).__name__}"

async def main():
    print("Fetching proxies…")
    raw = fetch_all()
    random.shuffle(raw)
    batch = raw[:200]
    print(f"\nTesting {len(batch)} proxies concurrently (25 at a time)…\n")

    sem = asyncio.Semaphore(25)
    good = []

    async def run(px):
        async with sem:
            return await test_proxy(browser, px)

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True, args=["--no-sandbox"])
        tasks = [asyncio.create_task(run(px)) for px in batch]
        for coro in asyncio.as_completed(tasks):
            px, status = await coro
            print(f"  {px:25s} → {status}")
            if status == "OK":
                good.append(px)
                if len(good) >= 10:
                    for t in tasks: t.cancel()
                    break
        await browser.close()

    print(f"\n{'='*50}")
    print(f"VALID proxies found: {len(good)}")
    for g in good:
        print(f"  {g}")

asyncio.run(main())
