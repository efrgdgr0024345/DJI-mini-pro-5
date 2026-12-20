# Local survey processing

This component exercises intake, geospatial file production, restart and quality gates with **synthetic data only**. It never launches a flight or publishes a layer.

## Run

From the repository root, use Python 3.11+ with GDAL Python bindings, NumPy, Pillow and Requests. On Debian 13 the packages are `python3-gdal python3-numpy python3-pil python3-requests`. Use the matching system Python so the GDAL bindings load.

```sh
/usr/bin/python3 -m unittest -v processing.test_processing
/usr/bin/python3 -m processing.benchmark
```

The tests and benchmark use temporary directories. No NodeODM service, tokens or network downloads are required.

## Integration

- `make_card(survey, card)` creates geotagged JPEG test tiles in a disposable `DCIM` folder. Never point it at a physical card. With `survey["positions"]`, it selects the nearest planned shot to a representative interior point of each intersecting cell on a 6 × 6 grid and uses the shot index for capture time. Without a plan, it simulates one capture per intersecting cell. The simulation models a tile per sampled cell. Coverage measures the fraction of in-polygon pixels in sampled cells, excluding holes. It cannot predict actual flight coverage.
- `ingest(surveys, card, root)` receives **all** candidate jobs and returns imported, duplicates, held and reasons. It checks UTC time, GPS, polygon, expected route and a synthetic plan fingerprint. It excludes obsolete revisions and holds uncertain matches on the original card. Only verified 48 × 48 synthetic JPEGs are accepted. A SHA-256 indexed SQLite ledger copies each JPEG in a transaction, checks the copy and prevents duplicate assignments. Original files remain unchanged. Use a private local root.
- `process(survey, root, terrain=None)` reconstructs the synthetic orthomosaic from the verified ledger. Retry after restart with the same parameters. Each job directory contains a manifest with exact byte counts and SHA-256 hashes, an RGBA GeoTIFF, a transparent PNG with georeferencing sidecars, and a **simulated** surface GeoTIFF. The latter uses a sloping plane and a known eight-metre object. It does not estimate real elevations. Products are staged, then replaced with the manifest written last. Retry if interrupted during replacement and verify hashes before consumption. This workflow assumes a single writer per job.
- Pass an explicit local `terrain` dictionary as shown in `test_dtm_checkpoints_nodata_and_withholding`. The synthetic policy requires the same acquisition date, matching grid, horizontal CRS, vertical datum, metre units, validated ground, source and independent ground, surface and object checkpoint triples (row, column, expected metres) with a positive tolerance. The tests hard-code expected values separately from raster generation. Bias, RMSE and maximum absolute errors are reported for passing sets. Missing ground under tree cover must be marked as NoData by the provider. The worker masks those pixels and suppresses slope where gradient neighbours are missing. Invalid datasets suppress both derived products. Height is surface minus ground, without vegetation classification.
- `NodeODM(port=3000)` in `processing.nodeodm` optionally talks directly to the REST API on loopback. Only on an explicitly provisioned local test worker, call `submit(survey, root)`, `wait(uuid)`, then `download(uuid, new_path)`. A persisted task ID prevents automatic resubmission. If a request failed before saving its ID, reconcile with the worker by job name before retrying. A partial download needs a fresh path. The archive remains unopened. The test uses a loopback HTTP stub. These tiny synthetic tiles are unsuitable for real feature matching. Live reconstruction, real camera EXIF, independent field measurements and Windows performance remain unverified.

## Handoff for issue #1, checks 5–7

Seven tests passed on Linux with Python 3.13.5, GDAL 3.10.3, NumPy 2.2.4, Pillow 11.1.0 and Requests 2.32.3. The standalone synthetic benchmark on this machine used 28 JPEGs (63,604 bytes), 0.152 s for intake and rendering, 0.046 s for repeat rendering with identical hashes, 67,680 KiB peak process RSS and 804,047 bytes on disk excluding input. The 288 × 288 raster contained 63,068 in-boundary pixels with 100% sampled grid coverage. The orthomosaic and surface GeoTIFFs occupied 169,360 and 32,013 bytes. These figures apply only to the deterministic test fixture.

All changes are under `processing/`. The public API is in `__init__.py`, card and ledger logic in `card.py`, products and validation in `raster.py`, REST calls in `nodeodm.py`, and repeatable checks in `test_processing.py` and `benchmark.py`. No third-party source or imagery is bundled.
