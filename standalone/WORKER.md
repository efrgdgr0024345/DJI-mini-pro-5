# Local survey worker

The worker connects a standalone survey site to a local simulator. Run it from the extracted source directory containing `standalone/`, `processing/` and `controller/`. Keep those directories together. The command prompt asks for a PIN on each invocation. There is no API key or stored session file.

Use Python 3.11 or later. Listing, creating, loading and retrieving approved results use the standard library. Rendering also requires the GDAL Python bindings, NumPy and Pillow. For Debian, install `python3-gdal python3-numpy python3-pil` and use `/usr/bin/python3`. For Windows, use a Python environment with matching GDAL and NumPy binaries, for example a conda-forge environment with `python=3.11 gdal numpy pillow`. Verify it with `python -c "from osgeo import gdal, ogr; import numpy, PIL; print(gdal.VersionInfo())"`. Windows hardware access is unnecessary.

## First project

Replace the example endpoint with the actual HTTPS URL to the site's loader. Local development can use HTTP on localhost, 127.0.0.1 or [::1]. Redirects are disabled. Use the final URL without query parameters, embedded credentials or a fragment. Run these commands in a terminal with hidden input available.

```sh
python standalone/worker.py https://example.org/survey/loader.php list
python standalone/worker.py https://example.org/survey/loader.php create "Synthetic hillside" --altitude-m 60 --max-waypoints 200 --request-id hillside-demo-01
```

Use the returned project ID in place of PROJECT_ID. Use a distinct request ID for a different project. For a complete v1 synthetic survey, substitute `--survey path/to/survey.json` for all individual creation options.

```sh
python standalone/worker.py https://example.org/survey/loader.php load PROJECT_ID
python standalone/worker.py https://example.org/survey/loader.php run PROJECT_ID
```

`run` downloads each planned KMZ and verifies its size and SHA-256. It uses local simulated storage, checks the read-back manifest against the survey, samples transferred photo positions, creates a synthetic card, imports JPEGs and renders georeferenced files. Only the PNG and metadata are submitted for review. No controller, aircraft or actual client data is involved. The modelled surface and sampled tiles provide no evidence of flight safety or field accuracy.

Review the project in the site and approve it manually if appropriate. The worker never approves submissions. Once published, save the approved image to a new file.

```sh
python standalone/worker.py https://example.org/survey/loader.php published PROJECT_ID approved.png
```

## Storage and recovery

`run` stores generated cards, verified copies and outputs under `.survey-worker` in your home directory, grouped by a digest of the endpoint and project ID. Add `--root PATH` to `run` for a private alternative. Use only a dedicated local directory. Never use a real mission folder or memory card. After a timeout, check `load`. If the project is still planned, repeat `run` with the same root. For review or published projects, inspect the stored result on the site. Resolve integrity failures before proceeding. The worker sends a single upload request and checks the returned digest. It does not resume partial HTTP payloads.

## Reuse from Python

The API wrapper works independently of the simulator. Use one in-memory client per login. It handles cookies and CSRF renewal at login. For example, a separate interactive assessment tool can retrieve an approved PNG without importing GDAL.

```python
from getpass import getpass
from standalone.worker import APIError, Client

site = Client("https://example.org/survey/loader.php")
site.login(getpass("Project PIN: "))
for project in site.list():
    if project["state"] == "published":
        try:
            image = site.published(project["id"])
            print(project["name"], len(image))
        except APIError as error:
            print(error.status, error.code)
```

Use `site.create(name, survey=survey)` to retain an external synthetic assessment identity, `site.load(id)` for the plan and `site.download(id, part_id)` for raw KMZ bytes. Verify the digest against the assigned plan. To submit an independently rendered synthetic image for manual review, call `site.upload(id, png_bytes, metadata)`. To execute the local simulator instead, call `standalone.worker.run(site, id, private_root)` with the extracted directory on Python's module path.
