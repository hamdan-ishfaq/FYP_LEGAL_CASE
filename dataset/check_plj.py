import asyncio
from playwright.async_api import async_playwright

async def check_plj():
    async with async_playwright() as pw:
        b = await pw.chromium.launch(headless=True, args=['--no-sandbox'])
        p = await b.new_page()
        await p.goto('https://www.pljlawsite.com/', timeout=20000)
        print('PLJ Title:', await p.title())
        html = await p.content()
        print('PLJ HTML length:', len(html))
        # Look for search or citation forms
        inputs = await p.eval_on_selector_all('input, select', 'elements => elements.map(e => ({tag: e.tagName, name: e.name, id: e.id, type: e.type}))')
        print('Form elements found:', inputs[:15])
        await b.close()

asyncio.run(check_plj())
