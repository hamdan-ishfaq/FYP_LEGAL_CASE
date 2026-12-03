import asyncio, urllib.parse
from playwright.async_api import async_playwright

async def test_google():
    queries = [
        '2021 PLJ Tr.C. (Services) 32',
        '"Ijaz Ahmed Bajwa" "Federal Service Tribunal"',
        'Zahid Ullah "Frontier Corps" "Federal Service Tribunal"'
    ]
    
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True, args=["--no-sandbox"])
        ctx = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            locale="en-US"
        )
        page = await ctx.new_page()
        
        for q in queries:
            print(f"\n--- Searching: {q} ---")
            url = f"https://www.google.com/search?q={urllib.parse.quote(q)}&hl=en"
            await page.goto(url, wait_until="domcontentloaded", timeout=20000)
            await asyncio.sleep(2)
            
            # Check if there is consent dialog and accept it if present
            try:
                btn = await page.query_selector("button:has-text('Accept all'), button:has-text('I agree'), div[role='none']:has-text('Accept all')")
                if btn:
                    print("Found consent button, clicking...")
                    await btn.click()
                    await asyncio.sleep(2)
            except Exception as e:
                print("Consent check err:", e)
                
            links = await page.eval_on_selector_all("div#search a[href^='http']", "elements => elements.map(e => ({title: e.innerText, href: e.href}))")
            print(f"Google found {len(links)} links in #search:")
            for l in links[:6]:
                # filter google links
                if "google." not in l['href']:
                    print(f"  * {l['title'][:50]}: {l['href']}")
                    
        await browser.close()

asyncio.run(test_google())
