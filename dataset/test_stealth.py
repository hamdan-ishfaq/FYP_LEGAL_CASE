import asyncio
from playwright.async_api import async_playwright

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'

async def test():
    async with async_playwright() as pw:
        b = await pw.chromium.launch(
            headless=True,
            args=['--disable-blink-features=AutomationControlled', '--no-sandbox']
        )
        ctx = await b.new_context(
            user_agent=UA,
            viewport={'width': 1920, 'height': 1080},
            locale='en-US'
        )
        p = await ctx.new_page()
        await p.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        await p.goto('https://pakistancaselaw.com/case/179998/', wait_until='networkidle', timeout=20000)
        content = await p.content()
        print('Direct with stealth UA - length:', len(content))
        print('Snippet:', content[:300])
        await b.close()

asyncio.run(test())
