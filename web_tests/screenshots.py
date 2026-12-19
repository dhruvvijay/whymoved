"""Takes the README screenshots against the real service code in headless Chromium.

    PYTHONPATH=src python web_tests/screenshots.py [statement.xlsx statement2.xlsx] [--out docs/img]

With no statement files a synthetic Screener-style workbook is used. Pass two real workbooks to
get the company comparison too.
"""
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parents[1]))
from stub_server import make_server  # noqa: E402
from tests.test_analyses import screener_workbook  # noqa: E402


def main(files, out):
    out.mkdir(parents=True, exist_ok=True)
    if not files:
        tmp = Path(tempfile.mkdtemp())
        for name in ("ALPHA LTD", "BETA LTD"):
            (tmp / f"{name}.xlsx").write_bytes(screener_workbook(name)[0])
            files.append(tmp / f"{name}.xlsx")
    srv, _ = make_server(0)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path="/opt/pw-browsers/chromium"
                                    if Path("/opt/pw-browsers/chromium").exists() else None)
        page = browser.new_context(viewport={"width": 1200, "height": 800},
                                   color_scheme="light").new_page()
        page.on("dialog", lambda d: d.accept())
        page.goto(f"{base}/app/")
        page.click("text=Create an account")
        page.fill("#email", "demo@example.com")
        page.fill("#password", "Correct-horse-9")
        page.click("button[type=submit]")
        expect(page.get_by_role("heading", name="Find where your numbers moved")).to_be_visible()

        # two statement files, one analysis each
        statement_urls = []
        for path in files[:2]:
            page.goto(f"{base}/app/#/")
            page.set_input_files("#file", str(path))
            expect(page.get_by_role("heading", name="Financial statement analysis")).to_be_visible(timeout=30000)
            statement_urls.append(page.url)
            page.fill("#cur1", "Rs ")
            page.check("#ind1")
            page.click("text=Work out the ratios")
            expect(page.get_by_role("heading", name="In words")).to_be_visible(timeout=30000)
            page.wait_for_timeout(300)
            page.screenshot(path=str(out / f"statement_{path.stem.lower().replace(' ', '_')}.png"),
                            clip={"x": 0, "y": 0, "width": 1200, "height": 1500}, full_page=True)

        # sample data: scan, analysis with a note
        page.goto(f"{base}/app/#/")
        page.click("text=Try sample data")
        expect(page.locator("h1")).to_contain_text("Demo sales")
        page.click("text=Scan every number column")
        expect(page.locator("table", has_text="Largest segment").locator("tbody tr").first).to_be_visible(timeout=60000)
        page.locator("text=Where should I look first?").scroll_into_view_if_needed()
        page.screenshot(path=str(out / "scan.png"), full_page=True,
                        clip={"x": 0, "y": 0, "width": 1200, "height": 1250})
        page.select_option("#metric", "conversion")
        page.click("text=Find where it moved")
        expect(page.locator(".verdict")).to_have_text("Clear driver found", timeout=30000)
        page.fill("#notetext", "Paid-search campaign for Mobile was paused that week (from the marketing team).")
        page.check("#notepub")
        page.click("text=Add note")
        expect(page.locator(".note")).to_have_count(1)
        page.wait_for_timeout(2800)  # let the toast fade
        page.screenshot(path=str(out / "analysis.png"), full_page=True)
        page.set_viewport_size({"width": 390, "height": 800})
        page.wait_for_timeout(300)
        page.screenshot(path=str(out / "analysis_mobile.png"), full_page=True)
        page.set_viewport_size({"width": 1200, "height": 800})

        # home with files and the comparison card
        if len(files) >= 2:
            page.goto(f"{base}/app/#/")
            expect(page.locator("text=Compare two companies")).to_be_visible()
            page.screenshot(path=str(out / "home.png"), full_page=True)
            page.click("button:has-text('Compare')")
            expect(page.locator("text=Companies differ")).to_be_visible(timeout=30000)
            page.screenshot(path=str(out / "compare.png"), full_page=True)
        browser.close()
    print("saved to", out)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:]]
    out = Path("docs/img")
    if "--out" in args:
        i = args.index("--out")
        out = Path(args[i + 1])
        del args[i:i + 2]
    main([Path(a) for a in args], out)
