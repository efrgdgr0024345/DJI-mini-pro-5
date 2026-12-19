# Development status

**Development underway.** Five parallel assignments share the [v1 contract](contracts/README.md). Native hardware and field checks remain open.

[Acceptance checklist](https://github.com/efrgdgr0024345/DJI-mini-pro-5/issues/1) · [Agent assignments](AGENTS.md) · [Decision log](DECISIONS.md)

| Owner | Issue #1 checks | Status | Next evidence |
| --- | --- | --- | --- |
| Supervisor | 9 and integration | Local workflow passed | Browser validation and CI |
| Flight planning | 2, 3 | Synthetic checks passed | Native archive comparison and calibration |
| Controller | 1, 4 | Simulator passed | RC 2 read-only report |
| Photogrammetry | 5–7 | Synthetic grid and heights passed | Live reconstruction and independent field measurements |
| BAL integration | 8 | Local API and map passed | Confirm production site interfaces |
| Desktop | 4, 5, 8, 9 | In progress | Windows build and simulated end-to-end run |

## Physical checks outstanding

Record firmware and DJI Fly versions, USB access, native KMZ behaviour, Windows ARM64 compatibility and pilot-supervised field accuracy. None prevents starting the simulated workflow.

## Evidence log

Append date, owner, commit or PR, test command, environment, result, limitations and next action. Label evidence as simulated, software-tested, hardware-verified or field-verified. Keep failed checks visible until a linked retest resolves them.

- 2026-12-19 · Supervisor · 571cfd5 · Synthetic contract baseline. Reviewed issue #1 and assigned all five component owners. GDAL 3.10.3 in-memory mask check returned 10 m and unknown. No field or controller evidence. Next run the integrated recovery scenarios.

- 2026-12-19 · Planner · 2de8572 · `php planner/test.php` passed four groups. The irregular fixture produced 342 capture centres and no misses in 2,812 samples. Synthetic WPML comparison only. Camera, transit routes and firmware behaviour remain unverified.
- 2026-12-19 · Controller · 7442fe0 · `python3 -m unittest controller.test_adapter controller.test_exports` passed 12 tests. Verified simulated backup, reconnect, rollback, read-back and digest checks. Next compare two private exports across a physical reconnect.

- 2026-12-19 · Processing · b50a9e1 · Seven tests passed with `/usr/bin/python3 -m unittest processing.test_processing`. Synthetic 28-photo benchmark took 0.120 s for intake and rendering, 0.041 s for a repeat with identical hashes and 67,720 KiB peak RSS. [Benchmark scope](processing/README.md) excludes live NodeODM and camera data.
- 2026-12-19 · BAL · ec881ea · Five tests passed with `BAL_BROWSER_TEST=1 python3 -m unittest bal.test_site`. Chromium displayed the boundary and exclusion, and assessor approval exposed one layer. Local credentials only.
- 2026-12-19 · Supervisor · PR #2 · `/usr/bin/python3 -m unittest tests.test_workflow` passed three integration tests on Debian 13. Verified normal and two-part recovery runs, obsolete revision denial, corrupt archive rejection, restarts, repeated import, interrupted upload, isolation, approval and custom synthetic input. Review screenshot showed a stacked route and image. Follow-up browser assertion pending.
