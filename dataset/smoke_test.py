"""
smoke_test.py  –  Verify the scraper works on 3 cases before the full run.
"""
import asyncio, json, csv, re
from html import unescape
from pathlib import Path
from playwright.async_api import async_playwright

CSV_FILE = Path(__file__).parent / "fst_cases.csv"

TAG_RE = re.compile(r'<[^>]+>')

def strip_tags(s):
    s = TAG_RE.sub(' ', s)
    s = unescape(s)
    s = re.sub(r'\s+', ' ', s)
    return s.strip()

def extract_full_text(html):
    m = re.search(r'<section class="body"[^>]*>(.*?)</section>', html, re.DOTALL)
    if m:
        return strip_tags(m.group(1))
    m = re.search(r'<div[^>]*class="[^"]*judgment[^"]*"[^>]*>(.*?)</div>', html, re.DOTALL | re.I)
    if m:
        return strip_tags(m.group(1))
    return ""

def extract_outcome(html):
    m = re.search(r'<div class="p-more">(.*?)</div>', html, re.DOTALL)
    if not m:
        return ""
    text = strip_tags(m.group(1))
    om = re.search(r'Result:\s*(.+)', text, re.I)
    if not om:
        return ""
    r = om.group(1).strip().lower()
    if 'allow' in r: return 'allowed'
    if 'dismiss' in r: return 'dismissed'
    if 'partly' in r or 'partial' in r: return 'partly allowed'
    return om.group(1).strip()

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
]

async def main():
    # Pick 3 missing cases
    rows = list(csv.DictReader(open(CSV_FILE, encoding='utf-8-sig')))
    targets = [r for r in rows if not r.get('full_text','').strip() and r.get('site_id','').strip()][:3]

    print(f"Smoke-testing {len(targets)} cases...\n")

    import random
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True, args=[
            "--no-sandbox",
            "--disable-blink-features=AutomationControlled",
        ])
        for t in targets:
            ua  = random.choice(USER_AGENTS)
            ctx = await browser.new_context(
                user_agent=ua,
                viewport={"width": 1366, "height": 768},
                locale="en-US",
                timezone_id="Asia/Karachi",
            )
            page = await ctx.new_page()
            await page.add_init_script("Object.defineProperty(navigator,'webdriver',{get:()=>undefined})")

            url = t['source_url'].strip()
            print(f"  → {url}")
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=30_000)
                try:
                    await page.wait_for_selector('section.body', timeout=12_000)
                except:
                    pass
                html     = await page.content()
                ft       = extract_full_text(html)
                outcome  = extract_outcome(html)
                print(f"    id={t['id']} site_id={t['site_id']}")
                print(f"    outcome : {outcome!r}")
                print(f"    full_text chars : {len(ft)}")
                if ft:
                    preview = ft[:200].replace('\n',' ')
                    print(f"    preview : {preview}...")
                    print(f"    STATUS  : ✅ OK")
                else:
                    # Dump what sections exist
                    sections = re.findall(r'<section[^>]*>', html)
                    print(f"    sections found: {sections}")
                    divs = re.findall(r'<div class="[^"]+">', html)[:10]
                    print(f"    top divs      : {divs}")
                    print(f"    STATUS  : ⚠️  Empty body – check selectors")
            except Exception as e:
                print(f"    STATUS  : ❌ Error – {e}")
            finally:
                await ctx.close()
            print()

        await browser.close()

asyncio.run(main())
