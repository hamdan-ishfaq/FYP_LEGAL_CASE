import asyncio, urllib.parse, re
from playwright.async_api import async_playwright

async def test_search():
    citation = "2021 PLJ Tr.C. (Services) 32"
    query = f'"{citation}"'
    print(f"Testing search for: {query}")
    
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True, args=["--no-sandbox", "--disable-blink-features=AutomationControlled"])
        
        # Test Bing
        ctx = await browser.new_context(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
        page = await ctx.new_page()
        
        bing_url = f"https://www.bing.com/search?q={urllib.parse.quote(query)}"
        print(f"Navigating to Bing: {bing_url}")
        await page.goto(bing_url, wait_until="domcontentloaded", timeout=20000)
        await asyncio.sleep(2)
        
        # Extract links from Bing
        links = await page.eval_on_selector_all("li.b_algo h2 a", "elements => elements.map(e => ({title: e.innerText, href: e.href}))")
        print(f"Bing found {len(links)} results:")
        for l in links[:5]:
            print(f"  - {l['title']}: {l['href']}")
            
        # Test Yahoo
        yahoo_url = f"https://search.yahoo.com/search?p={urllib.parse.quote(query)}"
        print(f"\nNavigating to Yahoo: {yahoo_url}")
        await page.goto(yahoo_url, wait_until="domcontentloaded", timeout=20000)
        await asyncio.sleep(2)
        y_links = await page.eval_on_selector_all("h3.title a", "elements => elements.map(e => ({title: e.innerText, href: e.href}))")
        print(f"Yahoo found {len(y_links)} results:")
        for l in y_links[:5]:
            print(f"  - {l['title']}: {l['href']}")
            
        await browser.close()

asyncio.run(test_search())
