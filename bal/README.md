# Local BAL fixture

This PHP 8.1+ service supports one synthetic assessment per process. Run it through the companion or the standard-library Python client. From the repository root with PHP on PATH, run the four API tests and optional browser test.

```sh
python3 -m unittest bal.test_site -v
# With Python Playwright and Chromium already installed
BAL_BROWSER_TEST=1 CHROMIUM=/usr/bin/chromium python3 -m unittest bal.test_site -v
```

`bal.client.local_site(private_directory, php="php", assessment_id="A01")` is a context manager. Each entry starts a loopback-only PHP server on an ephemeral port with a new random assessor credential and a separate device credential. Reopening the same private directory restores job progress and confirmed upload offsets. Keep this directory outside the checkout. Closing the context ends the server and invalidates both tokens.

## Integration

- Call `site.create(survey, parts=plan["parts"])` as assessor. The server retains the part IDs, digests and byte sizes. A newer revision invalidates reads and writes to the obsolete revision.
- The device calls `site.progress(part_survey, state)` for each planned part through transferred, awaiting_photos and processing. `site.job(survey)` returns the slowest state and per-part states.
- Once all parts reach processing, call `site.upload(survey, png_path, metadata)` with the preview and metadata returned by processing. Use `interrupt=True` on the initial call to simulate a dropped connection after the first chunk. Repeat normally to finish. The client consults the saved offset, sends at most 256 KiB per chunk and checks progress. The server checks chunk and whole-file SHA-256, PNG structure and exact WGS84 extent. Limit one PNG of at most 16 MiB and 16 megapixels per revision. A changed image or provenance requires a new revision.
- Open `site.map_url(survey)` locally and enter the session assessor token. Review the image, boundary, dashed exclusions, uncertainty, source, date, units, extent and digest. Approval binds the viewed digest to the assessor role and time. Automated synthetic tests may call `site.approve(survey)`. Repeating approval preserves the existing decision. `site.layers(survey)` lists only published layers.
- The PHP router uses the four identity fields as query parameters and a bearer header. GET job, image and layers read state. POST create and approve require the assessor role. POST progress and upload require the device role. Error responses carry code, message and retryable. State updates use a file lock and atomic JSON replacement. Device access to image bytes is denied until approval.

## Handoff and limits

The service is in `router.php`, map assets in `web/`, orchestration client in `client.py` and checks in `test_site.py`. No new production libraries or external maps are used. Five tests passed locally with the browser test enabled. They cover role and assessment isolation, obsolete revisions, multipart progress, chunk integrity, restart, incomplete publication denial, single approval and SVG alignment over a decoded PNG.

The map assumes a north-up, exact boundary-box crop and uses linear longitude and latitude with a centre-latitude display correction. Matching declared bounds cannot prove real survey accuracy. PNG decoding is checked in the browser. This fixture does not provide a production identity system, TLS, cPanel storage, real site integration, independent geodetic validation or field evidence. Both credentials are available to the local test harness. Never expose it publicly or enter real data.

The [preview bundle](../contracts/README.md) binds the simulated surface grid to the same approval as the image. The map verifies the downloaded digest and can display the surface with a colour scale and pointer readout. The application uses a local secure browser context on loopback. The synthetic surface cannot establish object heights without a validated ground reference.
