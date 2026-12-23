# DJI Mini 5 Pro • BAL survey automation

**Aircraft** · DJI Mini 5 Pro

**Remote controller** · DJI RC 2

**Local synthetic application.** Survey desk generates preview passes, simulates transfer and card insertion, builds local GDAL products and sends a resumable review bundle to a PHP test site. A local assessor can inspect the imagery and modeled surface before approving the layer. No generated file is flight-ready. Never copy a preview to a controller.

[Progress and evidence](PROGRESS.md) · [Acceptance issue](https://github.com/efrgdgr0024345/DJI-mini-pro-5/issues/1) · [Design decisions](DECISIONS.md)

[Planned passes](docs/Survey-plan.png) · [Imagery review](docs/Survey-review.png) · [Surface inspection](docs/BAL-map.png)

## Standalone website and API

For cPanel, [download loader.php](https://raw.githubusercontent.com/efrgdgr0024345/DJI-mini-pro-5/main/loader.php). Restrict initial access to yourself, upload only this file and set the owner PIN over HTTPS. It installs the standalone synthetic survey planner from GitHub. No BAL account, API key or Python runtime is needed for the website.

[Installation and backups](standalone/README.md) · [HTTP API and PHP example](standalone/API.md) · [Worker](standalone/WORKER.md)

## Run the integrated application

Use a trusted single-user machine. This workflow needs Python 3.11+, GDAL Python bindings, NumPy, Pillow, Requests and PHP CLI with ZIP and XML support. On Debian 13, install the packages below once. The prepared cloud computer already has them, including a user-local PHP runtime detected by the launcher.

```sh
sudo apt-get install php-cli php-zip php-xml python3-gdal python3-numpy python3-pil python3-requests
./run-local.sh --root ../survey-session
```

From the project root, the launcher opens a browser and starts two loopback-only servers. Use a dedicated private workspace for one running instance. Restart with the same command to resume, or omit `--root` for a disposable run. Stop with Ctrl+C. The default request is [survey.json](contracts/survey.json). Supply `--survey PATH` on the first run with a fresh workspace for a different **synthetic** v1 request. Keep the session directory in place because its manifest references absolute paths.

1. Select **Generate plan**. Inspect the route, exclusion, gaps and estimates under Mission parts.
2. Try **Simulate USB disconnect** and reconnect. Insert the synthetic card twice. The fixture samples 28 grid cells from 342 planned captures. On repeat insertion the imported count should remain 28.
3. Build the preview, simulate an interrupted upload and resume. Open the BAL map with the temporary local assessor code shown in Survey desk. Toggle the modeled surface and inspect the masked exclusion. Without validated terrain, ground-relative height and slope are withheld.
4. Approve only after review. An approval publishes one local layer for this assessment and revision. Refresh the companion if approval happened in the separate map tab. Start another assessment to repeat.

The [portable desktop demo](desktop/README.md) runs with `python -m desktop --demo` and uses only Python's standard library. It substitutes UI fixtures for PHP, GDAL and the BAL site. For the integrated workflow on another platform use `python -m desktop` with the dependencies above and PHP on PATH or set `PHP_BIN` to the executable.

## Verify and develop

From the repository root on Linux, run `/usr/bin/python3 -m unittest -v tests.test_workflow` with PHP on PATH. For the entire suite install Python Playwright for `python3`, install Chromium and run `ci/check.sh`. In the prepared cloud environment use `PATH=/workspace/php/bin:$PATH ci/check.sh`. Set `WORKER_PYTHON` to the interpreter with GDAL and `CHROMIUM` to the browser executable if needed. See [CI](.github/workflows/synthetic.yml) for platform jobs.

- [Contract and fixture](contracts/README.md) · [Flight planner](planner/README.md) · [Controller simulator and read-only discovery](controller/README.md)
- [Card processing and terrain](processing/README.md) · [BAL review site](bal/README.md) · [Desktop and packaging](desktop/README.md)

The implementation uses generated test imagery. The worker creates local GeoTIFFs and a review preview. Publication requires assessor approval. The optional NodeODM client has a loopback test double. Real photo reconstruction, production site integration and physical acceptance are separate. Do not expose the fixture, upload client data or use it for operational assessment.

## Where the height data comes from

The [DJI Mini 5 Pro](https://www.dji.com/mini-5-pro/specs) has forward-facing LiDAR for [obstacle sensing](https://repair.dji.com/help/content?customId=01700011759&lang=en&paperDocType=ARTICLE&re=US&spaceId=17). This workflow uses overlapping geotagged camera photos for photogrammetry. It expects no survey LiDAR data from the aircraft.

Any LiDAR-derived bare-earth terrain comes from an independent source such as ELVIS. Where reliable ground elevations are unavailable, show imagery and validated surface elevations only. Mark height above ground and terrain slope as unknown in those areas.

## What success looks like

From a Bushfire Attack Level (BAL) assessment, select **Prepare survey**. Preview the proposed coverage, connect the RC 2 and transfer the reviewed mission. The pilot checks the route in DJI Fly, controls launch and supervises the flight. Insert the aircraft card into the laptop. The correct assessment receives a current aerial overlay, surface elevations and, where justified, heights above ground. Only exceptions should require manual file handling.

## First physical experiment

1. Record aircraft and RC 2 firmware, DJI Fly build, Windows architecture and camera mode. Create a disposable DJI Fly mission with a photo action. Keep the original privately.
2. Connect by USB data cable. Test read-only MTP discovery and export. Inspect the KMZ archive, waypoint ordering, altitude reference, camera actions and identifiers. Check whether the controller exposes the same files after reconnecting.
3. Back up the disposable slot, verify its checksum and test restoration. Only then try a small generated mission in that slot. Compare the reopened preview with the plan, including coordinates, heights, camera actions, end behaviour and any DJI Fly adjustments. Stop on discrepancies.
4. After pilot review at a suitable test site, compare actual geotagged images with expected captures and process a small dataset. Record failures as well as successes. Repeat after firmware changes.

If USB writes are unavailable, retain a manual KMZ export and document the exact working transfer steps. Never assume that copying a file proves DJI Fly will execute it.

## Proposed architecture

| Component | Responsibility |
| --- | --- |
| BAL site on PHP/cPanel | Version the survey boundary, generate the grid and KMZ, show preview and progress, receive approved layers |
| Windows companion | Fetch assigned jobs over authenticated outbound HTTPS, validate downloads, manage RC 2 backups and detect cards |
| Local processing worker | Submit photos to NodeODM via PyODM, monitor progress, transform rasters with GDAL and generate web tiles |
| BAL map | Display layers with acquisition dates, source, units, uncertainty and review status |

Benchmark the available Windows ARM64 laptop before choosing a local worker. A separate x86-64 Linux worker is the fallback. Avoid a paid service dependency. No raw imagery leaves the local machine by default.

## Job and recovery rules

- Bind each archive to an assessment ID, survey ID, revision, mission part, planned footprint, take-off reference, capture settings and SHA-256 digest. A revised plan invalidates pending transfers of older revisions.
- Show planned → transferred → awaiting photos → processing → review → published. Track each mission part separately. Show the failing step, reason and retry action. A transferred mission is never evidence of a completed flight.
- Match images using capture time, GPS footprint and expected route. Hold ambiguous matches for review. Copy and verify before processing, preserve originals and deduplicate by content. Resume interrupted uploads without duplicating layers.
- Keep credentials, client coordinates, original KMZs, EXIF data and imagery out of this public repository. Use synthetic fixtures. Limit device access to paired jobs and verify ownership on every upload.

## Measurement rules

An orthomosaic shows current imagery. A digital surface model (DSM) measures visible surfaces. A bare-earth terrain model (DTM) supports ground slope. Subtracting aligned terrain from surface elevation gives object height, including roofs. Only classified vegetation should be labelled canopy height.

Check horizontal CRS, vertical datum, units, grid alignment, acquisition dates and independent checkpoints before subtraction. Record bias, RMSE, maximum error and gaps separately for terrain and surface. Agree tolerances with the assessor before field validation. Mask missing or unreliable ground, especially under canopy. Withhold derived layers when validation fails. Retain source rasters and require assessor review before use.

## Parallel development

Follow [AGENTS.md](AGENTS.md). Five workstreams share the v1 survey contract under supervisor review. Track [progress](PROGRESS.md), [decisions](DECISIONS.md) and [acceptance checks](https://github.com/efrgdgr0024345/DJI-mini-pro-5/issues/1). Start with simulated devices and synthetic fixtures. Native RC 2 evidence is required for compatibility claims.

The final demonstration must start from a fresh assessment and finish with reviewed layers on that same assessment, including recovery from a disconnected cable and a repeated card insertion.

## Research starting points

- [DJI manual](https://dl.djicdn.com/downloads/DJI_Mini_5_Pro/UM/2025/DJI_Mini_5_Pro_User_Manual_en.pdf) and [CASA operating requirements](https://www.casa.gov.au/drones/operator-accreditation-certificate/drone-weight-categories-and-requirements)
- [RC2 KMZsync](https://github.com/mpinnuck/DJI_RC2_KMZsync) and [Mini 5 Pro field report](https://www.altamiradrones.com/guides/planning-flights-dji-mini-5-pro/) describe unofficial workflows. Verify on the target kit and review licences before reuse.
- [PyODM](https://github.com/OpenDroneMap/PyODM), [NodeODM](https://github.com/OpenDroneMap/NodeODM) and [Geoscience Australia ELVIS](https://www.ga.gov.au/scientific-topics/national-location-information/elvis-elevation-information-system)
