"""Build a local synthetic test mosaic and gate terrain-derived products."""

from contextlib import closing
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from osgeo import gdal, ogr, osr
from PIL import Image
from PIL.PngImagePlugin import PngInfo

from .card import GRID, START, TILE, footprint, key, ledger, marker, route

gdal.UseExceptions()
SIZE = GRID*TILE
NODATA = -9999.0


def _srs():
    crs = osr.SpatialReference()
    crs.ImportFromEPSG(4326)
    crs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return crs


def _mask(poly, transform):
    vectors = ogr.GetDriverByName("Memory").CreateDataSource("")
    layer = vectors.CreateLayer("site", _srs(), ogr.wkbPolygon)
    feature = ogr.Feature(layer.GetLayerDefn())
    feature.SetGeometry(poly)
    layer.CreateFeature(feature)
    raster = gdal.GetDriverByName("MEM").Create("", SIZE, SIZE, 1, gdal.GDT_Byte)
    raster.SetSpatialRef(_srs())
    raster.SetGeoTransform(transform)
    gdal.RasterizeLayer(raster, [1], layer, burn_values=[1])
    return raster.ReadAsArray().astype(bool)


def _write(path, pixels, transform, datum=None):
    rgba = pixels.ndim == 3
    dtype = gdal.GDT_Byte if rgba else gdal.GDT_Float32
    ds = gdal.GetDriverByName("GTiff").Create(
        str(path), SIZE, SIZE, 4 if rgba else 1, dtype, options=["COMPRESS=DEFLATE"])
    ds.SetGeoTransform(transform)
    ds.SetSpatialRef(_srs())
    ds.SetMetadataItem("SOURCE", "Synthetic simulation")
    if rgba:
        for i in range(4):
            band = ds.GetRasterBand(i+1)
            band.SetColorInterpretation(gdal.GCI_RedBand+i)
            band.WriteArray(pixels[:, :, i])
    else:
        ds.SetMetadataItem("VERTICAL_DATUM", datum)
        band = ds.GetRasterBand(1)
        band.SetUnitType("degree" if path.stem == "slope" else "m")
        band.SetNoDataValue(NODATA)
        band.WriteArray(np.where(np.isfinite(pixels), pixels, NODATA))
    ds.FlushCache()
    ds = None


def _checks(array, samples, tolerance):
    """Require independent samples as [row, col, expected_m] triples."""
    if not samples or not 0 < tolerance < np.inf:
        raise ValueError("Missing checkpoints or tolerance")
    errors = []
    for row, col, expected in samples:
        if not (0 <= row < SIZE and 0 <= col < SIZE):
            raise ValueError("Checkpoint out of range")
        errors.append(array[row, col]-expected)
    errors = np.array(errors, dtype=float)
    if not np.isfinite(errors).all() or np.max(np.abs(errors)) > tolerance:
        raise ValueError("Checkpoint failed")
    return {"bias_m": float(errors.mean()), "rmse_m": float(np.sqrt((errors**2).mean())),
            "max_abs_m": float(np.max(np.abs(errors))), "samples": len(errors)}


def derive(terrain, dsm, transform, datum, mask):
    """Accept an explicitly supplied local, ground-validated synthetic DTM only."""
    if not terrain:
        return None, None, {"reason": "Missing terrain"}
    try:
        if terrain["ground_validated"] is not True or not terrain["source"].strip():
            raise ValueError("Unverified ground")
        if terrain["acquired_at"] != START.date().isoformat():
            raise ValueError("Acquisition date mismatch")
        path = Path(terrain["path"]).resolve(strict=True)
        if not path.is_file() or path.suffix.lower() not in {".tiff", ".tif"}:
            raise ValueError("Expected local terrain GeoTIFF")
        ds = gdal.OpenEx(str(path), gdal.OF_RASTER, allowed_drivers=["GTiff"])
        if (ds is None or ds.RasterCount != 1 or ds.RasterXSize != SIZE or ds.RasterYSize != SIZE
                or not ds.GetSpatialRef() or not ds.GetSpatialRef().IsSame(_srs())
                or not np.allclose(ds.GetGeoTransform(), transform, rtol=0, atol=1e-12)):
            raise ValueError("Terrain grid or CRS mismatch")
        band = ds.GetRasterBand(1)
        if (not datum or ds.GetMetadataItem("VERTICAL_DATUM") != datum
                or band.GetUnitType() != "m" or band.GetScale() not in (None, 1)
                or band.GetOffset() not in (None, 0)):
            raise ValueError("Terrain reference or units mismatch")
        dtm = band.ReadAsArray().astype(float)
        valid = mask & np.isfinite(dtm) & (band.GetMaskBand().ReadAsArray() > 0)
        if band.GetNoDataValue() is not None:
            valid &= dtm != band.GetNoDataValue()
        dtm[~valid] = np.nan
        height = dsm - dtm
        stats = {"source": terrain["source"], "acquired_at": terrain["acquired_at"],
                 "gaps": int(np.count_nonzero(mask & ~valid))}
        for name, array in (("ground", dtm), ("surface", dsm), ("object", height)):
            stats[name] = _checks(array, terrain[name+"_checks"], terrain["tolerance_m"])
        # Central differences in metres using local WGS84 ellipsoid radii.
        lat = np.radians(transform[3] + (np.arange(SIZE)[:, None]+.5)*transform[5])
        e2 = 0.00669437999014
        scale = 1-e2*np.sin(lat)**2
        dx = np.radians(transform[1])*6378137*np.cos(lat)/np.sqrt(scale)
        dy = np.radians(transform[5])*6378137*(1-e2)/scale**1.5
        gy, gx = np.gradient(dtm)
        slope = np.degrees(np.arctan(np.hypot(gy/dy, gx/dx)))
        slope[~valid] = np.nan
        return height, slope, stats
    except (KeyError, OSError, TypeError, IndexError, ValueError, RuntimeError, AttributeError) as exc:
        return None, None, {"reason": str(exc) if isinstance(exc, ValueError) else "Invalid terrain"}


def process(survey, root, *, terrain=None):
    """Rebuild from verified intake. No network, sensor inference or publication."""
    root = Path(root).resolve()
    job = key(survey)
    poly, bounds = footprint(survey)
    w, s, e, n = bounds
    transform = (w, (e-w)/SIZE, 0, n, 0, -(n-s)/SIZE)
    captures = route(survey)
    expected = {(row, col) for row, col, *_ in captures}
    coverage = np.zeros((SIZE, SIZE), dtype=bool)
    for row, col in expected:
        coverage[row*TILE:(row+1)*TILE, col*TILE:(col+1)*TILE] = True
    pixels = np.zeros((SIZE, SIZE, 4), dtype=np.uint8)
    provenance = marker(survey)
    with closing(ledger(root)) as db:
        rows = db.execute("SELECT digest,row,col,jpeg FROM photos WHERE job=?", (job,))
        for digest, row, col, blob in rows:
            if sha256(blob).hexdigest() != digest or (row, col) not in expected:
                raise IOError("Corrupted intake")
            expected.remove((row, col))
            with Image.open(BytesIO(blob)) as image:
                if image.getexif().get(270) != provenance:
                    raise ValueError("Intake does not match current plan")
                pixels[row*TILE:(row+1)*TILE, col*TILE:(col+1)*TILE, :3] = image.convert("RGB")
    if expected:
        raise ValueError(f"Incomplete card: {len(expected)} missing photos")
    footprint_mask = _mask(poly, transform)
    mask = footprint_mask & coverage
    if not mask.any():
        raise ValueError("Empty survey mask")
    pixels[~mask] = 0
    pixels[mask, 3] = 255
    # Explicitly model synthetic surface truth. These are NOT measured elevations.
    y, x = np.indices(mask.shape)
    floor = survey["takeoff"][2] + x*.01 + y*.02
    dsm = np.where(mask, floor + np.where((x-60)**2+(y-70)**2 < 400, 8, 0), np.nan)
    datum = survey["vertical_datum"]
    height, slope, quality = derive(terrain, dsm, transform, datum, mask)
    meta = {"bounds": bounds, "crs": "EPSG:4326", "units": "RGB",
            "acquired_at": captures[0][-1].isoformat().replace("+00:00", "Z"),
            "source": "Synthetic geotagged imagery", "uncertainty": "Uncalibrated simulation",
            "coverage": float(mask.sum()/footprint_mask.sum()), "covered_pixels": int(mask.sum()),
            "vertical_datum": datum, "terrain": quality}
    dest = root / job
    dest.mkdir(exist_ok=True)
    result = {"bounds": bounds, "metadata": meta, "height_agl": None, "slope": None,
              "artifacts": []}
    with TemporaryDirectory(dir=dest) as tmp:
        folder = Path(tmp)
        _write(folder/"ortho.tif", pixels, transform)
        _write(folder/"surface.tif", dsm, transform, datum)
        # The digest covers both layers. The ancillary private PNG chunk is
        # dropped by unaware image editors when the pixel geometry changes.
        info = PngInfo()
        surface = np.where(mask, dsm, NODATA).astype(">f4")
        info.add(b"baLS", b"DSM1" + surface.tobytes())
        Image.fromarray(pixels).save(folder/"preview.png", pnginfo=info)
        (folder/"preview.pgw").write_text(
            "\n".join(map(str, (transform[1], 0, 0, transform[5], w+transform[1]/2,
                               n+transform[5]/2)))+"\n")
        (folder/"preview.prj").write_text(_srs().ExportToWkt())
        outputs = {"preview": "preview.png", "geotiff": "ortho.tif", "dsm": "surface.tif"}
        for name, value in (("height_agl", height), ("slope", slope)):
            if value is not None:
                _write(folder/(name+".tif"), value, transform, datum)
                outputs[name] = name+".tif"
            else:
                (dest/(name+".tif")).unlink(missing_ok=True)
        for path in sorted(folder.iterdir()):
            result["artifacts"].append({"name": path.name, "bytes": path.stat().st_size,
                                        "sha256": sha256(path.read_bytes()).hexdigest()})
            path.replace(dest/path.name)
        result.update({k: str(dest/v) for k, v in outputs.items()})
        result["sha256"] = sha256(Path(result["preview"]).read_bytes()).hexdigest()
        (folder/"manifest.json").write_text(json.dumps({"metadata": meta,
                    "artifacts": result["artifacts"]}, indent=2)+"\n")
        (folder/"manifest.json").replace(dest/"manifest.json")
    return result
