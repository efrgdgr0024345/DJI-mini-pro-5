"""Regression checks for synthetic card, GDAL products and local NodeODM client."""
from contextlib import closing
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

import numpy as np
from osgeo import gdal
from PIL import Image

from . import ingest, make_card, process
from .card import ledger, route
from .nodeodm import NodeODM
from .raster import NODATA, SIZE, _write


class Processing(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.card = self.root/"card"
        self.store = self.root/"store"
        self.survey = json.loads((Path(__file__).resolve().parents[1]/"contracts/survey.json").read_text())
        make_card(self.survey, self.card)

    def load(self):
        result = ingest([self.survey], self.card, self.store)
        self.assertEqual(result["imported"], 28)
        self.assertEqual(result["held"], 0)
        return process(self.survey, self.store)

    def test_hold_ambiguous_missing_gps_and_foreign_job(self):
        second = dict(self.survey, assessment_id="A02")
        Image.new("RGB", (48, 48)).save(self.card/"DCIM"/"no-gps.jpg")
        result = ingest([self.survey, second], self.card, self.store)
        self.assertEqual(result["reasons"], {"ambiguous": 28, "missing_gps": 1})
        second["positions"] = [[147.0003, -34.9995]]
        result = ingest([second], self.card, self.store)
        self.assertEqual(result["reasons"]["unmatched"], 28)
        result = ingest([self.survey, second], self.card, self.store)
        self.assertEqual(result["imported"], 28)
        with self.assertRaisesRegex(ValueError, "missing photos"):
            process(second, self.store)

    def test_obsolete_card_and_modified_plan(self):
        newer = dict(self.survey, revision=3)
        result = ingest([self.survey, newer], self.card, self.store)
        self.assertEqual(result["reasons"], {"wrong_survey_or_revision": 28})
        self.load()
        with self.assertRaisesRegex(ValueError, "current plan"):
            process(dict(self.survey, altitude_m=75), self.store)

    def test_planned_positions_and_transparency(self):
        partial = dict(self.survey, positions=[[147.0008, -34.9992], [147.0001, -34.9999]])
        self.assertEqual(len(route(partial)), 1)  # First point is in a hole
        card = self.root/"planned"
        make_card(partial, card)
        self.assertEqual(ingest([partial], card, self.store)["imported"], 1)
        result = process(partial, self.store)
        self.assertTrue(0 < result["metadata"]["coverage"] < .1)
        with Image.open(result["preview"]) as preview:
            self.assertEqual(preview.getpixel((0, 0))[3], 0)
            self.assertEqual(preview.getpixel((0, 287))[3], 255)

    def test_restart_and_content_deduplication(self):
        first = self.load()
        result = ingest([self.survey], self.card, self.store)
        self.assertEqual((result["imported"], result["duplicates"]), (0, 28))
        second = process(self.survey, self.store)
        self.assertEqual(second, first)
        self.assertIsNone(first["slope"])
        self.assertIsNone(first["height_agl"])
        ortho = gdal.Open(first["geotiff"])
        self.assertEqual(ortho.GetSpatialRef().GetAuthorityCode(None), "4326")
        self.assertEqual(ortho.GetGeoTransform(), gdal.Open(first["preview"]).GetGeoTransform())
        self.assertEqual(ortho.GetRasterBand(4).ReadAsArray()[210, 75], 0)
        self.assertEqual(ortho.GetRasterBand(4).ReadAsArray()[40, 240], 0)
        self.assertEqual(first["metadata"]["coverage"], 1)
        for artifact in first["artifacts"]:
            file = Path(first["preview"]).parent/artifact["name"]
            self.assertEqual(sha256(file.read_bytes()).hexdigest(), artifact["sha256"])

    def test_corruption(self):
        self.load()
        with closing(ledger(self.store)) as db:
            with db:
                db.execute("UPDATE photos SET jpeg=x'00'")
        with self.assertRaisesRegex(IOError, "Corrupted intake"):
            process(self.survey, self.store)

    def test_dtm_checkpoints_nodata_and_withholding(self):
        result = self.load()
        transform = gdal.Open(result["dsm"]).GetGeoTransform()
        y, x = np.indices((SIZE, SIZE))
        dtm = 100 + x*.01 + y*.02
        dtm[20:27, 20:26] = np.nan  # unreliable ground under tree cover
        path = self.root/"ground.tif"
        _write(path, dtm, transform, "AHD")
        terrain = {"path": path, "source": "synthetic ground fixture",
                   "ground_validated": True, "acquired_at": "2026-01-01", "tolerance_m": .01,
                   "ground_checks": [[10, 10, 100.3], [70, 60, 102]],
                   "surface_checks": [[10, 10, 100.3], [70, 60, 110]],
                   "object_checks": [[70, 60, 8]]}
        valid = process(self.survey, self.store, terrain=terrain)
        self.assertEqual(valid["metadata"]["terrain"]["gaps"], 42)
        height = gdal.Open(valid["height_agl"]).ReadAsArray()
        slope = gdal.Open(valid["slope"]).ReadAsArray()
        self.assertAlmostEqual(height[70, 60], 8)
        self.assertTrue(1 < slope[70, 60] < 2)
        self.assertEqual(height[24, 24], NODATA)
        self.assertEqual(slope[24, 24], NODATA)
        for override in [{"object_checks": [[70, 60, 9]]}, {"acquired_at": "2023-12-12"},
                         {"ground_validated": False}, {"ground_checks": [[20, 20, 101]]}]:
            invalid = process(self.survey, self.store, terrain=terrain | override)
            self.assertIsNone(invalid["height_agl"])
            self.assertIsNone(invalid["slope"])
            self.assertFalse(Path(valid["height_agl"]).exists())
        _write(path, dtm, transform, "EGM96")
        invalid = process(self.survey, self.store, terrain=terrain)
        self.assertIsNone(invalid["height_agl"])
        shifted = (147.001, *transform[1:])
        _write(path, dtm, shifted, "AHD")
        invalid = process(self.survey, self.store, terrain=terrain)
        self.assertIsNone(invalid["slope"])

    def test_nodeodm_rest_restart(self):
        self.load()
        calls = []
        codes = iter([20, 40, 30])

        class Stub(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                calls.append((self.path, body.count(b'name="images"')))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"uuid":"test-id"}')

            def do_GET(self):
                calls.append(self.path)
                self.send_response(200)
                self.end_headers()
                if self.path.endswith("/info"):
                    self.wfile.write(json.dumps({"status": {"code": next(codes)}}).encode())
                else:
                    self.wfile.write(b"ZIP stub")

        with HTTPServer(("127.0.0.1", 0), Stub) as server:
            thread = Thread(target=server.serve_forever, args=(.05,), daemon=True)
            thread.start()
            try:
                node = NodeODM(server.server_port)
                uuid = node.submit(self.survey, self.store)
                self.assertEqual(NodeODM(server.server_port).submit(self.survey, self.store), uuid)
                self.assertEqual(node.wait(uuid, interval=.01)["status"]["code"], 40)
                with self.assertRaises(RuntimeError):
                    node.wait(uuid)
                checksum = node.download(uuid, self.root/"out.zip")
                self.assertEqual(checksum, sha256(b"ZIP stub").hexdigest())
                self.assertEqual(calls, [("/task/new", 28)] + ["/task/test-id/info"]*3
                                 + ["/task/test-id/download/all.zip"])
            finally:
                server.shutdown()
                thread.join()
