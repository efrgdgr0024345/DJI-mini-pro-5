from pathlib import Path
import tempfile
import unittest
import zipfile

from controller.check_exports import compare


class ExportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.first = Path(tmp.name) / "a.kmz"
        self.second = Path(tmp.name) / "b.kmz"
        with zipfile.ZipFile(self.first, "w") as archive:
            archive.writestr("wpmz/waylines.wpml", "synthetic")
        self.second.write_bytes(self.first.read_bytes())

    def test_repeat(self):
        self.assertEqual(compare(self.first, self.second), {
            "identical": True, "entries": 1, "template_kml": False, "waylines_wpml": True
        })

    def test_reject_same_file_and_different_export(self):
        with self.assertRaises(ValueError):
            compare(self.first, self.first)
        self.second.write_bytes(b"different")
        with self.assertRaises(ValueError):
            compare(self.first, self.second)

    def test_corrupt_crc(self):
        for path in (self.first, self.second):
            path.write_bytes(path.read_bytes().replace(b"synthetic", b"synthetix"))
        with self.assertRaises(ValueError):
            compare(self.first, self.second)
