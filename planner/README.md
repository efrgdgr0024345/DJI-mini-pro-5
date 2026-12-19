# Synthetic flight planner

Use PHP 8.2+ CLI with ZIP and DOM extensions (Debian packages `php-cli php-zip php-xml`). There are no Composer or network dependencies. Run from the repository root with a private, writable output folder outside Git.

```sh
php planner/test.php
php planner/plan.php contracts/survey.json "$HOME/synthetic-plans"
```

The second command writes preview KMZs and emits JSON to stdout. Read `coverage.missed`, `coverage.samples`, `preview` and `parts`. A nonzero exit reports an error to stderr. Use only outputs listed in a successful response. Each part lists its ID, absolute local path, name, byte count, SHA-256, capture count and estimated seconds. The archive embeds the v1 survey with ordered photo positions and a two-dimensional KML preview. It intentionally omits executable waylines. **Never load this archive onto a controller or use it for flight.**

## Planning model

- Start with [survey v1](../contracts/README.md), part P01. All coordinates are longitude, latitude. Keep the site within 2 km of takeoff, below 80° absolute latitude, with at most 512 vertices and 5,000 captures. Synthetic surveys only. The planner validates coordinates, ring topology, references, capture action and altitude before generating tracks.
- Horizontal strips alternate direction. Even/odd clipping removes exclusions and splits disconnected runs. A track feature is a line or singleton point. No transit route between runs is approved or drawn. Exclusions constrain capture centres and strips. Photo footprints may extend outside the site or over excluded ground.
- The illustrative nadir footprint is 1.5 times height across the east axis and one height across the north axis. Grid spacing uses minimum modelled clearance, requested overlap fractions, capture interval and a 6 m/s speed cap. This model omits lens calibration and perspective on slopes. The independent coverage audit samples interior spans at intervals up to 5 m and marks the first 100 missed points. Narrow details can fall between rows. Zero sampled misses does not guarantee full coverage.
- With null terrain the preview assumes level ground for spacing only. Slope and height above ground stay unknown. To simulate a sloping surface, replace terrain with `{"type":"plane","vertical_datum":"AHD","east_grade":0.02,"north_grade":0.05}`. This plane passes through takeoff, rising 2 m per 100 m east and 5 m per 100 m north. Photo altitude remains fixed relative to takeoff.
- Optional top-level `battery_s` defaults to 1800 and `max_waypoints` to 500. Each part allows 45 s for takeoff and landing plus direct travel between captures and back home, reserving 25% battery. This optimistic estimate excludes wind, turns, climb variation, obstacles and detours. No automatic return behaviour is encoded.

## Local comparison

On a private machine only, after approved read-only export of a disposable native mission, run `php planner/compare.php PREVIEW.kmz PRIVATE_COPY.kmz`. The tool reads the preview and `wpmz/waylines.wpml` directly from ZIP without extracting files. It reports counts and comparisons of document-order points, relative height mode and heights. Compare positions only if both files represent equivalent synthetic inputs. A successful command means the report was generated. Inspect its booleans and action counts. It does not establish controller support, validate action timing or verify launch or end behaviour. Keep both archives and site data private.

## Handoff

`geometry.php` handles local projection, topology, clipping and gap sampling. `plan.php` creates the preview and artifacts. `compare.php` performs read-only comparison. `test.php` covers irregular boundaries, exclusions, missing terrain, slopes, splits, gap detection, repeatability, invalid requests and mock WPML comparisons. Four groups passed with PHP 8.4 against baseline 571cfd5. The fixture produced 342 captures and 2,812 audit samples with zero misses. The mock archive uses synthetic XML only. Checks 2 and 3 in Issue #1 still need real calibration, private native comparison and supervised DJI Fly review. No device access, flight or field validation occurred.
