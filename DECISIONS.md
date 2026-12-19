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
