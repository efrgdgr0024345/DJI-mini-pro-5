"""Deterministic geotagged test card and transactional content-addressed intake."""

from contextlib import closing
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
import json
from math import isfinite
from pathlib import Path
import sqlite3

import numpy as np
from osgeo import ogr
from PIL import Image, TiffImagePlugin

ogr.UseExceptions()
GRID, TILE = 6, 48
START = datetime(2026, 1, 1, tzinfo=timezone.utc)
STAMP = "%Y:%m:%d %H:%M:%S"


def identity(survey):
    return tuple(survey[k] for k in ("assessment_id", "survey_id", "revision", "part_id"))


def key(survey):
    return sha256(json.dumps(identity(survey)).encode()).hexdigest()


def marker(survey):
    """Bind the synthetic card to immutable source parameters, in addition to GPS checks."""
    plan = [identity(survey), survey["geometry"], survey["capture"], survey.get("positions"),
            survey["takeoff"], survey["vertical_datum"], survey["altitude_m"]]
    return "Synthetic survey tile v1 UTC " + sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()


def footprint(survey):
    if (survey["version"] != 1 or survey["synthetic"] is not True
            or survey["crs"] != "EPSG:4326" or survey["geometry"]["type"] != "Polygon"):
        raise ValueError("Synthetic WGS84 polygon required")
    poly = ogr.CreateGeometryFromJson(json.dumps(survey["geometry"]))
    if poly is None or not poly.IsValid() or poly.IsEmpty():
        raise ValueError("Invalid footprint")
    w, e, s, n = poly.GetEnvelope()
    if not (-180 <= w < e <= 180 and -90 < s < n < 90):
        raise ValueError("Invalid coordinates")
    return poly, [w, s, e, n]


def route(survey):
    """One simulated capture per intersecting tile. Use an interior GPS point."""
    poly, (w, s, e, n) = footprint(survey)
    dx, dy = (e-w)/GRID, (n-s)/GRID
    captures = []
    points = {}
    for idx, (lon, lat) in enumerate(survey.get("positions", [])):
        location = ogr.Geometry(ogr.wkbPoint)
        location.AddPoint_2D(lon, lat)
        if poly.Contains(location):
            cell = int((n-lat)/dy), int((lon-w)/dx)
            points.setdefault(cell, []).append((idx, lon, lat))
    for row in range(GRID):
        for col in range(GRID) if row % 2 == 0 else reversed(range(GRID)):
            x, y = w+col*dx, n-row*dy
            ring = ogr.Geometry(ogr.wkbLinearRing)
            for a, b in [(x,y), (x+dx,y), (x+dx,y-dy), (x,y-dy), (x,y)]:
                ring.AddPoint_2D(a, b)
            tile = ogr.Geometry(ogr.wkbPolygon)
            tile.AddGeometry(ring)
            piece = tile.Intersection(poly)
            if piece.Area() < dx*dy*1e-8:
                continue
            point = piece.PointOnSurface()
            if "positions" in survey:
                if (row, col) not in points:
                    continue
                idx, lon, lat = min(points[row, col], key=lambda p:
                    ((p[1]-point.GetX())/dx)**2 + ((p[2]-point.GetY())/dy)**2)
            else:
                idx, lon, lat = len(captures), point.GetX(), point.GetY()
            stamp = START + timedelta(seconds=idx*survey["capture"]["interval_s"])
            captures.append((row, col, lon, lat, stamp))
    if not captures:
        raise ValueError("No planned captures in survey")
    return sorted(captures, key=lambda capture: capture[-1])


def _dms(coord):
    rational = TiffImagePlugin.IFDRational
    degrees = int(abs(coord))
    minutes = (abs(coord)-degrees)*60
    return rational(degrees), rational(int(minutes)), rational(round(minutes%1*60e6), 10**6)


def make_card(survey, card):
    directory = Path(card) / "DCIM"
    directory.mkdir(parents=True, exist_ok=True)
    # Aerial-like synthetic texture with a road, paddocks and scattered crowns.
    y, x = np.indices((GRID*TILE, GRID*TILE))
    rng = np.random.default_rng(7)
    field = (x//60 + y//100) % 2
    rgb = np.where(field[..., None], [156, 148, 91], [109, 132, 77])
    for cx, cy in rng.integers(0, GRID*TILE, (160, 2)):
        rgb[(x-cx)**2 + (y-cy)**2 < rng.integers(8, 60)] = [45, 85, 51]
    rgb[np.abs(x-y*.45-45) < 5] = [201, 192, 174]
    rgb = np.clip(rgb + rng.normal(0, 7, (*x.shape, 1)), 0, 255).astype("uint8")
    for slot, (row, col, lon, lat, stamp) in enumerate(route(survey)):
        exif = Image.Exif()
        exif[34853] = {1: "N" if lat >= 0 else "S", 2: _dms(lat),
                       3: "E" if lon >= 0 else "W", 4: _dms(lon)}
        exif[306] = stamp.strftime(STAMP)
        exif[270] = marker(survey)
        tile = rgb[row*TILE:(row+1)*TILE, col*TILE:(col+1)*TILE]
        image = BytesIO()
        Image.fromarray(tile).save(image, "JPEG", exif=exif, quality=95)
        dest = directory / f"SIM_{slot:04d}.JPG"
        if dest.exists() and dest.read_bytes() == image.getvalue():
            continue
        with dest.open("xb") as output:
            output.write(image.getvalue())


def _read(blob):
    with Image.open(BytesIO(blob)) as img:
        if img.format != "JPEG" or img.size != (TILE, TILE):
            raise ValueError("unexpected_format")
        exif = img.getexif()
        gps = exif.get_ifd(34853)
        if not gps:
            raise ValueError("missing_gps")
        if not isinstance(exif.get(270), str) or not exif[270].startswith("Synthetic survey tile v1 UTC "):
            raise ValueError("unsupported_capture")
        stamp = datetime.strptime(exif[306], STAMP).replace(tzinfo=timezone.utc)
        img.load()

    def coord(ref, dms, directions):
        if ref not in directions or len(dms) != 3:
            raise ValueError("invalid_gps")
        deg, minute, second = map(float, dms)
        if not (0 <= minute < 60 and 0 <= second < 60 and isfinite(deg) and deg >= 0):
            raise ValueError("invalid_gps")
        return (deg + minute/60 + second/3600) * (1 if ref == directions[0] else -1)

    return coord(gps[3], gps[4], ("E","W")), coord(gps[1], gps[2], ("N","S")), stamp, exif[270]


def ledger(root):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(root / "intake.sqlite")
    db.execute("""CREATE TABLE IF NOT EXISTS photos(
        digest TEXT PRIMARY KEY, job TEXT, row INTEGER, col INTEGER,
        jpeg BLOB NOT NULL, UNIQUE(job, row, col))""")
    return db


def ingest(surveys, card, root):
    """Offer all candidate jobs, including other assessments. Hold uncertain matches."""
    surveys = list(surveys)
    jobs = {}
    for survey in surveys:
        family = (survey["assessment_id"], survey["survey_id"])
        jobs[family] = max(jobs.get(family, 0), survey["revision"])
    candidates = [(key(s), footprint(s)[0], route(s)) for s in surveys
                  if s["revision"] == jobs[s["assessment_id"], s["survey_id"]]]
    markers = {key(s): marker(s) for s in surveys}
    result = {"imported": 0, "duplicates": 0, "held": 0, "reasons": {}}

    def hold(reason):
        result["held"] += 1
        result["reasons"][reason] = result["reasons"].get(reason, 0) + 1

    folder = Path(card) / "DCIM"
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("Expected local DCIM directory")
    with closing(ledger(root)) as db:
        for file in sorted(folder.rglob("*")):
            if file.is_symlink() or not file.is_file() or file.suffix.lower() not in (".jpg", ".jpeg"):
                continue
            if file.stat().st_size > 1024*1024:
                hold("oversize")
                continue
            blob = file.read_bytes()
            digest = sha256(blob).hexdigest()
            try:
                lon, lat, stamp, provenance = _read(blob)
            except (KeyError, ValueError, OSError, TypeError, SyntaxError,
                    Image.DecompressionBombError, ArithmeticError) as exc:
                hold("missing_gps" if str(exc) == "missing_gps" else "invalid_photo")
                continue
            point = ogr.Geometry(ogr.wkbPoint)
            point.AddPoint_2D(lon, lat)
            hits = [(job, row, col) for job, poly, positions in candidates
                    if poly.Contains(point) for row, col, x, y, t in positions
                    if abs((stamp-t).total_seconds()) <= .5
                    and abs(x-lon) < 1e-5 and abs(y-lat) < 1e-5]
            if len(hits) != 1:
                hold("ambiguous" if hits else "unmatched")
                continue
            if markers[hits[0][0]] != provenance:
                hold("wrong_survey_or_revision")
                continue
            with db:
                inserted = db.execute("INSERT OR IGNORE INTO photos VALUES (?,?,?,?,?)",
                                      (digest, *hits[0], blob)).rowcount
                stored = db.execute("SELECT jpeg FROM photos WHERE digest=? AND job=? AND row=? AND col=?",
                                    (digest, *hits[0])).fetchone()
                if not stored:
                    hold("conflicting_assignment")
                    continue
                if sha256(stored[0]).hexdigest() != digest:
                    raise IOError("Imported photo checksum mismatch")
                result["imported" if inserted else "duplicates"] += 1
    return result
