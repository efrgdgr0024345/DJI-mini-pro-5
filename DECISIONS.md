# Decision log

## 2026-12-20 • Initial plan

| Decision | Reason | Revisit when |
| --- | --- | --- |
| One Codex supervisor coordinates five parallel workers. GitHub holds the shared record for owner direction and independent review. | Separate sessions need stable interfaces and visible evidence. | Ownership overlaps or integration tests expose drift. |
| Keep the PHP flight planner separate from the BAL site behind a versioned survey contract. Start with a local fixture. | The same planner can serve other assessment tools. | Actual BAL API and deployment constraints are confirmed. |
| The Windows companion initiates authenticated HTTPS requests and manages USB locally. | The website can queue surveys without inbound laptop access. | RC 2 MTP behaviour and Windows ARM64 packaging are tested. |
| Treat KMZ transfer as provisional. Keep a manual export option. | Firmware compatibility and mission interpretation are unverified. | A native sample and reviewed controller preview are available. |
| Use camera photogrammetry for surfaces and independently validated terrain for ground-relative heights. | Obstacle sensing cannot supply the terrain layer for this workflow. | Ground coverage or independent accuracy checks fail. |
| Process locally by default and require review before publication. | Protect client imagery and prevent unreliable assessment layers. | Benchmarks or assessor requirements justify a change. |

Append dated changes with rationale, affected interfaces, evidence and any decision superseded. Keep previous entries for review.

## Synthetic integration baseline • 571cfd5

Use PHP CLI for planning and a loopback BAL fixture, Python for the companion and adapters, and GDAL for synthetic rasters. The companion can drive every component locally without credentials for an external site. The synthetic archive is for preview only. Real writes remain outside this workflow. Revisit deployment after native sample review, device testing and a BAL site contract.

## Integrated simulation • PR #2

- Sample a transferred capture centre per occupied 6 × 6 grid cell. Match GPS, time and synthetic plan identity before rendering. This makes retries and missing cells testable without suggesting real photogrammetric accuracy.
- Keep the modeled surface and image under one upload digest and approval using a private PNG chunk. Ordinary viewers still show imagery. Retain GeoTIFF originals locally. Revisit the format for larger datasets or an external BAL tile service.
- Limit credentials to one ephemeral local assessor and device per assessment. The local operator can play both roles. A production trust boundary requires the real website identity and pairing model.
- Use the loopback NodeODM REST interface directly. No external client library or imagery is bundled. Real feature matching needs an approved, overlapping, non-client dataset and a provisioned worker.

## Standalone installation and integration

Use a single public PHP bootstrap and authenticated dispatch into a private versioned release. An atomic pointer selects the active code. The owner chooses a PIN. Optional integration PINs separate API sign-in from browser maintenance. Project state persists across code upgrades and rollback. An installation represents one trusted workspace. BAL remains an optional caller via the versioned API. No production deployment or controller connection is part of installation testing.

### BALMA transit legs

Vegetation outlines describe survey targets. Transit legs may cross their outer boundaries, while all interior rings are treated as excluded throughout a plan. Use one ordered set of legs for drawing, distance estimates and KML. Keep transit distinct from survey coverage. Surface elevations and canopy heights require independent observations and a compatible bare-earth model. Never infer clearance from plot classification.

### Native waypoint review format

Reviewed a private exported KMZ locally. Keep the source archive, waypoint coordinates and controller thumbnails out of the repository. Use the inner two-member KMZ layout and takeoff-relative WPML height reference. Derive headings from the route, keep every leg airborne at one entered height and request straight legs with stops to avoid deliberately smoothing across boundaries. Use a nadir gimbal target for mapping. No shutter actions were present in the reference. The sample's varying heights and headings are site-specific. Firmware interpretation, first climb and actual terrain clearance require independent pilot verification.

### Persistent Survey Desk signing identity

Version 3 fixes the loader and Ed25519 public key across ordinary application releases. Move the signed inventory out of the source commit and into an annotated tag so the exact tested commit can be signed after main checks pass. Tags are untrusted transport. Verify the signed revision, inventory and public loader digest on installation and rollback. Discarded 2.x private keys cannot authorize migration. Require one independently authenticated bootstrap replacement. Keep private material out of the repository.
