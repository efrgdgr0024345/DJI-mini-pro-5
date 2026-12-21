"""Exercise the browser workflow on a temporary local server."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import signal
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright, expect

from .package import build


@contextmanager
def start(integrated, folder):
    if integrated:
        python = os.environ.get("WORKER_PYTHON", "/usr/bin/python3" if sys.platform == "linux" else sys.executable)
        command = [python, "-m", "desktop"]
    else:
        archive = Path(folder) / "desk.pyz"
        build(archive)
        command = [sys.executable, str(archive)]
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    with subprocess.Popen(command + ["--no-browser"], stdout=subprocess.PIPE, text=True,
                          creationflags=flags) as server:
        try:
            url = server.stdout.readline().strip()
            assert url.startswith("http://127.0.0.1:"), "Companion did not start"
            yield url
        finally:
            if server.poll() is None:
                server.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGINT)
                server.wait(timeout=10)


def check_map(page, state):
    with page.expect_popup() as popup:
        page.locator("#map").click()
    tab = popup.value
    tab.set_viewport_size({"width": 1200, "height": 1400})
    tab.locator("header img").evaluate("img => img.decode()")
    tab.locator("#token").fill(page.locator("#token").text_content())
    tab.locator("#login").click()
    expect(tab.locator("#status")).to_have_text(state)
    overlay = tab.locator("#overlay")
    expect(overlay).to_be_visible()
    assert overlay.evaluate("img => img.naturalWidth > 0 && img.naturalHeight > 0")
    expect(tab.locator("svg path")).to_have_count(2)
    expect(tab.locator("#title")).to_contain_text("A01 / S01")
    tab.locator("#showSurface").check()
    expect(overlay).to_be_hidden()
    surface = tab.locator("#surface")
    expect(surface).to_be_visible()
    rect = surface.bounding_box()
    for x, y, reading in [(60, 70, "110.00 m AHD · simulated"), (75, 210, "No surface data here")]:
        tab.mouse.move(rect["x"] + (x+.5)*rect["width"]/288, rect["y"] + (y+.5)*rect["height"]/288)
        expect(tab.locator("#reading")).to_have_text(reading)
    tab.locator("#showSurface").uncheck()
    expect(overlay).to_be_visible()
    tab.close()


def exercise(page, url, integrated):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url)
    page.locator("header img").evaluate("img => img.decode()")
    assert page.locator("header img").evaluate("img => img.naturalWidth") == 64
    next_step = page.locator("#next")
    secondary = page.locator("#event")

    def click(button, wanted):
        button.click()
        expect(next_step).to_have_text(wanted, timeout=20000)

    expect(next_step).to_have_text("Generate plan")
    expect(page.locator("#plot path")).to_have_count(2)
    click(next_step, "Transfer to simulator")
    assert page.locator("#plot path").count() > 2
    click(secondary, "Reconnect and retry")
    click(next_step, "Insert synthetic card")
    click(next_step, "Build preview")
    click(secondary, "Build preview")
    counts = page.locator("#counts b").all_text_contents()
    assert int(counts[1]) > 0 and counts[1] == counts[2]
    click(next_step, "Upload preview")
    click(secondary, "Resume upload")
    click(next_step, "Approve and publish")
    expect(next_step).to_be_disabled()
    expect(page.locator("#plot")).to_be_hidden()
    expect(page.locator("#image")).to_be_visible()
    page.locator("#image").evaluate("img => img.decode()")
    expect(page.locator("#layer path")).to_have_count(2)
    page.locator("#toggle").click()
    expect(page.locator("#plot")).to_be_visible()
    expect(page.locator("#layer")).to_be_hidden()
    page.locator("#toggle").click()
    page.locator("#diagnostics").click()
    with page.expect_download() as download:
        page.locator("#save").click()
    report = download.value.path().read_text()
    assert "disconnect" in report and "interrupt" in report and "data:image" not in report
    page.locator("#close").click()
    if integrated:
        assert page.locator("#token").text_content() not in report
        check_map(page, "Awaiting approval")
    page.locator("#approved").check()
    click(next_step, "New assessment")
    if integrated:
        check_map(page, "Published")
    click(next_step, "Generate plan")
    expect(page.locator("#assessment")).to_have_text("Assessment A02")
    for width in (390, 320, 800, 1280):
        page.set_viewport_size({"width": width, "height": 880})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    assert not errors, errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--integrated", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory() as folder, start(args.integrated, folder) as url, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM") or shutil.which("chromium"))
        try:
            exercise(browser.new_page(), url, args.integrated)
            print("Integrated browser check passed" if args.integrated else "Packaged UI browser check passed")
        finally:
            browser.close()
