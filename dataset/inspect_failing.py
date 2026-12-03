"""
Inspect HTML structure of a failing case to understand why body is empty.
"""
import asyncio
import re
from html import unescape
from playwright.async_api import async_playwright

FAILING_URLS = [
    "https://pakistancaselaw.com/case/179998/",
    "https://pakistancaselaw.com/case/179649/",
    "https://pakistancaselaw.com/case/178684/",
]

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"

async def inspect_url(browser, url):
    print(f"\n{'='*60}")
    print(f"URL: {url}")
    ctx = await browser.new_context(user_agent=UA, locale="en-US")
    page = await ctx.new_page()
    await page.add_init_script(
        "Object.defineProperty(navigator,'webdriver',{get:()=>undefined})"
    )
    try:
        await page.goto(url, wait_until="networkidle", timeout=30000)
        await asyncio.sleep(2)
        html = await page.content()

        # Title
        m = re.search(r'<title[^>]*>(.*?)</title>', html, re.DOTALL)
        print(f"Title : {m.group(1).strip() if m else 'N/A'}")
        print(f"HTML len: {len(html)}")

        # Key structural tags
        tags = re.findall(r'<(?:section|article|div)[^>]*class="([^"]*)"[^>]*>', html)
        print(f"Classes found: {list(dict.fromkeys(tags))[:25]}")

        # Look for section.body specifically
        has_body_section = bool(re.search(r'<section class="body"', html))
        print(f"Has <section class=body>: {has_body_section}")

        # Look for login/paywall indicators
        keywords = ['login', 'sign in', 'subscribe', 'paywall', 'register', 'free trial',
                    'access denied', '403', 'not found', '404']
        found = [k for k in keywords if k.lower() in html.lower()]
        print(f"Paywall keywords: {found if found else 'None'}")

        # Dump a snippet around 'body' class if present
        m2 = re.search(r'class="body"', html)
        if m2:
            snippet = html[max(0,m2.start()-100):m2.start()+500]
            print(f"body class context:\n{snippet[:400]}")
        else:
            # Show first 1000 chars of body tag
            m3 = re.search(r'<body[^>]*>(.*)', html, re.DOTALL)
            if m3:
                print(f"<body> start:\n{m3.group(1)[:600]}")

    except Exception as e:
        print(f"ERROR: {e}")
    finally:
        await ctx.close()

async def main():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True, args=["--no-sandbox"])
        for url in FAILING_URLS:
            await inspect_url(browser, url)
        await browser.close()

asyncio.run(main())
