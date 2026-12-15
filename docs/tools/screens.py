"""Screen images of the running app for the SDS (start it first: scripts/demo.sh --hub).

    ~/envs/main/bin/python docs/tools/screens.py      # writes docs/figures/screen_*.png

Uses the installed Google Chrome through Playwright. The research question takes the model
about a minute, the hearing analysis about two.
"""

from pathlib import Path

from playwright.sync_api import sync_playwright

APP = "http://127.0.0.1:8501"
OUT = Path(__file__).resolve().parents[1] / "figures"
QUESTION = "Can a civil servant be dismissed without a regular inquiry when he denies the charges?"


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1360, "height": 850})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: m.type == "error" and errors.append(m.text))

        def shot(name):
            page.wait_for_timeout(600)
            page.screenshot(path=str(OUT / f"screen_{name}.png"))
            print(name)

        page.goto(f"{APP}/#/research")
        page.fill("#q", QUESTION)
        page.click("#ask-btn")
        page.wait_for_selector(".src", timeout=400_000)
        shot("research")

        # a tribunal judgment among the sources, so every part of the panel has content
        links = page.locator(".src-act button")
        page.evaluate("document.querySelectorAll('.src-body').forEach(b => b.hidden = true)")
        links.first.evaluate("b => b.click()")
        page.wait_for_selector(".ents", timeout=60_000)
        shot("judgment")
        page.locator(".ents").first.scroll_into_view_if_needed()
        shot("entities")

        page.goto(f"{APP}/#/cases")
        page.reload()
        page.wait_for_selector("tr.click", timeout=30_000)
        shot("cases")
        page.locator("tr.click", has_text="A. Khan").click()
        page.wait_for_selector("#c-papers", timeout=30_000)
        page.get_by_role("button", name="Generate analysis").first.click()
        page.wait_for_selector("#c-docs .doc", timeout=600_000)
        page.locator("#c-docs .doc").first.scroll_into_view_if_needed()
        shot("case")

        for view in ("cluster", "results"):
            page.goto(f"{APP}/#/{view}")
            page.wait_for_timeout(2500)
            shot(view)
        browser.close()
        if errors:
            raise SystemExit("errors in the page:\n" + "\n".join(errors))


if __name__ == "__main__":
    main()
