"""HTTP tests for the private PHP module in an isolated, pre-authorized test session."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import struct
import subprocess
import tempfile
import time
import unittest
from urllib.error import URLError
import zlib

from standalone.worker import Client, APIError

ROOT = Path(__file__).resolve().parents[1]


def fixture():
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)) +
            chunk(b"baLS", b"x" * 470043) + chunk(b"IDAT", zlib.compress(b"\0\x11\x22\x33")) +
            chunk(b"IEND", b""))


class ApiTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        directory = Path(tmp.name)
        public = directory / "public"
        public.mkdir()
        # Stand in for the loader only in this temporary document root.
        (public / "loader.php").write_text("""<?php
if (!hash_equals(getenv('TEST_BROWSER'), $_SERVER['HTTP_COOKIE'] ?? '')) {
    http_response_code(401);
    exit;
}
define('STANDALONE_AUTHORIZED', true);
$dataDir = dirname(__DIR__);
require getenv('TEST_MODULE');
""")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            host = "127.0.0.1:" + str(sock.getsockname()[1])
        cookie = "browser=" + secrets.token_hex(16)
        server = subprocess.Popen([os.getenv("PHP_BIN","php"), "-S", host, "-t", str(public)],
                                  env=dict(os.environ, TEST_BROWSER=cookie,
                                           TEST_MODULE=str(ROOT / "standalone/api.php")),
                                  stderr=subprocess.DEVNULL)
        self.addCleanup(server.wait, 3)
        self.addCleanup(server.terminate)
        self.client = Client("http://" + host + "/loader.php")
        self.client.http.addheaders = [("Cookie", cookie)]
        self.client.csrf = secrets.token_hex(16)
        for _ in range(100):
            try:
                self.assertEqual(self.client.list(), [])
                break
            except URLError:
                time.sleep(.03)
        else:
            self.fail("PHP did not start")

    def denied(self, code, func, *args, **kwargs):
        with self.assertRaises(APIError) as err:
            func(*args, **kwargs)
        self.assertEqual(err.exception.code, code)

    def test_plots(self):
        geometry = json.loads((ROOT / 'contracts/survey.json').read_text())['geometry']
        second = [[147.004,-35],[147.0041,-35],[147.0041,-34.99995],
                  [147.004,-34.99995],[147.004,-35]]
        body = dict(version=1, spacing=10,
                    basemap='https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
                    plots=[dict(number=3,geometry=dict(type='MultiPolygon',
                                coordinates=[geometry['coordinates'],[second]]))])
        preview = self.client._request('plots',data=body)
        self.assertFalse(preview['flight_ready'])
        self.assertEqual(self.client.list(), [])
        runs = preview['plots'][0]['routes']
        self.assertGreater(len(runs),2)
        self.assertEqual(len(runs[-1]),2)
        for route in runs:
            for (x,y),(u,v) in zip(route,route[1:]):
                for step in range(41):
                    a,b = x+(u-x)*step/40, y+(v-y)*step/40
                    self.assertFalse(147.0006<a<147.001 and -34.9994<b<-34.999)
                    self.assertFalse(147.003<a<147.004)
        for changes in [dict(plots=[]),dict(spacing=0),dict(basemap='https://example.org'),
                        dict(plots=[dict(number=7,geometry=dict(type='Polygon',coordinates=[second[:-1]]))])]:
            self.denied('INVALID_PLOTS', self.client._request, 'plots', data={**body,**changes})

    def test_waypoint_archive(self):
        import io
        import re
        import zipfile
        ring = [[147,-35],[147.001,-35],[147.001,-34.9995],[147,-34.9995],[147,-35]]
        body = dict(version=1, spacing=10, height=64, highest=28, launch=[147,-35.001],
                    basemap='https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
                    plots=[dict(number=1,geometry=dict(type='Polygon',coordinates=[ring]))])
        for invalid in [dict(launch=None),dict(launch=[148,-34]),dict(height=0),dict(highest=60),
                        dict(highest=None),dict(selection=4)]:
            self.denied('INVALID_PLOTS',self.client._request,'mission',data={**body,**invalid},raw=True)
        raw = self.client._request('mission',data=body,raw=True)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            self.assertEqual(z.namelist(),['wpmz/template.kml','wpmz/waylines.wpml'])
            self.assertNotIn(b'<Placemark>',z.read('wpmz/template.kml'))
            route=z.read('wpmz/waylines.wpml').decode()
        self.assertIn('http://www.uav.com/wpmz/1.0.2',route)
        self.assertIn('relativeToStartPoint',route)
        self.assertIn('gotoFirstWaypoint',route)
        self.assertNotIn('takePhoto',route)
        self.assertEqual(re.findall(r'<wpml:index>([0-9]+)<',route),list(map(str,range(13))))
        self.assertEqual(route.count('<wpml:executeHeight>64</wpml:executeHeight>'),13)
        self.assertEqual(route.count('<wpml:waypointSpeed>4</wpml:waypointSpeed>'),13)
        self.assertEqual(route.count('<wpml:gimbalPitchRotateAngle>-90<'),13)
        self.assertEqual(route.count('<wpml:actionTriggerType>reachPoint<'),13)
        self.assertEqual(route.count('<Placemark>'),13)
        self.assertIn('<coordinates>147,-35.001</coordinates>',route)

    def test_transit(self):
        # Two short runs on opposite sides of a hole must take a detour.
        def rectangle(x,y,w,h):
            return [[x,y],[x+w,y],[x+w,y+h],[x,y+h],[x,y]]
        def plot(n,*rings):
            return dict(number=n,geometry=dict(type='Polygon',coordinates=rings))
        body=dict(version=1,spacing=100,
                  basemap='https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
                  plots=[plot(1,rectangle(147,-35,.001,.0005),rectangle(147.0004,-34.9999,.0002,.0003)),
                         plot(2,rectangle(147.005,-35,.001,.0005)),
                         plot(3,rectangle(147.002,-35,.001,.0005))])
        plots=self.client._request('plots',data=body)['plots']
        self.assertEqual([p['number'] for p in plots],[1,3,2])
        self.assertGreater(len(plots[0]['transits'][1]),2)
        end=None
        for p in plots:
            self.assertEqual(len(p['transits']),len(p['routes']))
            for bridge,run in zip(p['transits'],p['routes']):
                if end is None:
                    self.assertEqual(bridge,[])
                else:
                    self.assertEqual(bridge[0],end)
                    self.assertEqual(bridge[-1],run[0])
                    for (x,y),(u,v) in zip(bridge,bridge[1:]):
                        for i in range(101):
                            a,b=x+(u-x)*i/100,y+(v-y)*i/100
                            self.assertFalse(147.0004<=a<=147.0006 and -34.9999<=b<=-34.9996)
                end=run[-1]
        body['plots'].append(plot(4,rectangle(147.00042,-34.9998,.0001,.0001)))
        self.denied('INVALID_PLOTS',self.client._request,'plots',data=body)

    def test_plan(self):
        api = self.client
        self.denied("INVALID_PLAN", api.create, "Low", altitude_m=5)
        project = api.create("Example", request_id="123", max_waypoints=200)
        self.assertEqual(project, api.create("Example", max_waypoints=200, request_id="123"))
        self.denied("REVISION_CONFLICT", api.create, "Other", request_id="123")
        self.assertFalse(project["plan"]["flight_ready"])
        self.assertEqual(len(project["plan"]["parts"]), 2)
        for part in project["plan"]["parts"]:
            self.assertNotIn("path", part)
            data = api.download(project["id"], part["part_id"])
            self.assertEqual(hashlib.sha256(data).hexdigest(), part["sha256"])
        self.denied("UNKNOWN_PART", api.download, project["id"], "../project.json")
        self.denied("INVALID_PROJECT_ID", api.load, "../../")

    def test_revision(self):
        api = self.client
        survey = json.loads((ROOT / "contracts/survey.json").read_text())
        first = api.create("Custom", survey=survey)
        self.assertEqual(api.create("Custom", survey=survey), first)
        self.denied("INVALID_SURVEY", api.create, "Other", survey=dict(survey, synthetic=False))
        current = api.create("Update", survey=dict(survey, revision=3))
        self.denied("STALE_REVISION", api.load, first["id"])
        self.denied("STALE_REVISION", api.create, "Custom", survey=survey)
        self.assertEqual([p["id"] for p in api.list()], [current["id"]])

    def test_publication(self):
        api = self.client
        project = api.create("Canvas")["id"]
        other = api.create("Second")["id"]
        image = fixture()
        metadata = dict(bounds=[147, -35, 147.003, -34.997], crs="EPSG:4326", source="Synthetic",
                        units="RGB", uncertainty="Unknown", acquired_at="2026-12-20T00:00:00Z")
        self.denied("INVALID_PNG", api.upload, project, image[:-5], metadata)
        self.denied("MISALIGNED_LAYER", api.upload, project, image, dict(metadata, bounds=[0,1,2,3]))
        review = api.upload(project, image, metadata)
        self.assertEqual(review["state"], "review")
        self.assertEqual(review, api.upload(project, image, metadata))
        self.denied("CONTENT_CONFLICT", api.upload, project, image, dict(metadata, source="Other"))
        self.denied("NOT_PUBLISHED", api.published, project)
        self.assertEqual(api._request("image", project, raw=True), image)
        self.denied("REVIEW_REQUIRED", api._request, "approve", project, data={"sha256":"0"*64})
        approval = {"sha256":hashlib.sha256(image).hexdigest()}
        released = api._request("approve", project, data=approval)
        self.assertEqual(api._request("approve", project, data=approval), released)
        self.assertEqual(released["state"], "published")
        self.assertEqual(api.published(project), image)
        self.assertEqual(api.load(other)["state"], "planned")
        self.denied("NOT_PUBLISHED", api.published, other)
