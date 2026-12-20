from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from controller import adapter


class TransferTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        contract = Path(__file__).resolve().parents[1] / "contracts"
        self.survey = json.loads((contract / "survey.json").read_text())
        self.expected = json.loads((contract / "expected.json").read_text())
        self.part = {"part_id": "P01", "path": self.root / "input.kmz"}
        self.write(b"abc")

    def write(self, data):
        self.part["path"].write_bytes(data)
        self.part.update(sha256=sha256(data).hexdigest(), bytes=len(data))

    def send(self, **options):
        return adapter.transfer(
            self.survey, self.part, self.root, self.survey["revision"], **options
        )

    def error(self, code, retryable=False, **options):
        with self.assertRaises(adapter.TransferError) as failure:
            self.send(**options)
        self.assertEqual(failure.exception.code, code)
        self.assertEqual(failure.exception.retryable, retryable)

    def test_disconnect_resume_and_duplicate(self):
        self.error("DISCONNECTED", True, disconnect=True)
        self.assertFalse(list(self.root.rglob("slot.kmz")))
        result = self.send()
        self.assertEqual(result["sha256"], self.expected["artifact_example"]["sha256"])
        self.assertEqual(result["state"], "transferred")
        self.assertEqual(result["resumed_bytes"], 1)
        self.assertFalse(result["duplicate"])
        self.assertEqual(Path(result["path"]).read_bytes(), b"abc")
        self.assertTrue(self.send()["duplicate"])

    def test_before_transfer(self):
        self.survey["synthetic"] = False
        self.error("SIMULATION_ONLY")
        self.survey["synthetic"] = True
        self.part["sha256"] = "0" * 64
        self.error("DIGEST_MISMATCH")
        self.assertFalse((self.root / "bal-simulator-v1").exists())

    def test_obsolete(self):
        old = dict(self.survey, revision=self.expected["obsolete_revision"])
        with self.assertRaises(adapter.TransferError) as failure:
            adapter.transfer(old, self.part, self.root, self.survey["revision"])
        self.assertEqual(failure.exception.code, self.expected["obsolete_error"])
        self.send()
        self.survey = old
        self.error("STALE_REVISION")

    def test_identity_and_backup(self):
        untouched = self.root / "other.kmz"
        untouched.write_bytes(b"other")
        first = Path(self.send()["path"])
        self.part["part_id"] = "P02"
        self.write(b"second")
        second = Path(self.send()["path"])
        self.part["part_id"] = "P01"
        self.error("CONTENT_CHANGED")
        self.survey["revision"] += 1
        self.write(b"new part one")
        self.error("DISCONNECTED", True, disconnect=True)
        self.assertEqual(first.read_bytes(), b"abc")
        self.send()
        self.assertEqual(first.read_bytes(), b"new part one")
        self.assertEqual(first.with_name("backup.kmz").read_bytes(), b"abc")
        self.assertEqual(second.read_bytes(), b"second")
        self.assertEqual(untouched.read_bytes(), b"other")

    def test_interrupted_digest_cannot_change(self):
        self.error("DISCONNECTED", True, disconnect=True)
        self.write(b"def")
        self.error("CONTENT_CHANGED")
        self.write(b"abc")
        next(self.root.rglob("partial")).write_bytes(b"X")
        self.error("DIGEST_MISMATCH")

    def test_readback_failure_restores_previous_bytes(self):
        slot = Path(self.send()["path"])
        self.survey["revision"] += 1
        self.write(b"replacement")
        check = adapter._check

        def corrupt(path, digest):
            if path.samefile(slot) and digest == self.part["sha256"]:
                path.write_bytes(b"corrupt")
            check(path, digest)

        with patch.object(adapter, "_check", corrupt):
            self.error("DIGEST_MISMATCH")
        self.assertEqual(slot.read_bytes(), b"abc")
        self.send()
        self.assertEqual(slot.read_bytes(), b"replacement")

    def test_crash_after_replace(self):
        save = adapter._save

        def crash(path, state):
            if not state["pending"]:
                raise OSError("fault injected")
            save(path, state)

        with patch.object(adapter, "_save", crash):
            self.error("IO_ERROR", True)
        self.assertTrue(self.send()["duplicate"])

    def test_external_change_protected(self):
        slot = Path(self.send()["path"])
        slot.write_bytes(b"unexpected")
        self.error("DIGEST_MISMATCH")
        self.assertEqual(slot.read_bytes(), b"unexpected")

    def test_lock(self):
        slot = Path(self.send()["path"])
        with adapter._lock(slot.with_name("lock")):
            self.error("BUSY", True)


if __name__ == "__main__":
    unittest.main()
