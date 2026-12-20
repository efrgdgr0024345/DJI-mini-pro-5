"""Compare two private, independently exported KMZs without extracting them."""

import argparse
from pathlib import Path
import zipfile
import zlib

from .adapter import _digest

LIMIT = 64 * 1024 * 1024


def compare(first: Path, second: Path) -> dict:
    if first.samefile(second):
        raise ValueError("Two independent exports required")
    if max(first.stat().st_size, second.stat().st_size) > LIMIT:
        raise ValueError("Archive exceeds inspection limit")
    if _digest(first) != _digest(second):
        raise ValueError("Exports differ")
    with zipfile.ZipFile(first) as archive:
        entries = archive.infolist()
        if not entries or len(entries) > 1024 or sum(i.file_size for i in entries) > LIMIT:
            raise ValueError("Empty or oversized archive")
        if archive.testzip() is not None:
            raise ValueError("Archive corruption")
        names = [i.filename.lower() for i in entries]
        if len(names) != len(set(names)):
            raise ValueError("Ambiguous duplicate archive entries")
        return {
            "identical": True,
            "entries": len(names),
            "template_kml": "wpmz/template.kml" in names,
            "waylines_wpml": "wpmz/waylines.wpml" in names,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    args = parser.parse_args()
    try:
        print(compare(args.first, args.second))
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, zlib.error):
        parser.exit(1, "Exports missing, different or invalid. Stop for private inspection.\n")
