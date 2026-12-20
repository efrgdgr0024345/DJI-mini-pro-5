"""Browser checks for a disposable loader installation with an active PIN session."""
from hashlib import sha256
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile

from playwright.sync_api import expect


def exercise(page):
    """Start on the authenticated app page and leave one approved synthetic survey."""
    name = "UI check " + uuid4().hex[:8]
    page.locator("#exclude").uncheck()
    expect(page.locator("#map circle")).to_have_count(6)
    page.locator("#exclude").check()
    expect(page.locator("#map circle")).to_have_count(10)
    handle = page.locator("#map circle").first.bounding_box()
    x, y = handle["x"] + handle["width"]/2, handle["y"] + handle["height"]/2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 12, y - 10, steps=3)
    page.mouse.up()
    assert page.locator("#map circle").first.bounding_box()["x"] > handle["x"]
    page.locator("#reset").click()
    page.locator("#name").fill(name)
    page.locator("#limit").fill("200")
    page.locator("#generate").click()
    expect(page.locator("#phase")).to_have_text("Planned")
    expect(page.locator("#title")).to_have_text(name)
    downloads = page.locator("#parts a")
    expect(downloads).to_have_count(2)
    with page.expect_download() as saved:
        downloads.first.click()
    artifact = saved.value
    content = Path(artifact.path()).read_bytes()
    assert sha256(content).hexdigest() in artifact.suggested_filename
    with ZipFile(artifact.path()) as archive:
        assert "doc.kml" in archive.namelist() and "survey.json" in archive.namelist()
    paths = page.locator("#map path")
    with_footprints = paths.count()
    page.locator("#footprints").uncheck()
    assert 2 < paths.count() < with_footprints
    page.locator("#copy").click()
    page.locator("#revise").check()
    page.locator("#altitude").fill("65")
    page.locator("#generate").click()
    expect(page.locator("#identity")).to_contain_text("Revision 2")
    expect(page.locator("#settings")).to_contain_text("65 m")
    page.locator("#simulate").click()
    expect(page.locator("#phase")).to_have_text("Awaiting approval")
    expect(page.locator("#approve")).to_be_disabled()
    page.locator("#overlay").evaluate("image=>image.decode()")
    page.locator("#toggle").click()
    expect(page.locator("#overlay")).to_have_count(0)
    expect(page.locator("#consent")).to_be_disabled()
    page.locator("#toggle").click()
    page.locator("#consent").check()
    page.locator("#approve").click()
    expect(page.locator("#phase")).to_have_text("Published")
    page.reload()
    saved_row = page.locator("#savedList .entry").filter(has_text=name)
    expect(saved_row).to_have_count(1)
    saved_row.locator("button").click()
    expect(page.locator("#phase")).to_have_text("Published")
    expect(page.locator("#title")).to_have_text(name)
    expect(page.locator("#approve")).to_be_hidden()
    page.locator("#overlay").evaluate("image=>image.decode()")
    original = page.viewport_size
    for width in (320, 390, 820, 1280):
        page.set_viewport_size({"width": width, "height": 900})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    if original:
        page.set_viewport_size(original)
