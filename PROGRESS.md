# Development status

**Integrated synthetic workflow passed.** Five parallel components share the [v1 contract](contracts/README.md). [PR #2](https://github.com/efrgdgr0024345/DJI-mini-pro-5/pull/2) contains the implementation. [Linux, Windows and Windows 11 Arm checks](https://github.com/efrgdgr0024345/DJI-mini-pro-5/actions/runs/50511055376) passed at 04f6e36. Native controller and field checks remain open.

[Acceptance checklist](https://github.com/efrgdgr0024345/DJI-mini-pro-5/issues/1) · [Agent assignments](AGENTS.md) · [Decision log](DECISIONS.md)

| Owner | Issue #1 checks | Status | Next evidence |
| --- | --- | --- | --- |
| Supervisor | 9 and integration | Recovery and CI passed | Pilot-supervised survey and field report |
| Flight planning | 2, 3 | Synthetic checks passed | Native archive comparison and calibration |
| Controller | 1, 4 | Simulator passed | RC 2 read-only report |
| Photogrammetry | 5–7 | Synthetic grid and heights passed | Live reconstruction and independent field measurements |
| BAL integration | 8 | Local API and map passed | Confirm production site interfaces |
| Desktop | 4, 5, 8, 9 | Browser and Windows simulator passed | Native device events, signed distribution and target laptop benchmark |

## Physical checks outstanding

Record firmware and DJI Fly versions, USB access, native KMZ behaviour, Windows ARM64 compatibility and pilot-supervised field accuracy. Start with two read-only exports of the same disposable mission across a reconnect. Follow the [controller instructions](controller/README.md) and keep native archives private. No real writes are implemented. Agree field tolerances with the assessor before collecting validation data.

## Evidence log

Append date, owner, commit or PR, test command, environment, result, limitations and next action. Label evidence as simulated, software-tested, hardware-verified or field-verified. Keep failed checks visible until a linked retest resolves them.

- 2026-12-19 · Supervisor · 571cfd5 · Synthetic contract baseline. Reviewed issue #1 and assigned all five component owners. GDAL 3.10.3 in-memory mask check returned 10 m and unknown. No field or controller evidence. Next run the integrated recovery scenarios.

- 2026-12-19 · Planner · 2de8572 · `php planner/test.php` passed four groups. The irregular fixture produced 342 capture centres and no misses in 2,812 samples. Synthetic WPML comparison only. Camera, transit routes and firmware behaviour remain unverified.
- 2026-12-19 · Controller · 7442fe0 · `python3 -m unittest controller.test_adapter controller.test_exports` passed 12 tests. Verified simulated backup, reconnect, rollback, read-back and digest checks. Next compare two private exports across a physical reconnect.

- 2026-12-19 · Processing · b50a9e1 · Seven tests passed with `/usr/bin/python3 -m unittest processing.test_processing`. Synthetic 28-photo benchmark took 0.120 s for intake and rendering, 0.041 s for a repeat with identical hashes and 67,720 KiB peak RSS. [Benchmark scope](processing/README.md) excludes live NodeODM and camera data.
- 2026-12-19 · BAL · ec881ea · Five tests passed with `BAL_BROWSER_TEST=1 python3 -m unittest bal.test_site`. Chromium displayed the boundary and exclusion, and assessor approval exposed one layer. Local credentials only.
- 2026-12-19 · Supervisor · PR #2 · `/usr/bin/python3 -m unittest tests.test_workflow` passed three integration tests on Debian 13. Verified normal and two-part recovery runs, obsolete revision denial, corrupt archive rejection, restarts, repeated import, interrupted upload, isolation, approval and custom synthetic input. Review screenshot showed a stacked route and image. The fix and browser regression are recorded below.

- 2026-12-19 · Desktop · 716cd55 · `python3 -m desktop.browser_test --integrated` verified track and imagery visibility, browser recovery, matching assessment IDs and the exclusion ring before and after approval. The SVG stacking regression is fixed. Standalone package workflow also passed.
- 2026-12-19 · CI · [Initial Windows failure](https://github.com/efrgdgr0024345/DJI-mini-pro-5/actions/runs/50510617083) · The rollback test compared path spellings, so the simulated corruption did not trigger. [Retest at 2205b0d](https://github.com/efrgdgr0024345/DJI-mini-pro-5/actions/runs/50510802809) passed with a file identity check.
- 2026-12-19 · BAL and processing · 73dba91 · The first local pointer check missed the map after browser scrolling. With the map in the test viewport, Chromium verified 110.00 m AHD at the modeled object and no reading inside the exclusion. The integrated bundle now includes the modeled surface. Updated [benchmark](processing/README.md) measured 804,047 bytes in local storage.
- 2026-12-19 · Supervisor · 04f6e36 · `ci/check.sh` passed on Debian and Ubuntu. Four PHP groups, 32 Python tests and two additional Chromium workflows ran. The Windows and Windows 11 Arm jobs each repeated 17 controller and companion tests, parsed the discovery script and exercised the packaged UI simulator over loopback. These are hosted software checks. The integrated PHP/GDAL stack ran on Linux.
- 2026-12-19 · Supervisor · 04f6e36 · `./run-local.sh --root ../scratch/smoke-session --no-browser` with simulated events confirmed 28 distinct imports and 28 duplicates after reinsertion, verified transfer after disconnect, resumed upload from 235,021 to 470,043 bytes and explicit local approval. [Plan](docs/Survey-plan.png) · [Review](docs/Survey-review.png) · [Elevation](docs/BAL-map.png).

## Standalone web edition

2026-12-20 · Supervisor, BAL, desktop and processing · [Installation](standalone/README.md) and [API](standalone/API.md). Three standalone API tests and the disposable installer browser exercise passed locally. Covered PIN setup and lockout, separate integration access, PHP and Python clients, two-part worker transfer, result approval, responsive editing, downloads, corrupt release rejection, upgrade and rollback with projects retained. The test used a temporary PHP server and fixture releases. Physical checks and live hosting validation remain open.

2026-12-21 · Loader diagnostics · Reproduced a 503 when PHP could only write inside the document root. Six startup tests covered an allowed private root, rejection of public storage, bad release state, an auto-started hosting session and line-32 syntax failures in the public and installed files. Verified authenticated error-log download without PIN or CSRF data. The hosting account's original error text remains unknown. [Troubleshooting](standalone/README.md#troubleshooting-a-loader-that-will-not-open).

## Loader 2.0

Signed project inventory, SHA-512 self-check, main workflow gate and independent laptop verification. Tested simulated failed checks, wrong repository, bad signature, corrupted archive, unexpected code and project-preserving repair. Hosting and physical hardware remain unverified. See [installation and key rotation](standalone/README.md#signed-releases-and-laptop-checks).

## BALMA handoff · Survey Desk 2.1

Added an authenticated plot preview API and map with KML export. Cross-site browser testing used synthetic polygons and fixture imagery, including a hole, disconnected components, desktop and mobile widths, owner login and an existing session. Live host installation, external imagery and field checks remain outstanding.

## Survey Desk 2.2 · Transit preview

Connected the BALMA survey runs and plots in the authenticated preview and KML. Synthetic tests cover ordering, endpoint continuity, exclusion detours, blocked paths and single-plot exports. Physical flight, clearances and capture timing remain unverified.

## Survey Desk 2.3 · Native waypoint review

Added an owner-only KMZ review export, planned launch and return legs and elevated KML visualisation. Compared a generated synthetic mission against the local reference without copying identifiers or locations. Tests cover positive height, entered margin, launch, route order, XML structure, ZIP members and matching browser preview coordinates. No aircraft, DJI Fly import or live host was tested.

### Survey Desk 2.4.0

The BALMA map shows solid blue travel legs and optional blue photo markers on yellow survey passes. Replanning and plot selection update the estimate and KML preview. Each pass uses a centred 8 m interval. Camera triggering and physical aircraft validation remain outstanding.

### Survey Desk 3.0.0

Replaced disposable signing with one pinned loader and post-check signatures for each main revision. The signing job needs a matching protected secret or a trusted maintainer must publish separately. Browser simulations cover same-loader update, wrong key, replay, corrupted archive, rollback and project retention. Existing 2.x installations need one trusted migration.
