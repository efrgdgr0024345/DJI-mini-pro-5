# Survey Desk on cPanel

The hosted planner, project store, browser-based simulation and HTTP API run independently of BAL, the Python companion and any paid service. Use synthetic inputs only. No live aircraft or production site connection is configured.

## One-file installation

1. Use a dedicated HTTPS folder with PHP 8.1 or later, sessions, JSON, cURL, Sodium, OpenSSL, ZIP, DOM and tokenizer. Allow HTTPS requests to api.github.com, raw.githubusercontent.com and codeload.github.com. Allow PHP to create a private directory above the document root, outside public_html. Use a PHP POST limit of at least 8 MiB and memory limit of at least 128 MiB.
2. Restrict the folder to yourself during first use, for example with cPanel Directory Privacy. **The first visitor can set the owner PIN.** Upload only [loader.php](../loader.php) and open it over HTTPS. Set and confirm a 6–12 digit PIN. Choose a random, unique PIN. There is no preset password, maintenance key or GitHub token. Remove temporary folder protection when setup is complete if API clients need access.
3. The first submission saves the PIN hash and installs the current public GitHub main revision. If GitHub is unavailable, resolve the error and select Install. Open Survey Desk from the dashboard. Adjust the example boundary and capture settings, generate the plan, inspect coverage and download preview KMZ parts. Create a simulated layer or run the [local worker](WORKER.md), review and approve the exact result. Only approved layers are available from the published endpoint.
4. For another project, set an optional **separate API PIN** on the dashboard. Use the displayed loader URL with the [API guide and PHP client](API.md). The owner PIN continues to control web sign-in. All integrations under one installation share a survey catalog. Use different installations for different trust domains.

The desktop download is a portable Python UI simulator. The worker download includes source and setup instructions, including the [Python worker](WORKER.md). Processing executes on the machine running the worker. cPanel does not run Python or control physical devices. The hosted API accepts one verified PNG per survey revision and supports whole-request retries.

## Signed releases and laptop checks

Version 2 requires an authentic public loader obtained through a trusted channel. Transfer it as binary or extract the ZIP without editing. Its normalized SHA-512 checksum detects accidental edits. The embedded Ed25519 public key verifies the signed release.json inventory. The loader checks the GitHub owner, repository ID, main push workflow and exact commit before downloading. It checks SHA-512 for all listed project files and installs only the application subset. Each request verifies the signed private inventory and complete installed file set before using application code. A compromised PHP host or replaced trust anchor is outside this guarantee.

For a 1.x installation, replace the public loader in the same folder. Sign in with the existing PIN and select Install. Unsigned code stays disabled. Repair backs up the projects and retains the old release directory. Rollback only accepts releases signed by the same key. Each new signing key requires a fresh trusted public loader. Do not rely on the old bootstrap to update itself.

On a trusted laptop with Python and cryptography installed, run `python ci/release.py` in a clean trusted Git checkout, or `python ci/release.py survey-worker.zip` to verify the downloaded worker before extraction. The verifier takes its trust anchor from the checkout, never the ZIP. This is an independent check, with no device pairing or hardware requirement.

Maintainers stage intended files, run `python ci/release.py --sign-new` on a trusted machine and commit loader.php and release.json together. This creates a one-release key in memory. No private key is saved. Signing covers tracked files except the detached record itself. The CI workflow verifies the signature and checkout, scans for credentials and dangerous PHP calls, runs Bandit and audits the signing tool dependencies before running tests. Python geospatial worker system packages need separate vendor updates and auditing. GitHub API limits or pending checks block new installs without invalidating a verified local release.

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
