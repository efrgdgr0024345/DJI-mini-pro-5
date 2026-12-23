# Survey Desk on cPanel

The hosted planner, project store, browser-based simulation and HTTP API run independently of BAL, the Python companion and any paid service. Use synthetic inputs only. No live aircraft or production site connection is configured.

## One-file installation

1. Use a dedicated HTTPS folder with PHP 8.1 or later, sessions, JSON, cURL, Sodium, OpenSSL, ZIP, DOM and tokenizer. Allow HTTPS requests to api.github.com, raw.githubusercontent.com and codeload.github.com. Allow PHP to create a private directory above the document root, outside public_html. Use a PHP POST limit of at least 8 MiB and memory limit of at least 128 MiB.
2. Restrict the folder to yourself during first use, for example with cPanel Directory Privacy. **The first visitor can set the owner PIN.** Upload only [loader.php](../loader.php) and open it over HTTPS. Set and confirm a 6–12 digit PIN. Choose a random, unique PIN. There is no preset password, maintenance key or GitHub token. Remove temporary folder protection when setup is complete if API clients need access.
3. The first submission saves the PIN hash and installs the current public GitHub main revision. If GitHub is unavailable, resolve the error and select Install. Open Survey Desk from the dashboard. Adjust the example boundary and capture settings, generate the plan, inspect coverage and download preview KMZ parts. Create a simulated layer or run the [local worker](WORKER.md), review and approve the exact result. Only approved layers are available from the published endpoint.
4. For another project, set an optional **separate API PIN** on the dashboard. Use the displayed loader URL with the [API guide and PHP client](API.md). The owner PIN continues to control web sign-in. All integrations under one installation share a survey catalog. Use different installations for different trust domains.

The desktop download is a portable Python UI simulator. The worker download includes source and setup instructions, including the [Python worker](WORKER.md). Processing executes on the machine running the worker. cPanel does not run Python or control physical devices. The hosted API accepts one verified PNG per survey revision and supports whole-request retries.

## Signed releases and laptop checks

Version 3 uses a permanent public loader. Obtain it through a trusted channel and compare its SHA-512 with the independently saved fingerprint. Transfer it as binary or extract the ZIP without editing. Its embedded seal detects accidental edits. Keep this original loader and fingerprint on a trusted laptop. A compromised host or replacement of the public entry point is outside this guarantee.

For 1.x and 2.x only, back up projects, replace the public loader once in the same folder, sign in with the existing PIN and select Install. Previous disposable signing keys cannot approve this migration. Old code stays disabled. Repair retains the projects and old release directory. Rollback only accepts verified releases under the current key.

For routine updates select Check GitHub and Update. Never replace the public loader to clear a failed signature. The loader checks the GitHub owner, repository ID and successful main push workflow for the current commit. An annotated survey-<commit> tag carries an Ed25519 signature over the project identity, revision, workflow digest and SHA-512 inventory of all tracked files. The loader checks the tag target, signature, exact revision and its own file digest. Each request verifies the installed inventory before application code runs. Pending checks, missing signatures, rate limits and network errors block installation without invalidating a verified local release.

On a trusted laptop with Python and cryptography installed, fetch the survey tag for the checkout, compare loader.php against the saved trusted fingerprint and run `python3 ci/release.py`. For a downloaded worker run `python3 ci/release.py survey-worker.zip` before extraction. Both commands use the trusted checkout for the verification key.

### Publishing

Keep the original base64 Ed25519 seed in protected signing storage outside every checkout and web root. Back it up securely. Never put it in an issue, chat, command argument, log, package or commit. Losing all copies requires a new trusted installation. Protect main, the signing workflow, the verifier and signing credentials against unauthorized changes. A signer can authorize malicious code. Review changes before merging.

The Synthetic survey workflow checks the loader pin, tests release rejection, scans credentials and PHP calls, runs Bandit, audits signing dependencies and exercises the application. System geospatial packages need separate vendor audits. After successful main checks the publishing workflow can use the matching GitHub Actions secret SURVEY_SIGNING_KEY. Without the secret it publishes nothing. A trusted maintainer can instead run `SURVEY_SIGNING_KEY="$(cat /private/path/to/seed)" python3 -I ci/release.py --publish` from the reviewed clean main checkout using authenticated GitHub CLI with repository read, Actions read and tag write access. The signer independently checks the current main revision and workflow result and refuses to replace tags or generate keys. Fetch the new tag and verify after publication. Each ordinary application release leaves loader.php and ci/loader.sha512 unchanged. Do not edit the public bootstrap as part of application development.

## Maintenance and recovery

- Sign in to check GitHub, or use Check GitHub to see added, modified and removed files. Update fetches main again and verifies the exact commit archive against its signed inventory. Only supported paths are read. The public loader remains the trusted entry point. A change in signing key requires replacing it first. GitHub availability and unauthenticated rate limits apply.
- The loader keeps project data, backups, PIN hashes, releases and sessions under a hidden `.survey-desk-…` directory. It normally sits one level above the document root, or above public_html for a nested cPanel domain. Confirm that no other domain serves this folder. Keep the install path stable. Never upload the whole repository to the public website directory.
- Create and download ZIP backups with or without projects. Automatic update and rollback backups include projects. PINs and sessions are excluded. Rollback reactivates the previous installed release and retains current data. To recover data manually, take the site offline, retain a separate copy of the private folder and restore the complete projects directory from a trusted backup, then verify before reopening. Backups and old releases consume disk until removed by the owner.
- Sign out after maintenance. Sessions expire after 30 idle minutes. Five failed sign-ins pause authentication for five minutes. Changing the API PIN invalidates other sessions. On loss of owner access, restrict the folder first and preserve private data before any manual maintenance. Do not expose a fresh setup screen publicly.
- Use [the existing local companion](../README.md) for the full transfer and interruption simulation. The helper in [standalone/test_loader.py](test_loader.py) tests the installer in disposable local directories. Its default mode uses fixture GitHub responses. The optional `--live` flag downloads main from GitHub into a temporary local website and performs no external writes.

### App icon

Already installed? Sign in and choose **Update** to receive the Survey Desk icon. For an existing phone home-screen shortcut that still shows a cached icon, remove the shortcut and add the updated planner again. The dashboard offers the multi-size Windows icon alongside the desktop download.

## Troubleshooting a loader that will not open

Replace the public `loader.php` in its original folder with the new unedited file. The public bootstrap cannot update itself if it fails before reaching the dashboard. Do not delete or rename the private directory. Sign in and choose **Update** to refresh the installed release as well.

- For a blank page or PHP parse error, temporarily upload [check-loader.php](check-loader.php) beside the public loader, open it once over HTTPS and remove the checker. It parses the file without running it. The checker and early storage failures write a guarded `survey-desk-errors.php` beside the public loader. Use cPanel File Manager to read it. A browser request intentionally returns 404.
- Once private storage is available, open **Diagnostics → Download error log** to read `survey-desk-error.log` after an error. If the dashboard cannot open, use File Manager with hidden files visible. If neither folder is writable, check the host's PHP error log. Logs record UTC time, diagnostic code, PHP version ID, source and line. They exclude paths, submitted values and raw PHP exception messages.
- For `STORAGE_RESTRICTED` or `STORAGE_CREATE`, have the host allow the original private directory through PHP's open_basedir and file permissions. For a new site the hosting provider may instead set the server environment variable `SURVEY_DESK_PRIVATE_ROOT` to a writable absolute directory outside all public website roots that PHP can access. Survey Desk creates its hidden folder beneath it. For an existing installation retain the original location or migrate the entire hidden directory first. Do not relax public folder permissions or disable PHP's restrictions.
