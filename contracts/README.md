# Survey v1

Use survey.json as the synthetic request. Identity is assessment_id, survey_id, positive integer revision and part_id (P01, P02, …). GeoJSON rings use longitude then latitude degrees with exclusion holes. Takeoff adds AHD elevation in metres. Flight heights are relative to takeoff. Missing terrain means unknown ground clearance, height and slope. Never infer clearance from relative altitude.

Each artifact records name, bytes and lowercase SHA-256 of exact bytes (expected.json uses ASCII abc). Verify before accepting. Progress in order through planned, transferred, awaiting_photos, processing, review, published. Only explicit assessor approval can publish. Record failure at current state with error code, message and retryable boolean. Retry transient disconnects or interruptions with the same identity and digest, resuming verified offsets. A duplicate is idempotent. Reject obsolete revisions (STALE_REVISION), changed content and unauthorised access without retry. Never publish twice for one revision.

## Synthetic review bundle

The preview is a north-up RGBA PNG with the same grid and bounds as the surface GeoTIFF. The optional private ancillary PNG chunk `baLS` carries ASCII `DSM1` followed by one big-endian IEEE-754 float32 per pixel, row-major from the upper left. Values are simulated surface elevations in metres AHD. −9999 means unavailable. The upload digest covers both imagery and grid. Editors may discard the chunk, so transfer the original bytes. Reviewers without a grid see imagery alone. The authoritative local raster artifacts retain their separate hashes in the processing manifest.
