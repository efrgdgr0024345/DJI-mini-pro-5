# Codex development instructions

## Project hardware

The owner uses a **DJI Mini 5 Pro** aircraft with a **DJI RC 2** remote controller. Use this pairing for flight planning, camera settings, mission exports and controller transfers unless the owner explicitly specifies different hardware. Use the model names here even though the repository slug is `DJI-mini-pro-5`. Distinguish simulated results from capabilities verified on the physical devices.

When the owner starts implementation, the primary Codex session is the supervisor. Read [README](README.md), [progress](PROGRESS.md), [decisions](DECISIONS.md) and [acceptance issue #1](https://github.com/efrgdgr0024345/DJI-mini-pro-5/issues/1). The issue numbers identify acceptance checks, not a serial build order.

## Launch five parallel workstreams

First commit a minimal versioned interface in `contracts/` and one synthetic survey with expected outputs. Include assessment, survey, revision and part IDs, geometry CRS and coordinate order, units, take-off and vertical references, artifact hashes, job states, retry and error semantics. Include an obsolete revision and missing terrain case. Give every worker the same baseline commit.

Delegate the five rows below in parallel. Prefer separate worktrees or branches. In a shared checkout restrict edits to owned paths. If concurrency is limited, queue the remaining roles and report actual assignments. Each owner supplies component tests, setup instructions and a handoff with changed paths, test commands, results and outstanding checks.

| Owner | Paths | Deliverable and first independent test |
| --- | --- | --- |
| Flight planning | planner/ | PHP geometry and KMZ generation. Test coverage of an irregular polygon, exclusions, altitude references and mission splitting using synthetic inputs. |
| Controller | controller/ | Windows USB/MTP adapter. Simulate disconnect, rollback and digest mismatch. Start real RC 2 investigation read-only. |
| Photogrammetry | processing/ | Card ingestion, job matching, NodeODM and GDAL. Test duplicates, ambiguous photos and withheld heights when terrain is missing. |
| BAL integration | bal/ | PHP job API, device authentication, resumable uploads and map layers. Test cross-assessment denial, retries and stale revisions against a local site fixture. |
| Desktop | desktop/ | Windows companion, device events, orchestration, progress, packaging and diagnostics. Exercise the full UI using simulated adapters, including reconnect and recovery. |

## Supervisor responsibilities

- Own shared contracts, root documentation, integration tests and CI. Resolve interface changes centrally and update all affected consumers. Keep design and review decisions in GitHub so a separate chat can inspect them.
- Integrate early. Run a synthetic assessment through plan, simulated transfer, card import, processing, review and map display. Repeat after a cable disconnect, duplicate card and interrupted upload. Verify the correct assessment receives one result per revision and no unapproved publication.
- Review diffs, licences and dependencies. Run component and combined tests after merges. Update PROGRESS.md and issue #1 with evidence at each integration point. Record decisions and reasons in DECISIONS.md. Continue independent work while hardware is unavailable.
- Distinguish simulated behaviour, real software tests, device checks and field evidence. Never report a simulated flight as hardware validation. Report remaining blockers and the smallest physical test needed.

## Boundaries

Use synthetic public fixtures only. Keep original missions, credentials, imagery, EXIF and site data private. No production deployment or live client uploads during development. Never overwrite an existing controller mission without explicit owner authorisation. Limit any approved write test to a backed-up disposable slot. Require pilot review and launch. Stop transfer on discrepancies. The Mini 5 Pro camera supplies survey images. Forward obstacle LiDAR supplies no terrain input to this workflow.
