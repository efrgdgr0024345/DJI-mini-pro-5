# DJI Mini 5 Pro • BAL survey automation

**Planning stage.** Confirmed kit is a DJI Mini 5 Pro and DJI RC 2 with built-in screen. Firmware, DJI Fly version, USB access and camera behaviour remain untested. No flight-ready files are provided.

## Where the height data comes from

The [DJI Mini 5 Pro](https://www.dji.com/mini-5-pro/specs) has forward-facing LiDAR for [obstacle sensing](https://repair.dji.com/help/content?customId=01700011759&lang=en&paperDocType=ARTICLE&re=US&spaceId=17). This workflow uses overlapping geotagged camera photos for photogrammetry. It expects no survey LiDAR data from the aircraft.

Any LiDAR-derived bare-earth terrain comes from an independent source such as ELVIS. Where reliable ground elevations are unavailable, show imagery and validated surface elevations only. Mark height above ground and terrain slope as unknown in those areas.

## What success looks like

From a Bushfire Attack Level (BAL) assessment, select **Prepare survey**. Preview the proposed coverage, connect the RC 2 and transfer the reviewed mission. The pilot checks the route in DJI Fly, controls launch and supervises the flight. Insert the aircraft card into the laptop. The correct assessment receives a current aerial overlay, surface elevations and, where justified, heights above ground. Only exceptions should require manual file handling.

## First experiment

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

On owner start, follow [AGENTS.md](AGENTS.md). One Codex supervisor establishes a shared survey contract and then assigns five workers in parallel. Track [progress](PROGRESS.md), [decisions](DECISIONS.md) and [acceptance checks](https://github.com/efrgdgr0024345/DJI-mini-pro-5/issues/1). Start with simulated devices and synthetic fixtures. Native RC 2 evidence is required for compatibility claims.

The final demonstration must start from a fresh assessment and finish with reviewed layers on that same assessment, including recovery from a disconnected cable and a repeated card insertion.

## Research starting points

- [DJI manual](https://dl.djicdn.com/downloads/DJI_Mini_5_Pro/UM/2025/DJI_Mini_5_Pro_User_Manual_en.pdf) and [CASA operating requirements](https://www.casa.gov.au/drones/operator-accreditation-certificate/drone-weight-categories-and-requirements)
- [RC2 KMZsync](https://github.com/mpinnuck/DJI_RC2_KMZsync) and [Mini 5 Pro field report](https://www.altamiradrones.com/guides/planning-flights-dji-mini-5-pro/) describe unofficial workflows. Verify on the target kit and review licences before reuse.
- [PyODM](https://github.com/OpenDroneMap/PyODM), [NodeODM](https://github.com/OpenDroneMap/NodeODM) and [Geoscience Australia ELVIS](https://www.ga.gov.au/scientific-topics/national-location-information/elvis-elevation-information-system)
