from http.client import HTTPConnection
import json
import threading
import unittest
from unittest.mock import patch

from .server import Companion, serve, windows_counts
from .simulator import Demo


class CompanionTest(unittest.TestCase):
    def setUp(self):
        self.sim = Demo()
        self.app = Companion(self.sim, demo=True)
        self.stamp = None

    def act(self, name):
        status, data = self.app.run(name, self.stamp)
        self.assertEqual(status, 200, data.get("failure"))
        self.stamp = data["stamp"]
        return data

    def test_recovery_and_approval(self):
        self.act("status")
        self.act("plan")
        self.assertEqual(self.act("disconnect")["error"], "DISCONNECTED")
        self.assertEqual(self.act("transfer")["state"], "awaiting_photos")
        self.assertEqual(self.act("import")["imported"], 24)
        self.assertEqual(self.act("import")["duplicates"], 24)
        self.assertEqual(self.app.run("approve", self.stamp)[0], 409)
        self.act("process")
        self.assertEqual(self.act("interrupt")["error"], "INTERRUPTED")
        self.assertEqual(self.act("upload")["state"], "review")
        self.assertEqual(self.act("approve")["state"], "published")
        self.assertEqual(self.act("new")["assessment_id"], "A02")

    def test_stale_approval_cannot_affect_changed_review(self):
        for action in ("status", "plan", "transfer", "import", "process", "upload"):
            self.act(action)
        for field, value in (("revision", 3), ("survey_id", "other"),
                             ("assessment_id", "A02"), ("preview_png", "different")):
            with patch.dict(self.sim.data, {field: value}):
                self.assertEqual(self.app.run("approve", self.stamp), (409, {"failure": "Stale view"}))
                self.assertEqual(self.sim.data["state"], "review")

    def test_diagnostics_exclude_private_data(self):
        self.sim.data.update(assessor_token="secret-token", message="private text")
        data = self.act("status")
        with patch.object(self.sim, "action", side_effect=RuntimeError("secret-token")):
            status, error = self.app.run("plan", self.stamp)
        self.assertEqual(status, 409)
        report = json.dumps([data["diagnostics"], error, self.act("status")["diagnostics"]])
        for forbidden in ("secret-token", "private text", "geometry", "assessment_id"):
            self.assertNotIn(forbidden, report)

    def test_device_events_are_observation_only(self):
        with patch("desktop.server.subprocess.check_output", return_value="1\r\n2\r\n"):
            counts = windows_counts()
        self.assertEqual(counts, {"removable": 1, "portable": 2})
        for event in (counts, counts, {"removable": 0, "portable": 2}, {}):
            self.app.observe(event)
        data = self.act("status")
        self.assertEqual(data["state"], "idle")
        self.assertEqual(len(data["diagnostics"]["events"]), 3)
        self.assertEqual(data["diagnostics"]["events"][0]["outcome"], "unavailable")

    def test_origin_host_and_actions(self):
        with serve(self.app) as server:
            worker = threading.Thread(target=server.serve_forever, args=(.02,))
            worker.start()
            try:
                def response(path, **overrides):
                    client = HTTPConnection(server.authority, timeout=3)
                    headers = {"Origin": "http://" + server.authority, "X-Companion": "1"}
                    client.request("POST", path, headers={**headers, **overrides})
                    result = client.getresponse()
                    result.read()
                    client.close()
                    return result.status

                self.assertEqual(response("/action/status"), 200)
                self.assertEqual(response("/action/status", Host="example.org"), 403)
                self.assertEqual(response("/action/status", Origin="https://example.org"), 403)
                self.assertEqual(response("/action/status", **{"X-Companion": ""}), 403)
                self.assertEqual(response("/action/../../index.html"), 404)
                self.assertEqual(response("/action/plan"), 409)
            finally:
                server.shutdown()
                worker.join()


if __name__ == "__main__":
    unittest.main()
