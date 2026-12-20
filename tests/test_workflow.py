"""End-to-end tests use the PHP service, real archives and local simulated devices."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from osgeo import gdal

from workflow import Session, SiteError, REPO


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.session = Session(self.root)
        self.addCleanup(lambda: self.session.close())
        self.expected = json.loads((REPO / "contracts/expected.json").read_text())

    def restart(self):
        self.session.close()
        self.session = Session(self.root)

    def step(self, action, state, error=None):
        view = self.session.action(action)
        self.assertEqual(view.get("error"), error, view["message"])
        self.assertEqual(view["state"], state)
        return view

    def run_survey(self, recovery=False):
        if recovery:
            self.session.survey["max_waypoints"] = 200
        self.step("status", "idle")
        plan = self.step("plan", "planned")
        survey = self.session.survey
        self.assertEqual(plan["parts"], 2 if recovery else 1)
        self.assertTrue(plan["preview"]["features"])
        self.assertFalse(self.session.data["plan"]["flight_ready"])
        with self.assertRaises(SiteError) as caught:
            self.session.site.job(dict(survey, revision=self.expected["obsolete_revision"]))
        self.assertEqual(caught.exception.code, self.expected["obsolete_error"])
        if recovery:
            self.step("disconnect", "planned", "DISCONNECTED")
            self.restart()
        transferred = self.step("transfer", "awaiting_photos")
        if recovery:
            self.assertGreater(transferred["resumed_bytes"], 0)
        self.assertEqual(len(self.session.data["positions"]),
                         sum(p["waypoint_count"] for p in plan["part_details"]))
        photos = self.step("import", "processing")
        self.assertGreater(photos["imported"], 0)
        self.assertEqual(photos["held"], 0)
        if recovery:
            self.restart()
            again = self.step("import", "processing")
            self.assertEqual(again["duplicates"], photos["imported"])
            self.assertEqual(again["imported"], photos["imported"])
        self.step("process", "processing")
        result = self.session.data["result"]
        for key, expected in self.expected["missing_terrain"].items():
            self.assertEqual(result[key], expected)
        raster = gdal.Open(result["geotiff"])
        self.assertEqual(raster.GetSpatialRef().GetAuthorityCode(None), "4326")
        west, south, east, north = result["metadata"]["bounds"]
        x, dx, _, y, _, dy = raster.GetGeoTransform()
        self.assertAlmostEqual(x, west)
        self.assertAlmostEqual(y, north)
        self.assertAlmostEqual(x + dx * raster.RasterXSize, east)
        self.assertAlmostEqual(y + dy * raster.RasterYSize, south)
        raster = None
        if recovery:
            interrupted = self.step("interrupt", "processing", "INTERRUPTED")
            self.assertGreater(interrupted["upload_offset"], 0)
            self.assertLess(interrupted["upload_offset"], Path(result["preview"]).stat().st_size)
            self.step("approve", "processing", "INVALID_STATE")
            self.restart()
        view = self.step("upload", "review")
        site = self.session.site
        self.assertEqual(len(site.layers(survey)), self.expected["before_approval_count"])
        with self.assertRaises(SiteError):
            site.request("image", survey)
        image = site.request("image", survey, assessor=True)
        self.assertEqual(sha256(image).hexdigest(), result["sha256"])
        self.assertEqual(len(image), view["upload_offset"])
        with self.assertRaises(SiteError):
            site.request("approve", survey, {"sha256": result["sha256"]})
        self.step("approve", "published")
        site.approve(survey)
        self.restart()
        self.step("status", "published")
        site = self.session.site
        layers = site.layers(survey)
        self.assertEqual(len(layers), self.expected["approved_result_count"])
        for key in ("assessment_id", "survey_id", "revision"):
            self.assertEqual(layers[0][key], survey[key])
        self.assertEqual(layers[0]["metadata"], result["metadata"])
        self.assertEqual(site.request("image", survey), image)
        with self.assertRaises(SiteError):
            site.layers(dict(survey, assessment_id="UNPAIRED"))

    def test_normal_then_fresh_assessment_with_recovery(self):
        self.run_survey()
        first = self.session.survey
        next_view = self.step("new", "idle")
        self.assertNotEqual(next_view["assessment_id"], first["assessment_id"])
        self.run_survey(recovery=True)
        with self.assertRaises(SiteError):
            self.session.site.layers(first)

    def test_damaged_archive_blocks_transfer(self):
        self.step("plan", "planned")
        path = Path(self.session.data["plan"]["parts"][0]["path"])
        data = path.read_bytes()
        path.write_bytes(bytes([data[0] ^ 1]) + data[1:])
        self.step("transfer", "planned", "DIGEST_MISMATCH")
        self.assertFalse((self.root / "simulator").exists())

    def test_custom_assessment_and_restart(self):
        source = self.root / "input.json"
        path = self.root / "custom"
        survey = dict(self.session.survey, assessment_id="A02", survey_id="WEST", revision=4)
        source.write_text(json.dumps(dict(survey, synthetic=False)))
        with self.assertRaises(ValueError):
            Session(path, survey_path=source)
        source.write_text(json.dumps(survey))
        custom = Session(path, survey_path=source)
        custom.close()
        with self.assertRaises(ValueError):
            Session(path, survey_path=source)
        custom = Session(path)
        self.addCleanup(custom.close)
        self.assertEqual(custom.survey, survey)
        view = custom.action("plan")
        self.assertEqual(view["state"], "planned")
        self.assertEqual(view["assessment_id"], "A02")
