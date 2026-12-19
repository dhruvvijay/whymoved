"""Records a short demo of the app as a video and a GIF, driving the real service in headless
Chromium. The steps are the two-minute demo in docs/PORTFOLIO.md, sped up.

    PYTHONPATH=src python web_tests/record_demo.py [--out docs/img] [statement.xlsx]

Needs Playwright with Chromium and ffmpeg. With a statement workbook the clip ends on its ROE
split and watchlist; without one it ends on the Excel download.
"""
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
from stub_server import make_server  # noqa: E402

SIZE = {"width": 1100, "height": 720}


def pause(page, ms=900):
    page.wait_for_timeout(ms)


def scroll_to(page, selector, ms=900):
    page.locator(selector).first.scroll_into_view_if_needed()
    pause(page, ms)


def record(out: Path, statement: Path | None):
    srv, _ = make_server(0, guest_enabled=True)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    tmp = Path(tempfile.mkdtemp())
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path="/opt/pw-browsers/chromium"
                                    if Path("/opt/pw-browsers/chromium").exists() else None)
        ctx = browser.new_context(viewport=SIZE, record_video_dir=str(tmp),
                                  record_video_size=SIZE, color_scheme="light")
        page = ctx.new_page()
        page.on("dialog", lambda d: d.accept())
        page.goto(f"{base}/app/")
        expect(page.locator("#guest")).to_be_visible()
        pause(page, 700)
        page.click("#guest")  # one click: temporary account, sample data, finished analysis
        expect(page.locator(".verdict")).to_have_text("Clear driver found", timeout=60000)
        pause(page, 2500)
        scroll_to(page, ".summary", 2500)  # the written summary
        page.fill("#notetext", "Paid-search campaign for Mobile was paused that week (marketing team).")
        scroll_to(page, "#notetext", 800)
        page.check("#notepub")
        page.click("text=Add note")
        pause(page, 2200)
        page.evaluate("window.scrollTo(0, 0)")
        pause(page, 900)
        if statement:
            page.click("text=Sign out")
            page.click("text=Create an account")
            page.fill("#email", "demo@example.com")
            page.fill("#password", "Correct-horse-9")
            page.click("button[type=submit]")
            page.set_input_files("#file", str(statement))
            expect(page.get_by_role("heading", name="Financial statement analysis")).to_be_visible(timeout=30000)
            pause(page, 1800)
            page.fill("#cur1", "Rs ")
            page.check("#ind1")
            page.click("text=Work out the ratios")
            expect(page.get_by_role("heading", name="In words")).to_be_visible(timeout=30000)
            pause(page, 2500)
            scroll_to(page, "text=What moved return on equity", 2800)
            scroll_to(page, "text=Watchlist", 2800)
        else:
            pause(page, 1200)
        video = page.video
        ctx.close()
        src = Path(video.path())
        browser.close()
    out.mkdir(parents=True, exist_ok=True)
    mp4, gif = out / "demo.mp4", out / "demo.gif"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vf",
                    "scale=1000:-2,fps=24", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-crf", "30", str(mp4)], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vf",
                    "fps=8,scale=800:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96[p];"
                    "[b][p]paletteuse=dither=bayer:bayer_scale=4", str(gif)], check=True)
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"saved {mp4} ({mp4.stat().st_size // 1024} KB) and {gif} ({gif.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    args = sys.argv[1:]
    out = Path("docs/img")
    if "--out" in args:
        i = args.index("--out")
        out = Path(args[i + 1])
        del args[i:i + 2]
    record(out, Path(args[0]) if args else None)
