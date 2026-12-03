import asyncio
from playwright.async_api import async_playwright

async def test_portals():
    urls = [
        "https://paklawportal.com/case/328a79f200c5",
        "https://sldsystempk.com/view_case.php?id=181145"
    ]
    async with async_playwright() as pw:
        b = await pw.chromium.launch(headless=True, args=['--no-sandbox'])
        p = await b.new_page()
        for u in urls:
            print(f"\nVisiting: {u}")
            try:
                await p.goto(u, timeout=20000, wait_until="domcontentloaded")
                print("Title:", await p.title())
                content = await p.content()
                print("Content length:", len(content))
                # Check for full text / judgment snippet
                body = await p.inner_text("body")
                print("Body snippet:\n", body[:300].replace('\n', ' '))
            except Exception as e:
                print("Error:", e)
        await b.close()

asyncio.run(test_portals())
