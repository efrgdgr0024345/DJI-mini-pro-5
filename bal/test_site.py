import base64
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
import zlib

from bal.client import local_site, SiteError


def png():
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(b"\0\x33\x99\x44\x10\x78\x15" * 2)) + chunk(b"IEND", b""))


class TestSite(unittest.TestCase):
    def setUp(self):
        self.survey = json.loads((Path(__file__).resolve().parents[1] / "contracts/survey.json").read_text())
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.png = self.root / "test.png"
        self.png.write_bytes(png())
        self.meta = dict(crs="EPSG:4326", source="Simulation", units="RGB", uncertainty="Unknown",
                         acquired_at="2026-12-19", bounds=[147, -35, 147.003, -34.997])

    def denied(self, code, func, *args):
        with self.assertRaises(SiteError) as ctx:
            func(*args)
        self.assertEqual(ctx.exception.code, code)

    def advance(self, site, survey):
        for state in ["transferred", "awaiting_photos", "processing"]:
            site.progress(survey, state)

    def test_permissions(self):
        q = self.survey
        with local_site(self.root) as site:
            site.create(q)
            self.denied("WRONG_ASSESSMENT", site.job, dict(q, assessment_id="A02"))
            self.denied("STALE_REVISION", site.create, dict(q, revision=1))
            self.denied("FORBIDDEN", site.request, "approve", q, {})
            self.denied("INVALID_TRANSITION", site.progress, q, "published")
            self.denied("REVISION_CONFLICT", site.create, dict(q, altitude_m=70))
            site.device_token = "invalid"
            self.denied("UNAUTHORISED", site.job, q)

    def test_integrity(self):
        q = self.survey
        with local_site(self.root) as site:
            site.create(q)
            self.advance(site, q)
            data = png()
            sha = hashlib.sha256(data).hexdigest()
            body = dict(metadata=self.meta, offset=0, chunk=base64.b64encode(data).decode(),
                        bytes=len(data), sha256=sha, chunk_sha256=sha)
            self.denied("CHUNK_DIGEST_MISMATCH", site.request, "upload", q, dict(body, chunk_sha256=""))
            self.denied("DIGEST_MISMATCH", site.request, "upload", q, dict(body, sha256="0"*64))
            self.assertEqual(site.job(q)["state"], "processing")
            partial = site.upload(q, self.png, self.meta, interrupt=True)
            self.denied("OFFSET_MISMATCH", site.request, "upload", q,
                        dict(body, offset=partial["offset"]+1, chunk="YQ==",
                             chunk_sha256=hashlib.sha256(b"a").hexdigest()))
            site.upload(q, self.png, self.meta)
            self.assertEqual(site.layers(q), [])

    def test_parts(self):
        q = self.survey
        with local_site(self.root) as site:
            site.create(q, parts=[dict(part_id=p, sha256="a"*64, bytes=5) for p in ["P01", "P02"]])
            self.advance(site, q)
            self.denied("NOT_PROCESSING", site.upload, q, self.png, self.meta)
            self.advance(site, dict(q, part_id="P02"))
            self.assertEqual(site.job(q)["state"], "processing")

    def test_resume(self):
        q = self.survey
        with local_site(self.root) as site:
            site.create(q)
            self.advance(site, q)
            for field, bad, code in [("bounds", [0,0,1,1], "MISALIGNED_LAYER"),
                                     ("uncertainty", "", "MISSING_PROVENANCE"),
                                     ("crs", "EPSG:7855", "WRONG_CRS")]:
                self.denied(code, site.upload, q, self.png, dict(self.meta, **{field:bad}))
            partial = site.upload(q, self.png, self.meta, interrupt=True)
            self.assertFalse(partial["complete"])
            self.denied("REVIEW_REQUIRED", site.approve, q)
        with local_site(self.root) as site:
            self.assertEqual(site.job(q)["upload"], partial)
            result = site.upload(q, self.png, self.meta)
            self.assertTrue(result["complete"])
            self.assertEqual(result, site.upload(q, self.png, self.meta))
            self.assertEqual(site.layers(q), [])
            self.denied("NOT_PUBLISHED", site.request, "image", q)
            self.assertEqual(site.request("image", q, assessor=True), png())
            self.assertEqual(site.approve(q), site.approve(q))
            self.assertEqual(site.request("image", q), png())
            self.assertEqual(len(site.layers(q)), 1)
            self.assertEqual(site.layers(q)[0]["sha256"], hashlib.sha256(png()).hexdigest())
            self.denied("CONTENT_CONFLICT", site.upload, q, self.png, dict(self.meta, source="Other"))
            site.create(dict(q, revision=3))
            self.denied("STALE_REVISION", site.request, "image", q)

    @unittest.skipUnless(os.getenv("BAL_BROWSER_TEST"), "Set BAL_BROWSER_TEST=1 with Playwright and Chromium")
    def test_browser(self):
        from playwright.sync_api import sync_playwright
        q = self.survey
        with local_site(self.root) as site, sync_playwright() as pw:
            site.create(q)
            self.advance(site, q)
            site.upload(q, self.png, self.meta)
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM", "/usr/bin/chromium"))
            page = browser.new_page()
            page.set_default_timeout(4000)
            page.goto(site.map_url(q))
            page.fill("#token", site.assessor_token)
            page.click("#login")
            page.wait_for_selector("#overlay")
            self.assertEqual(page.locator("svg path").count(), 2)
            self.assertEqual(page.locator("svg path").first.evaluate("p=>p.getBBox().width"), 1000)
            page.click("#approve")
            page.wait_for_selector("text=Published")
            self.assertEqual(len(site.layers(q)), 1)
            browser.close()
